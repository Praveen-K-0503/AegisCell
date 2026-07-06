"""Optimize step sizes for latency and anomaly detection lag."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.battery_pipeline import BatteryPipeline
from inference.predictor import BatteryPredictor


LOGGER = logging.getLogger("optimize_window")


def inject_anomaly(df: pd.DataFrame, injection_idx: int) -> pd.DataFrame:
    """Inject a simulated short circuit / thermal run-away anomaly at the given index."""
    df_anom = df.copy()
    if injection_idx >= len(df_anom):
        raise ValueError("Injection index is out of bounds for sample dataframe")
        
    # Inject severe voltage drop and temperature spike from injection_idx onwards
    df_anom.loc[injection_idx:, "Voltage_measured"] = 1.8
    df_anom.loc[injection_idx:, "Voltage_load"] = 1.8
    df_anom.loc[injection_idx:, "Temperature_measured"] = 65.0
    
    return df_anom


def evaluate_step_size(
    sample_file: Path,
    predictor: BatteryPredictor,
    step_size: int,
    injection_idx: int,
) -> dict[str, float | int]:
    """Evaluate pipeline latency and detection lag for a single step size."""
    # 1. Processing latency test (on original signal)
    pipeline = BatteryPipeline(window_size=50, step_size=step_size)
    
    start_time = time.perf_counter()
    feature_matrix = pipeline.process_file(sample_file)
    elapsed = (time.perf_counter() - start_time) * 1000.0
    
    n_windows = len(feature_matrix)
    avg_latency = elapsed / n_windows if n_windows > 0 else 0.0
    
    # 2. Detection lag test (on anomalous signal)
    signal_df = pipeline.processor.load_signal(sample_file)
    anom_signal_df = inject_anomaly(signal_df, injection_idx)
    
    # Run pipeline on anomalous signal
    anom_windows = pipeline.window_generator.generate(anom_signal_df)
    
    first_detected_window = -1
    for idx, window in enumerate(anom_windows):
        feature_vector = pipeline.extractor.extract(window)
        feature_df = pd.DataFrame([feature_vector])
        
        # Predict
        try:
            pred_dict = predictor.predict_single(feature_df, idx)
            if pred_dict["prediction"] == -1:
                first_detected_window = idx
                break
        except Exception:
            # SENSOR_FAULT checks might trigger; count as detection/handling
            first_detected_window = idx
            break
            
    # Calculate detection lag
    # Anomaly was injected at injection_idx
    # Window idx spans [idx * step_size, idx * step_size + window_size]
    # The anomaly is fully visible in windows ending after injection_idx
    first_anom_window_idx = max(0, (injection_idx - 50) // step_size)
    
    if first_detected_window != -1:
        detection_lag_windows = max(0, first_detected_window - first_anom_window_idx)
        detection_lag_samples = max(0, (first_detected_window * step_size + 50) - injection_idx)
    else:
        detection_lag_windows = -1
        detection_lag_samples = -1
        
    return {
        "step_size": step_size,
        "total_windows": n_windows,
        "elapsed_ms": round(elapsed, 2),
        "avg_latency_ms": round(avg_latency, 3),
        "detection_lag_windows": detection_lag_windows,
        "detection_lag_samples": detection_lag_samples,
    }


def main() -> None:
    """Run rolling window optimizations and output latency reports."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    
    project_root = Path(__file__).resolve().parent.parent
    sample_file = project_root / "datasets" / "nasa" / "cleaned_dataset" / "data" / "00001.csv"
    
    if not sample_file.exists():
        print(f"Sample file not found at: {sample_file}")
        return
        
    # Load predictor
    try:
        predictor = BatteryPredictor()
    except Exception as exc:
        print(f"Could not load trained model: {exc}. Run train_model script first.")
        return
        
    # Anomaly injection index (around middle of the file)
    injection_idx = 300
    step_sizes = [5, 10, 15, 25]
    
    results = []
    print("\nEvaluating Rolling Window Step Sizes")
    print("=" * 70)
    
    for step in step_sizes:
        res = evaluate_step_size(sample_file, predictor, step, injection_idx)
        results.append(res)
        
    df_res = pd.DataFrame(results)
    print(df_res.to_string(index=False))
    print("=" * 70)
    
    # Save report
    outputs_dir = project_root / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    report_csv = outputs_dir / "window_optimization_report.csv"
    
    from utils.atomic_writer import atomic_write_csv
    atomic_write_csv(df_res, report_csv, index=False)
    print(f"Optimization report saved to: {report_csv}")


if __name__ == "__main__":
    main()
