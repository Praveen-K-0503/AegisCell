"""Script to run the feature split frequency importance audit on the latest model."""

from __future__ import annotations

import logging

from inference.predictor import BatteryPredictor
from training.train_model import (
    get_project_paths,
    load_training_matrix,
    prepare_features,
    run_feature_importance_audit,
)

LOGGER = logging.getLogger("feature_audit")


def main() -> None:
    """Load latest model and audit split frequency importances."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    (feature_matrix_path, _, _, _, _) = get_project_paths()

    LOGGER.info("Loading feature matrix for feature names from: %s", feature_matrix_path)
    feature_df = load_training_matrix(feature_matrix_path)
    features = prepare_features(feature_df)
    feature_names = list(features.columns)

    LOGGER.info("Initializing BatteryPredictor to load the latest model...")
    predictor = BatteryPredictor()

    # Perform splits importance audit
    run_feature_importance_audit(predictor.model, feature_names)
    LOGGER.info("Feature audit outputs saved to outputs/feature_importance.csv and outputs/feature_importance.png")


if __name__ == "__main__":
    main()
