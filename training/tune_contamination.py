"""Script to sweep contamination and save calibration plots and parameters."""

from __future__ import annotations

import logging
from pathlib import Path
import shutil

import pandas as pd

from training.train_model import (
    get_project_paths,
    load_training_matrix,
    prepare_features,
    run_contamination_sweep,
)
from utils.atomic_writer import atomic_write_text

LOGGER = logging.getLogger("tune_contamination")


def main() -> None:
    """Run contamination sweep and write diagnostic assets."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    (feature_matrix_path, _, _, _, _) = get_project_paths()

    LOGGER.info("Loading feature matrix from: %s", feature_matrix_path)
    feature_df = load_training_matrix(feature_matrix_path)
    features = prepare_features(feature_df)

    # Sweep calibration
    opt_cont = run_contamination_sweep(features)

    # Output parameters
    project_root = Path(__file__).resolve().parent.parent
    outputs_dir = project_root / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    
    txt_path = outputs_dir / "optimal_contamination.txt"
    atomic_write_text(txt_path, f"{opt_cont:.2f}\n")
    LOGGER.info("Optimal contamination written to: %s", txt_path)

    # Link/Copy fa_vs_dr.png atomically
    orig_plot = outputs_dir / "contamination_calibration.png"
    target_plot = outputs_dir / "fa_vs_dr.png"
    if orig_plot.exists():
        temp_target = target_plot.with_suffix(".tmp.png")
        shutil.copy(orig_plot, temp_target)
        if temp_target.exists():
            temp_target.replace(target_plot)
            LOGGER.info("Calibration plot duplicated to: %s", target_plot)


if __name__ == "__main__":
    main()
