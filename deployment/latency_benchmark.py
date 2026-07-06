"""Latency benchmark script for running on Raspberry Pi edge hardware."""

from __future__ import annotations

import time
from pathlib import Path

import joblib
import numpy as np


def main() -> None:
    """Load latest model and run latency benchmark on 1000 dummy samples."""
    project_root = Path(__file__).resolve().parent.parent
    
    # Try to load latest model/scaler
    from inference.predictor import BatteryPredictor
    try:
        predictor = BatteryPredictor()
        scaler = predictor.scaler
        model = predictor.model
        print(f"Loaded model: {predictor.model_path.name}")
        print(f"Loaded scaler: {predictor.scaler_path.name}")
    except Exception:
        # Fallback to defaults
        scaler_path = project_root / "models" / "scaler.pkl"
        model_path = project_root / "models" / "isolation_forest.pkl"
        print(f"Loading fallback from: {scaler_path.name} / {model_path.name}")
        scaler = joblib.load(scaler_path)
        model = joblib.load(model_path)

    expected_features = getattr(scaler, "feature_names_in_", None)
    n_features = len(expected_features) if expected_features is not None else 14

    print(f"Running latency benchmark with {n_features} features across 1,000 runs...")
    X_dummy = np.random.randn(1000, n_features).astype(np.float32)
    X_sc = scaler.transform(X_dummy)

    latencies = []
    for x in X_sc:
        t0 = time.perf_counter()
        model.predict(x.reshape(1, -1))
        model.score_samples(x.reshape(1, -1))
        latencies.append((time.perf_counter() - t0) * 1000)

    p50 = np.percentile(latencies, 50)
    p99 = np.percentile(latencies, 99)

    print("-" * 40)
    print(f"p50 Latency: {p50:.2f} ms")
    print(f"p99 Latency: {p99:.2f} ms")
    print("-" * 40)
    
    if p50 < 100.0 and p99 < 400.0:
        print("Success: p50 < 100 ms and p99 < 400 ms.")
    else:
        print("Warning: Target exceeded. Optimize model complexity (n_estimators or features).")


if __name__ == "__main__":
    main()
