"""ESP32 communication protocol utilities for battery telemetry and commands."""

from __future__ import annotations

import logging
import time
import numpy as np

# Global demo toggler
DEMO_FAULT = False

LOGGER = logging.getLogger("esp32_protocol")


class ESP32Protocol:
    """Parse and validate ESP32 packets and create server commands."""

    VALID_COMMANDS = {
        "NORMAL",
        "WARNING",
        "TRIP",
        "RESET",
        "PING",
        "ACK",
    }

    def __init__(self, min_voltage: float = 2.0, max_voltage: float = 4.5) -> None:
        if min_voltage >= max_voltage:
            raise ValueError("min_voltage must be smaller than max_voltage")

        self.min_voltage = min_voltage
        self.max_voltage = max_voltage

    def validate_packet(self, packet: str) -> bool:
        """Validate packet structure and value ranges."""
        self.parse_packet(packet)
        return True

    def parse_packet(self, packet: str) -> dict[str, float]:
        """Parse V1,V2,V3,V4 packet into structured telemetry data."""
        LOGGER.info("Received packet: %s", packet)

        if not isinstance(packet, str):
            raise TypeError("packet must be a string")

        values = [value.strip() for value in packet.split(",")]
        if len(values) != 4:
            raise ValueError("Packet must contain exactly four comma-separated values")

        try:
            voltages = [float(value) for value in values]
        except ValueError as exc:
            raise ValueError("Packet contains non-numeric values") from exc

        for index, voltage in enumerate(voltages, start=1):
            if voltage < self.min_voltage or voltage > self.max_voltage:
                raise ValueError(
                    f"Voltage out of range for cell{index}: {voltage:.3f}V "
                    f"(expected {self.min_voltage:.1f}V to {self.max_voltage:.1f}V)"
                )

        average_voltage = sum(voltages) / 4.0
        cell_imbalance = max(voltages) - min(voltages)

        return {
            "cell1": voltages[0],
            "cell2": voltages[1],
            "cell3": voltages[2],
            "cell4": voltages[3],
            "average_voltage": average_voltage,
            "cell_imbalance": cell_imbalance,
        }

    def create_command(
        self,
        state: str,
        led: str | None = None,
        relay: bool | int | None = None,
        buzzer: bool | int | None = None,
    ) -> str:
        """Create structured command string: 'STATE:state|LED:led|RELAY:relay|BUZZER:buzzer\\n'"""
        if not isinstance(state, str):
            raise TypeError("state must be a string")

        state_upper = state.strip().upper()
        # Fallback if state is already a fully formed command string (e.g. from tests or old code)
        if state_upper.startswith("STATE:"):
            if not state_upper.endswith("\n"):
                state_upper += "\n"
            return state_upper

        # Otherwise state is the keyword command
        if state_upper not in self.VALID_COMMANDS:
            allowed = ", ".join(sorted(self.VALID_COMMANDS))
            raise ValueError(
                f"Invalid command state: {state_upper}. Allowed states: {allowed}"
            )

        # Default mapping logic
        if led is None:
            if state_upper == "NORMAL":
                led = "GREEN"
            elif state_upper == "WARNING":
                led = "YELLOW"
            elif state_upper == "TRIP":
                led = "RED"
            else:
                led = "YELLOW"

        if relay is None:
            relay = 1 if state_upper == "TRIP" else 0
        else:
            relay = 1 if relay else 0

        if buzzer is None:
            buzzer = 1 if state_upper == "TRIP" else 0
        else:
            buzzer = 1 if buzzer else 0

        cmd_str = f"STATE:{state_upper}|LED:{led.upper()}|RELAY:{relay}|BUZZER:{buzzer}\n"
        LOGGER.info("Transmitted command: %s", cmd_str.strip())
        return cmd_str


def main() -> None:
    """Run unit-test style examples for packet parsing and command creation."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    protocol = ESP32Protocol()
    test_packets = [
        "3.90,3.91,3.89,3.90",
        "4.50,4.50,4.50,4.50",
        "abc,3.9,3.9,3.9",
        "3.9,3.9",
    ]

    LOGGER.info("Starting packet parse tests")
    for packet in test_packets:
        try:
            result = protocol.parse_packet(packet)
            LOGGER.info("Valid packet parsed successfully: %s", result)
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Packet failed validation: %s | reason: %s", packet, exc)

    LOGGER.info("Starting command creation tests")
    test_commands = ["NORMAL", "WARNING", "TRIP", "RESET", "PING", "ACK"]
    for command in test_commands:
        created = protocol.create_command(command)
        LOGGER.info("Command output: %r", created)


if __name__ == "__main__":
    main()


def generate_telemetry(fault: bool = False) -> dict[str, float]:
    """Generate raw simulation telemetry values."""
    if not fault:
        return {
            'Voltage_measured' : round(3.7 + 0.1 * np.random.randn(), 3),
            'Current_measured' : round(-1.2 + 0.05 * np.random.randn(), 3),
            'Temperature_measured': round(28 + 0.5 * np.random.randn(), 2),
            'Current_load'     : round(-1.2 + 0.05 * np.random.randn(), 3),
            'Voltage_load'     : round(3.68 + 0.1 * np.random.randn(), 3),
            'Time'             : time.time()
        }
    else:  # Micro-short fault signature
        return {
            'Voltage_measured' : round(2.85 + 0.3 * np.random.randn(), 3),
            'Current_measured' : round(-3.5 + 0.2 * np.random.randn(), 3),
            'Temperature_measured': round(52 + 2 * np.random.randn(), 2),
            'Current_load'     : round(-3.4 + 0.2 * np.random.randn(), 3),
            'Voltage_load'     : round(2.80 + 0.3 * np.random.randn(), 3),
            'Time'             : time.time()
        }


def generate_packet(fault: bool = False) -> str:
    """Generate mock cell voltages from raw telemetry for the TCP pipeline."""
    tel = generate_telemetry(fault)
    v = tel['Voltage_measured']
    v1 = round(v + np.random.uniform(-0.02, 0.02), 3)
    v2 = round(v + np.random.uniform(-0.02, 0.02), 3)
    v3 = round(v + np.random.uniform(-0.02, 0.02), 3)
    v4 = round(v + np.random.uniform(-0.02, 0.02), 3)
    return f"{v1},{v2},{v3},{v4}"
