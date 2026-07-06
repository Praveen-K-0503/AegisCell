"""
Signal Processor
----------------
Purpose:
    Reads a battery experiment CSV and returns a clean signal
    ready for feature engineering.

Author:
    Tata Innovent Edge AI Project
"""

from pathlib import Path
import pandas as pd


class SignalProcessor:

    REQUIRED_COLUMNS = [
        "Voltage_measured",
        "Current_measured",
        "Temperature_measured",
        "Current_load",
        "Voltage_load",
        "Time"
    ]

    def __init__(self):
        pass

    def load_signal(self, csv_path: str | Path) -> pd.DataFrame:
        """
        Load and clean one battery experiment.
        """

        csv_path = Path(csv_path)

        if not csv_path.exists():
            raise FileNotFoundError(f"File not found: {csv_path}")

        df = pd.read_csv(csv_path)

        # Validate required columns
        missing = [
            col for col in self.REQUIRED_COLUMNS
            if col not in df.columns
        ]

        if missing:
            raise ValueError(
                f"Missing columns: {missing}"
            )

        # Keep only required columns
        df = df[self.REQUIRED_COLUMNS].copy()

        # Convert everything to numeric
        df = df.apply(
            pd.to_numeric,
            errors="coerce"
        )

        # Remove invalid rows
        df = df.dropna()

        # Check Voltage_measured range (2.5 V to 4.5 V)
        out_of_bounds = df[(df["Voltage_measured"] < 2.5) | (df["Voltage_measured"] > 4.5)]
        if not out_of_bounds.empty:
            # Drop rows violating bounds due to data quality issues
            df = df[(df["Voltage_measured"] >= 2.5) & (df["Voltage_measured"] <= 4.5)]

        # Sort by time
        df = df.sort_values("Time")

        # Reset index
        df = df.reset_index(drop=True)

        return df


if __name__ == "__main__":

    PROJECT_ROOT = Path(__file__).resolve().parent.parent

    sample_file = (
        PROJECT_ROOT
        / "datasets"
        / "nasa"
        / "cleaned_dataset"
        / "data"
        / "00001.csv"
    )

    processor = SignalProcessor()

    signal = processor.load_signal(sample_file)

    print("=" * 60)
    print("Signal Processor")
    print("=" * 60)

    print(signal.head())

    print("\nRows :", len(signal))
    print("Columns :", list(signal.columns))