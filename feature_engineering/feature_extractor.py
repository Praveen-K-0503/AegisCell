"""
Feature Extractor
-----------------
Converts a battery signal window into an engineered feature vector.
"""

import numpy as np


class FeatureExtractor:

    def extract(self, window):

        voltage = window[:, 0]
        current = window[:, 1]
        temperature = window[:, 2]

        features = {

            # ------------------------
            # Voltage Features
            # ------------------------

            "Voltage_Mean": np.mean(voltage),
            "Voltage_Max": np.max(voltage),
            "Voltage_Min": np.min(voltage),
            "Voltage_STD": np.std(voltage),

            # ------------------------
            # Current Features
            # ------------------------

            "Current_Mean": np.mean(current),
            "Current_STD": np.std(current),

            # ------------------------
            # Temperature Features
            # ------------------------

            "Temperature_Mean": np.mean(temperature),
            "Temperature_STD": np.std(temperature),

            # ------------------------
            # Dynamic Features
            # ------------------------

            "Voltage_Delta_Mean": np.mean(np.diff(voltage)),
            "Current_Delta_Mean": np.mean(np.diff(current)),
            "Temperature_Delta_Mean": np.mean(np.diff(temperature)),

            # ------------------------
            # Stability Features
            # ------------------------

            "Voltage_Range": np.max(voltage) - np.min(voltage),
            "Current_Range": np.max(current) - np.min(current),
            "Temperature_Range": np.max(temperature) - np.min(temperature)

        }

        return features