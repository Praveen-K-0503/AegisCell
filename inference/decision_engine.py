"""Decision engine for translating anomaly scores into battery safety actions."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


LOGGER = logging.getLogger("decision_engine")


@dataclass(frozen=True)
class DecisionThresholds:
    """Threshold configuration for state transitions."""

    normal_threshold: float = 0.10
    warning_threshold: float = -0.05


class DecisionEngine:
    """Convert anomaly scores into battery states and mitigation actions with hysteresis."""

    def __init__(
        self,
        normal_threshold: float = -0.05,
        warning_threshold: float = -0.15,
    ) -> None:
        # Match HysteresisEngine specification
        self.thresholds = DecisionThresholds(
            normal_threshold=normal_threshold, # -0.05
            warning_threshold=warning_threshold, # -0.15
        )

        # Hysteresis state trackers
        self.current_state = "NORMAL"
        self.counter = 0
        self.pending = None

        self.CONFIRM = {'WARNING': 3, 'TRIP': 2}
        self.REVERT = {'NORMAL': 5, 'WARNING': 5}

    def reset_state(self) -> None:
        """Reset state tracking counters."""
        self.current_state = "NORMAL"
        self.counter = 0
        self.pending = None

    def evaluate(self, anomaly_score: float) -> dict[str, Any]:
        """Evaluate a single anomaly score and return decision metadata with hysteresis."""
        score = float(anomaly_score)

        # Determine raw score level
        raw = 'TRIP' if score < self.thresholds.warning_threshold else \
              'WARNING' if score < self.thresholds.normal_threshold else 'NORMAL'

        # Hysteresis update logic
        if raw == self.current_state:
            self.counter = 0
            self.pending = None
        else:
            if raw != self.pending:
                self.pending = raw
                self.counter = 1
            else:
                self.counter += 1

            needed = self.CONFIRM.get(raw, self.REVERT.get(raw, 5))
            if self.counter >= needed:
                self.current_state = raw
                self.counter = 0
                self.pending = None

        # Map state to outputs
        if self.current_state == "NORMAL":
            action = "CONTINUE"
            led = "GREEN"
            relay = False
            buzzer = False
        elif self.current_state == "WARNING":
            action = "INCREASE_FREQ"
            led = "YELLOW"
            relay = False
            buzzer = False
        else:  # TRIP
            action = "ISOLATE"
            led = "RED"
            relay = True
            buzzer = True

        confidence = float(np.clip(abs(score) / 0.5, 0.0, 1.0))

        return {
            "state": self.current_state,
            "action": action,
            "led": led,
            "relay": relay,
            "buzzer": buzzer,
            "anomaly_score": score,
            "confidence": confidence,
            "timestamp": time.time(),
        }

    def evaluate_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Evaluate anomaly scores for all rows in a DataFrame sequentially with hysteresis."""
        if "anomaly_score" not in df.columns:
            raise ValueError("Input DataFrame must contain anomaly_score column")

        # Temporarily save class state to prevent corruption from batch evaluations
        original_state = self.current_state
        original_counter = self.counter
        original_pending = self.pending

        # Reset counts for batch evaluation
        self.reset_state()

        states = []
        actions = []
        leds = []
        relays = []
        buzzers = []
        confidences = []
        timestamps = []

        for score in df["anomaly_score"]:
            res = self.evaluate(score)
            states.append(res["state"])
            actions.append(res["action"])
            leds.append(res["led"])
            relays.append(res["relay"])
            buzzers.append(res["buzzer"])
            confidences.append(res["confidence"])
            timestamps.append(res["timestamp"])

        result_df = df.copy()
        result_df["state"] = states
        result_df["action"] = actions
        result_df["led"] = leds
        result_df["relay"] = relays
        result_df["buzzer"] = buzzers
        result_df["confidence"] = confidences
        result_df["timestamp"] = timestamps

        # Restore original state for online streaming
        self.current_state = original_state
        self.counter = original_counter
        self.pending = original_pending

        return result_df


def main() -> None:
    """Run a small demonstration of decision mapping with hysteresis."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    # Test transitions
    sample_scores = pd.DataFrame(
        {
            # Should stay NORMAL, WARNING (after 3), TRIP (after 2), NORMAL (after 5)
            "anomaly_score": [
                0.25, 0.25,  # Normal
                0.05, 0.05, 0.05,  # 3 Warnings -> Should transition to WARNING
                0.05,  # warning
                -0.20, -0.20,  # 2 Trips -> Should transition to TRIP
                -0.20,
                0.25, 0.25, 0.25, 0.25, 0.25,  # 5 Normals -> Should transition to NORMAL
            ],
        }
    )

    engine = DecisionEngine()
    decisions = engine.evaluate_dataframe(sample_scores)

    LOGGER.info("Decision Engine Hysteresis Demo")
    LOGGER.info("\n%s", decisions[["anomaly_score", "state", "action", "led", "relay", "buzzer"]])


if __name__ == "__main__":
    main()
