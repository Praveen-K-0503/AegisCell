"""
Battery Pipeline
================

Purpose:
    Complete preprocessing pipeline for the Edge AI Battery Protection System.

Pipeline:
    CSV File
        ↓
    Signal Processor
        ↓
    Window Generator
        ↓
    Feature Extractor
        ↓
    Feature Matrix (Pandas DataFrame)

Author:
    Tata Innovent Edge AI Team
"""

from pathlib import Path
import pandas as pd

from preprocessing.signal_processor import SignalProcessor
from preprocessing.window_generator import WindowGenerator
from feature_engineering.feature_extractor import FeatureExtractor


class BatteryPipeline:
    
    def __init__(self,
                 window_size: int = 50,
                 step_size: int = 10):

        self.processor = SignalProcessor()

        self.window_generator = WindowGenerator(
            window_size=window_size,
            step_size=step_size
        )

        self.extractor = FeatureExtractor()

    def process_file(self, csv_path, metadata=None):

        # Step 1
        signal = self.processor.load_signal(csv_path)

        # Step 2
        windows = self.window_generator.generate(signal)

        feature_rows = []

        for window in windows:

            feature_vector = self.extractor.extract(window)

            if metadata is not None:
                feature_vector.update(metadata)

            feature_rows.append(feature_vector)

        return pd.DataFrame(feature_rows)


def main():

    PROJECT_ROOT = Path(__file__).resolve().parent.parent

    sample_file = (
        PROJECT_ROOT
        / "datasets"
        / "nasa"
        / "cleaned_dataset"
        / "data"
        / "00001.csv"
    )

    pipeline = BatteryPipeline()

    feature_matrix = pipeline.process_file(sample_file)

    print("=" * 70)
    print("EDGE AI BATTERY FEATURE MATRIX")
    print("=" * 70)

    print("\nFirst Five Feature Vectors\n")

    print(feature_matrix.head())

    print("\nFeature Matrix Shape")
    print(feature_matrix.shape)

    print("\nNumber of Features")
    print(len(feature_matrix.columns))

    print("\nFeature Names")

    for column in feature_matrix.columns:
        print(f"• {column}")


if __name__ == "__main__":
    main()