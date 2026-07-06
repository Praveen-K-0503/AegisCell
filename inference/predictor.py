"""Inference utilities for battery anomaly prediction using Isolation Forest."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd


LOGGER = logging.getLogger("battery_predictor")


def get_latest_model_and_scaler_paths(models_dir: Path) -> tuple[Path, Path]:
    """Find the latest versioned model and scaler paths, falling back to non-versioned."""
    model_paths = sorted(models_dir.glob("isolation_forest_v*.pkl"))
    scaler_paths = sorted(models_dir.glob("scaler_v*.pkl"))
    
    if model_paths and scaler_paths:
        return model_paths[-1], scaler_paths[-1]
        
    return models_dir / "isolation_forest.pkl", models_dir / "scaler.pkl"


class BatteryPredictor:
    """Load trained artifacts and run anomaly predictions on feature vectors."""

    def __init__(
        self,
        model_path: Path | None = None,
        scaler_path: Path | None = None,
    ) -> None:
        project_root = Path(__file__).resolve().parent.parent
        models_dir = project_root / "models"
        
        if model_path is None or scaler_path is None:
            latest_model_path, latest_scaler_path = get_latest_model_and_scaler_paths(models_dir)
            self.model_path = model_path or latest_model_path
            self.scaler_path = scaler_path or latest_scaler_path
        else:
            self.model_path = model_path
            self.scaler_path = scaler_path

        LOGGER.info("Loading model from: %s", self.model_path)
        LOGGER.info("Loading scaler from: %s", self.scaler_path)
        self.scaler = self._load_artifact(self.scaler_path, "scaler")
        self.model = self._load_artifact(self.model_path, "isolation_forest")

    @staticmethod
    def _load_artifact(path: Path, artifact_name: str) -> Any:
        """Load a joblib artifact with clear error messages."""
        if not path.exists():
            raise FileNotFoundError(f"{artifact_name} file not found: {path}")

        try:
            return joblib.load(path)
        except Exception as exc:  # noqa: BLE001 - keep artifact errors explicit
            raise RuntimeError(f"Failed to load {artifact_name} from {path}") from exc

    def validate_features(self, feature_df: pd.DataFrame) -> None:
        """Validate that incoming features fall within [mean - 4*std, mean + 4*std].
        
        Raises ValueError with 'SENSOR_FAULT' if any feature falls out of range.
        """
        if not isinstance(feature_df, pd.DataFrame):
            raise TypeError("feature_df must be a pandas DataFrame")

        expected_columns = getattr(self.scaler, "feature_names_in_", None)
        if expected_columns is None:
            return

        means = self.scaler.mean_
        stds = self.scaler.scale_

        for _, row in feature_df.iterrows():
            for idx, col in enumerate(expected_columns):
                if col in row:
                    val = pd.to_numeric(row[col], errors='coerce')
                    if pd.isna(val):
                        val = 0.0
                    mean_val = means[idx]
                    std_val = stds[idx]
                    lower_bound = mean_val - 4 * std_val
                    upper_bound = mean_val + 4 * std_val
                    if val < lower_bound or val > upper_bound:
                        raise ValueError(
                            f"SENSOR_FAULT: Feature '{col}' value {val:.4f} is out of expected range "
                            f"[{lower_bound:.4f}, {upper_bound:.4f}]"
                        )

    def _prepare_features(self, feature_vector: pd.DataFrame) -> pd.DataFrame:
        """Validate and align input features to training schema."""
        if not isinstance(feature_vector, pd.DataFrame):
            raise TypeError("feature_vector must be a pandas DataFrame")

        if feature_vector.empty:
            raise ValueError("feature_vector DataFrame is empty")

        expected_columns = getattr(self.scaler, "feature_names_in_", None)
        if expected_columns is not None:
            missing_columns = [col for col in expected_columns if col not in feature_vector.columns]
            if missing_columns:
                raise ValueError(
                    "Missing required feature columns: " + ", ".join(missing_columns)
                )
            features = feature_vector.loc[:, list(expected_columns)].copy()
        else:
            features = feature_vector.copy()

        converted = features.apply(pd.to_numeric, errors="coerce")
        invalid_mask = converted.isna() & features.notna()
        if invalid_mask.any().any():
            invalid_columns = converted.columns[invalid_mask.any()].tolist()
            raise ValueError(
                "Non-numeric values found in columns: " + ", ".join(invalid_columns)
            )

        return converted.fillna(0.0)

    def predict(self, feature_vector: pd.DataFrame, raise_on_fault: bool = False) -> pd.DataFrame:
        """Predict anomaly labels and scores for one or more feature vectors."""
        try:
            if raise_on_fault:
                self.validate_features(feature_vector)
            features = self._prepare_features(feature_vector)
            scaled_features = self.scaler.transform(features)
            prediction = self.model.predict(scaled_features)
            anomaly_score = self.model.decision_function(scaled_features)
        except ValueError as exc:
            if "SENSOR_FAULT" in str(exc):
                raise
            raise RuntimeError("Prediction failed") from exc
        except Exception as exc:  # noqa: BLE001 - propagate with context
            raise RuntimeError("Prediction failed") from exc

        return pd.DataFrame(
            {
                "prediction": prediction,
                "anomaly_score": anomaly_score,
            },
            index=feature_vector.index,
        )

    def predict_single(self, feature_row: pd.DataFrame, window_id: int) -> dict[str, Any]:
        """Predict anomaly labels and scores for a single feature vector, returning the output schema."""
        if not isinstance(feature_row, pd.DataFrame):
            raise TypeError("feature_row must be a pandas DataFrame")

        self.validate_features(feature_row)

        features = self._prepare_features(feature_row)
        scaled_features = self.scaler.transform(features)
        prediction = int(self.model.predict(scaled_features)[0])
        anomaly_score = float(self.model.decision_function(scaled_features)[0])
        expected_columns = getattr(self.scaler, "feature_names_in_", None)
        features_used = list(expected_columns) if expected_columns is not None else []

        return {
            'anomaly_score': anomaly_score,
            'prediction': prediction,
            'timestamp': time.time(),
            'window_id': window_id,
            'features_used': features_used
        }

    def predict_csv(self, csv_path: Path, raise_on_fault: bool = False) -> pd.DataFrame:
        """Load a CSV file and return anomaly predictions."""
        if not csv_path.exists():
            raise FileNotFoundError(f"Input CSV file not found: {csv_path}")

        try:
            feature_df = pd.read_csv(csv_path)
        except Exception as exc:  # noqa: BLE001 - keep parse failures explicit
            raise RuntimeError(f"Failed to read input CSV: {csv_path}") from exc

        return self.predict(feature_df, raise_on_fault=raise_on_fault)


def main() -> None:
    """Minimal smoke test for module execution via python -m inference.predictor."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    project_root = Path(__file__).resolve().parent.parent
    sample_path = project_root / "outputs" / "feature_matrix.csv"

    predictor = BatteryPredictor()
    predictions = predictor.predict_csv(sample_path)

    LOGGER.info("Inference completed for %d rows", len(predictions))
    LOGGER.info("Prediction distribution:\n%s", predictions["prediction"].value_counts())
    LOGGER.info("Preview:\n%s", predictions.head(5))


if __name__ == "__main__":
    main()
