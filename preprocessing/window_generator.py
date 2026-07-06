"""
Window Generator
----------------
Converts continuous battery telemetry into fixed-size
sliding windows for Edge AI training.
"""

from pathlib import Path
import numpy as np

from preprocessing.signal_processor import SignalProcessor


class WindowGenerator:

    def __init__(self, window_size=50, step_size=10):
        self.window_size = window_size
        self.step_size = step_size

    def generate(self, dataframe):

        data = dataframe.to_numpy(dtype=float)

        windows = []

        for start in range(
                0,
                len(data) - self.window_size + 1,
                self.step_size):

            end = start + self.window_size

            windows.append(data[start:end])

        return np.array(windows)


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

    generator = WindowGenerator(
        window_size=50,
        step_size=10
    )

    windows = generator.generate(signal)

    print("=" * 60)
    print("Window Generator")
    print("=" * 60)

    print("Window Shape :", windows.shape)

    print("\nFirst Window Shape:")

    print(windows[0].shape)