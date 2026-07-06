"""TCP server for live ESP32 telemetry and battery protection decisions."""

from __future__ import annotations

import logging
import socket
from collections import deque
from pathlib import Path

import pandas as pd

from feature_engineering.feature_extractor import FeatureExtractor
from inference.decision_engine import DecisionEngine
from inference.predictor import BatteryPredictor
from preprocessing.window_generator import WindowGenerator

import asyncio
import json
import threading
import time
import websockets

HOST = "0.0.0.0"
PORT = 8888
BUFFER_SIZE = 1024
WINDOW_SIZE = 50
STEP_SIZE = 10

LOGGER = logging.getLogger("raspberry_server")


class WebSocketBroadcaster:
    """Manage real-time WebSocket connections and broadcasts for the web dashboard."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765) -> None:
        self.host = host
        self.port = port
        self.clients = set()
        self.loop = None
        self.thread = None

    def start(self) -> None:
        """Start the WebSocket server in a background thread."""
        self.thread = threading.Thread(target=self._run_server, daemon=True)
        self.thread.start()

    def _run_server(self) -> None:
        asyncio.run(self._main())

    async def _main(self) -> None:
        self.loop = asyncio.get_running_loop()
        
        # Disable logging overhead from websockets library to keep console clean
        logging.getLogger('websockets').setLevel(logging.WARNING)
        
        async with websockets.serve(self._handler, self.host, self.port):
            LOGGER.info("WebSocket Server listening on ws://%s:%d", self.host, self.port)
            await asyncio.Future()

    async def _handler(self, websocket, path=None) -> None:
        self.clients.add(websocket)
        LOGGER.info("Dashboard WebSocket client connected")
        try:
            async for message in websocket:
                pass # Read loop (unused, broadcast only)
        except websockets.exceptions.ConnectionClosed:
            LOGGER.info("Dashboard WebSocket client disconnected")
        except Exception as exc:
            LOGGER.error("Error in Dashboard WebSocket handler: %s", exc, exc_info=True)
        finally:
            if websocket in self.clients:
                self.clients.remove(websocket)

    def broadcast(self, data: dict) -> None:
        """Broadcast data to all connected WebSocket clients safely."""
        if self.loop is None or not self.clients:
            return
        
        message = json.dumps(data)
        asyncio.run_coroutine_threadsafe(self._broadcast_async(message), self.loop)

    async def _broadcast_async(self, message: str) -> None:
        clients_copy = list(self.clients)
        if clients_copy:
            await asyncio.gather(
                *[client.send(message) for client in clients_copy],
                return_exceptions=True
            )


class KalmanFilter:
    """A simple 1D Kalman Filter for sensor noise smoothing."""
    def __init__(self, process_variance: float = 1e-5, measurement_variance: float = 1e-3, estimated_error: float = 1.0, initial_value: float = 3.7) -> None:
        self.q = process_variance
        self.r = measurement_variance
        self.p = estimated_error
        self.x = initial_value

    def update(self, measurement: float) -> float:
        # Prediction update
        self.p = self.p + self.q
        # Measurement update (correction)
        k = self.p / (self.p + self.r)
        self.x = self.x + k * (measurement - self.x)
        self.p = (1.0 - k) * self.p
        return self.x


class RaspberryServer:
    """Receive telemetry, run inference pipeline, and send protection commands."""

    def __init__(self, host: str = HOST, port: int = PORT) -> None:
        self.host = host
        self.port = port
        self.project_root = Path(__file__).resolve().parent.parent

        self.websocket_broadcaster = WebSocketBroadcaster()
        self.websocket_broadcaster.start()

        self.window_generator = WindowGenerator(
            window_size=WINDOW_SIZE,
            step_size=STEP_SIZE,
        )
        self.feature_extractor = FeatureExtractor()
        self.predictor = BatteryPredictor()
        self.decision_engine = DecisionEngine()

        self.telemetry_buffer: deque[dict[str, float]] = deque(maxlen=WINDOW_SIZE)
        self.sample_index = 0
        self.previous_voltage = 0.0
        self.latency_buffer: deque[float] = deque(maxlen=100)
        self.window_count = 0

        # Initialize Kalman Filters for each of the 4 cells
        self.filters = [
            KalmanFilter(initial_value=3.7),
            KalmanFilter(initial_value=3.7),
            KalmanFilter(initial_value=3.7),
            KalmanFilter(initial_value=3.7)
        ]

    @staticmethod
    def _parse_packet(packet: str) -> tuple[float, float, float, float]:
        """Parse incoming telemetry packet from ESP32."""
        values = [value.strip() for value in packet.split(",")]
        if len(values) != 4:
            raise ValueError(f"Packet has {len(values)} values instead of 4")
        return float(values[0]), float(values[1]), float(values[2]), float(values[3])

    def _build_signal_row(self, voltages: tuple[float, float, float, float]) -> dict[str, float]:
        """Convert raw telemetry into pipeline-compatible signal row."""
        v1, v2, v3, v4 = voltages
        voltage_avg = (v1 + v2 + v3 + v4) / 4.0
        current_estimate = voltage_avg - self.previous_voltage if self.sample_index > 0 else 0.0
        temperature_estimate = max(v1, v2, v3, v4) - min(v1, v2, v3, v4)

        row = {
            "Voltage_measured": voltage_avg,
            "Current_measured": current_estimate,
            "Temperature_measured": temperature_estimate,
            "Current_load": current_estimate,
            "Voltage_load": voltage_avg,
            "Time": float(self.sample_index),
        }

        self.previous_voltage = voltage_avg
        self.sample_index += 1
        return row

    def _run_ai_pipeline(self) -> dict:
        """Run rolling inference pipeline and return prediction results."""
        signal_df = pd.DataFrame(list(self.telemetry_buffer))
        windows = self.window_generator.generate(signal_df)
        if len(windows) == 0:
            raise RuntimeError("No windows generated from telemetry buffer")

        feature_rows = [self.feature_extractor.extract(window) for window in windows]
        feature_df = pd.DataFrame(feature_rows)

        # Use predict_single for SENSOR_FAULT validation and schema conformity
        latest_feature_row = feature_df.tail(1)
        pred_res = self.predictor.predict_single(latest_feature_row, self.window_count)
        anomaly_score = pred_res["anomaly_score"]
        prediction = pred_res["prediction"]
        decision = self.decision_engine.evaluate(anomaly_score)

        return {
            "prediction": prediction,
            "anomaly_score": anomaly_score,
            "decision": decision,
        }

    @staticmethod
    def _build_command(decision: dict[str, object]) -> str:
        """Map battery state to outgoing ESP32 command."""
        state = str(decision.get("state", "WARNING"))
        led = str(decision.get("led", "YELLOW"))
        relay = 1 if decision.get("relay", False) else 0
        buzzer = 1 if decision.get("buzzer", False) else 0
        return f"STATE:{state}|LED:{led}|RELAY:{relay}|BUZZER:{buzzer}\n"

    def _process_packet(self, packet: str) -> str | None:
        """Process one telemetry packet and return command if decision is available."""
        import time
        import numpy as np

        start_time = time.perf_counter()

        if packet.startswith("ACK:"):
            LOGGER.info("Received acknowledgment from ESP32: %s", packet)
            return None

        try:
            raw_voltages = self._parse_packet(packet)
        except ValueError as exc:
            LOGGER.warning("Malformed packet skipped: %s | reason: %s", packet, exc)
            return None

        # Apply Kalman Filter to each voltage reading to eliminate sensor noise
        voltages = tuple(
            self.filters[i].update(v) for i, v in enumerate(raw_voltages)
        )

        LOGGER.info("Raw Telemetry: %.4f, %.4f, %.4f, %.4f", *raw_voltages)
        LOGGER.info("Kalman Filtered: %.4f, %.4f, %.4f, %.4f", *voltages)

        # --- Rule-Based Safety Overlay (Idea 2) ---
        v1, v2, v3, v4 = voltages
        min_v = min(voltages)
        max_v = max(voltages)
        imbalance = max_v - min_v

        # --- Estimate SOH (State of Health) dynamically based on cell imbalance and age ---
        soh_penalty = max(0.0, (imbalance - 0.02) * 50.0)
        time_degradation = min(5.0, self.sample_index * 0.0005)
        soh = max(0.0, min(100.0, 100.0 - soh_penalty - time_degradation))

        # --- Estimate Anomaly Contribution (Culprit Localization) ---
        mean_v = np.mean(voltages)
        if mean_v > 3.9:
            # Over-voltage culprit: cells higher than average contribute more
            deviations = [max(0.0, v - mean_v) for v in voltages]
        else:
            # Under-voltage/discharge culprit: cells lower than average contribute more
            deviations = [max(0.0, mean_v - v) for v in voltages]

        sum_dev = sum(deviations)
        if sum_dev > 0.005:
            contributions = [float(d / sum_dev) for d in deviations]
            culprit_cell = int(np.argmax(contributions) + 1)
        else:
            contributions = [0.25, 0.25, 0.25, 0.25]
            culprit_cell = 0

        rule_trip = False
        trip_reason = ""
        
        # 1. Over-Voltage Check
        if max_v > 4.22:
            rule_trip = True
            trip_reason = f"Over-Voltage detected (Max Cell: {max_v:.3f}V > 4.220V)"
        # 2. Under-Voltage Check
        elif min_v < 2.70:
            rule_trip = True
            trip_reason = f"Under-Voltage detected (Min Cell: {min_v:.3f}V < 2.700V)"
        # 3. Severe Cell Imbalance Check
        elif imbalance > 0.30:
            rule_trip = True
            trip_reason = f"Severe Imbalance detected (Delta: {imbalance:.3f}V > 0.300V)"

        row = self._build_signal_row(voltages)
        self.telemetry_buffer.append(row)

        if len(self.telemetry_buffer) < WINDOW_SIZE:
            # Check if safety rule is violated during initial window buffer filling
            if rule_trip:
                LOGGER.warning(">>> [HARD SAFETY OVERRIDE] %s! Tripping immediately during startup buffer fill! <<<", trip_reason)
                command = "STATE:TRIP|LED:RED|RELAY:1|BUZZER:1\n"
                self.websocket_broadcaster.broadcast({
                    "voltages": list(voltages),
                    "prediction": -1,
                    "anomaly_score": -999.0,
                    "state": "TRIP",
                    "action": "ISOLATE",
                    "led": "RED",
                    "relay": 1,
                    "buzzer": 1,
                    "confidence": 1.0,
                    "timestamp": time.time(),
                    "rule_trip": True,
                    "trip_reason": trip_reason,
                    "soh": float(soh),
                    "culprit_cell": culprit_cell,
                    "contributions": contributions
                })
                return command

            # Broadcast startup normal progress
            self.websocket_broadcaster.broadcast({
                "voltages": list(voltages),
                "prediction": 1,
                "anomaly_score": 0.0,
                "state": "NORMAL",
                "action": "CONTINUE",
                "led": "GREEN",
                "relay": 0,
                "buzzer": 0,
                "confidence": 0.0,
                "timestamp": time.time(),
                "rule_trip": False,
                "trip_reason": "",
                "soh": float(soh),
                "culprit_cell": culprit_cell,
                "contributions": contributions
            })
            return None

        self.window_count += 1

        try:
            if rule_trip:
                LOGGER.warning(">>> [HARD SAFETY OVERRIDE] %s! Bypassing ML model and tripping immediately! <<<", trip_reason)
                decision = {
                    "state": "TRIP",
                    "action": "ISOLATE",
                    "led": "RED",
                    "relay": True,
                    "buzzer": True,
                    "confidence": 1.0,
                }
                # Sync decision engine state to TRIP to align hysteresis
                self.decision_engine.current_state = "TRIP"
                self.decision_engine.counter = 0
                self.decision_engine.pending = None
                
                result = {
                    "prediction": -1,
                    "anomaly_score": -999.0,
                    "decision": decision,
                }
            else:
                result = self._run_ai_pipeline()
                
            decision = result["decision"]
            command = self._build_command(decision)

            LOGGER.info("Prediction: %s", result["prediction"])
            LOGGER.info("Risk Score/Confidence: %.2f", float(decision["confidence"]))
            LOGGER.info("Decision: %s", decision["state"])
            LOGGER.info("Outgoing Command: %s", command.strip())

            # --- High-Visibility Terminal Banners ---
            state = decision["state"]
            if state == "TRIP":
                print("\n" + "=" * 62)
                print("!!! [CRITICAL SHUTDOWN] BATTERY PACK ISOLATED !!!")
                if rule_trip:
                    print(f"REASON: {trip_reason.upper()}")
                else:
                    print("REASON: MACHINE LEARNING ANOMALY DETECTION LIMIT HIT")
                print("=" * 62 + "\n")
            elif state == "WARNING":
                print("\n" + "-" * 62)
                print("??? [WARNING ALERT] ABNORMAL BATTERY SIGNATURE DETECTED ???")
                print("-" * 62 + "\n")

            # Broadcast the completed state update
            self.websocket_broadcaster.broadcast({
                "voltages": list(voltages),
                "prediction": int(result["prediction"]),
                "anomaly_score": float(result["anomaly_score"]),
                "state": decision["state"],
                "action": decision["action"],
                "led": decision["led"],
                "relay": 1 if decision["relay"] else 0,
                "buzzer": 1 if decision["buzzer"] else 0,
                "confidence": float(decision["confidence"]),
                "timestamp": float(decision.get("timestamp", time.time())),
                "rule_trip": rule_trip,
                "trip_reason": trip_reason,
                "soh": float(soh),
                "culprit_cell": culprit_cell,
                "contributions": contributions
            })

        except ValueError as exc:
            if "SENSOR_FAULT" in str(exc):
                LOGGER.error("SENSOR_FAULT detected: %s", exc)
                command = "STATE:WARNING|LED:YELLOW|RELAY:0|BUZZER:0\n"
            else:
                LOGGER.exception("Pipeline execution failed: %s", exc)
                command = "STATE:WARNING|LED:YELLOW|RELAY:0|BUZZER:0\n"
            self.websocket_broadcaster.broadcast({
                "voltages": list(voltages),
                "prediction": -1,
                "anomaly_score": -999.0,
                "state": "WARNING",
                "action": "INCREASE_FREQ",
                "led": "YELLOW",
                "relay": 0,
                "buzzer": 0,
                "confidence": 1.0,
                "timestamp": time.time(),
                "rule_trip": False,
                "trip_reason": f"Sensor Fault or Value Error: {str(exc)}",
                "soh": float(soh),
                "culprit_cell": culprit_cell,
                "contributions": contributions
            })
        except Exception as exc:  # noqa: BLE001 - keep server alive on inference issues
            LOGGER.exception("Pipeline execution failed: %s", exc)
            command = "STATE:WARNING|LED:YELLOW|RELAY:0|BUZZER:0\n"
            self.websocket_broadcaster.broadcast({
                "voltages": list(voltages),
                "prediction": -1,
                "anomaly_score": -999.0,
                "state": "WARNING",
                "action": "INCREASE_FREQ",
                "led": "YELLOW",
                "relay": 0,
                "buzzer": 0,
                "confidence": 1.0,
                "timestamp": time.time(),
                "rule_trip": False,
                "trip_reason": f"System error: {str(exc)}",
                "soh": float(soh),
                "culprit_cell": culprit_cell,
                "contributions": contributions
            })

        # Ingest latency metric
        latency_ms = (time.perf_counter() - start_time) * 1000.0
        self.latency_buffer.append(latency_ms)

        # Output rolling 99th-percentile latency metric every 100 windows
        if self.window_count > 0 and self.window_count % 100 == 0:
            p99 = float(np.percentile(list(self.latency_buffer), 99))
            LOGGER.info("Rolling p99 Latency (last 100 windows): %.2f ms", p99)
            if p99 > 400.0:
                LOGGER.warning("ALERT: p99 latency exceeds 400 ms threshold: %.2f ms", p99)

        return command

    def _handle_client(self, client_socket: socket.socket, client_address: tuple[str, int]) -> None:
        """Handle telemetry stream for a connected ESP32 client."""
        LOGGER.info("Client Connected: %s:%d", client_address[0], client_address[1])
        data_buffer = ""

        with client_socket:
            while True:
                data = client_socket.recv(BUFFER_SIZE)
                if not data:
                    LOGGER.warning("Client disconnected: %s:%d", client_address[0], client_address[1])
                    break

                data_buffer += data.decode("utf-8", errors="ignore")
                while "\n" in data_buffer:
                    packet, data_buffer = data_buffer.split("\n", 1)
                    packet = packet.strip()
                    if not packet:
                        continue

                    command = self._process_packet(packet)
                    if command is not None:
                        client_socket.sendall(command.encode("utf-8"))

    def serve_forever(self) -> None:
        """Run TCP server indefinitely, accepting one client at a time."""
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_socket.bind((self.host, self.port))
        server_socket.listen(1)

        LOGGER.info("Raspberry Server listening on %s:%d", self.host, self.port)

        with server_socket:
            while True:
                client_socket, client_address = server_socket.accept()
                try:
                    self._handle_client(client_socket, client_address)
                except Exception as exc:  # noqa: BLE001 - keep server alive
                    LOGGER.exception("Client session failed: %s", exc)


def main() -> None:
    """Entry point for running the Raspberry Pi TCP server."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    server = RaspberryServer()
    server.serve_forever()


if __name__ == "__main__":
    main()
