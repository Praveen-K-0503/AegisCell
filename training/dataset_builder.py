"""Build a training-ready feature matrix from NASA metadata and CSV signals."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Any

import pandas as pd

from pipeline.battery_pipeline import BatteryPipeline


LOGGER = logging.getLogger("dataset_builder")


@dataclass(frozen=True)
class BuildPaths:
    """Container for all file-system locations used by the build process."""

    project_root: Path
    metadata_csv: Path
    data_dir: Path
    output_dir: Path
    feature_matrix_csv: Path
    report_json: Path
    failed_files_txt: Path


@dataclass(frozen=True)
class BuildStats:
    """Structured result for reporting and downstream automation."""

    total_files: int
    processed_files: int
    failed_files: int
    total_feature_vectors: int
    total_features: int
    processing_time_seconds: float


@dataclass(frozen=True)
class ProcessingResult:
    """Detailed processing output for report generation and validation."""

    processed_files: list[str]
    failed_files: list[str]
    total_feature_vectors: int
    total_features: int


def configure_logging() -> None:
    """Configure process-wide logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def get_paths() -> BuildPaths:
    """Resolve and return all required project paths."""
    project_root = Path(__file__).resolve().parent.parent
    metadata_csv = (
        project_root / "datasets" / "nasa" / "cleaned_dataset" / "metadata.csv"
    )
    data_dir = project_root / "datasets" / "nasa" / "cleaned_dataset" / "data"
    output_dir = project_root / "outputs"

    return BuildPaths(
        project_root=project_root,
        metadata_csv=metadata_csv,
        data_dir=data_dir,
        output_dir=output_dir,
        feature_matrix_csv=output_dir / "feature_matrix.csv",
        report_json=output_dir / "processing_report.json",
        failed_files_txt=output_dir / "failed_files.txt",
    )


def read_metadata(metadata_csv: Path) -> pd.DataFrame:
    """Load metadata from CSV with basic validation."""
    if not metadata_csv.exists():
        raise FileNotFoundError(f"metadata.csv not found at: {metadata_csv}")

    metadata_df = pd.read_csv(metadata_csv)

    required_columns = {
        "filename",
        "battery_id",
        "type",
        "ambient_temperature",
    }
    missing_columns = required_columns.difference(metadata_df.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"metadata.csv is missing required columns: {missing}")

    return metadata_df


def build_feature_metadata(row_data: dict[str, Any]) -> dict[str, Any]:
    """Construct feature-level metadata required by downstream training."""
    return {
        "Battery_ID": row_data["battery_id"],
        "Experiment_Type": row_data["type"],
        "Ambient_Temperature": row_data["ambient_temperature"],
        "Source_File": row_data["filename"],
    }


def ensure_metadata_columns(
    feature_matrix: pd.DataFrame,
    metadata: dict[str, Any],
) -> pd.DataFrame:
    """Guarantee required metadata columns exist on every feature vector row."""
    required_order = (
        "Battery_ID",
        "Experiment_Type",
        "Ambient_Temperature",
        "Source_File",
    )
    for key in required_order:
        feature_matrix[key] = metadata[key]
    return feature_matrix


def estimate_eta_seconds(elapsed_seconds: float, completed: int, total: int) -> float:
    """Estimate remaining processing time using average throughput."""
    if completed <= 0 or completed >= total or elapsed_seconds <= 0:
        return 0.0
    average_per_file = elapsed_seconds / completed
    return max((total - completed) * average_per_file, 0.0)


def process_experiments(
    metadata_df: pd.DataFrame,
    data_dir: Path,
    pipeline: BatteryPipeline,
    feature_matrix_path: Path,
) -> ProcessingResult:
    """Process each experiment row with incremental output writes for low RAM."""
    total = len(metadata_df)
    processed_files: list[str] = []
    failed_files: list[str] = []
    total_feature_vectors = 0
    total_features = 0
    csv_written = False

    if feature_matrix_path.exists():
        feature_matrix_path.unlink()

    loop_start = perf_counter()

    for progress, row in enumerate(
        metadata_df.itertuples(index=False),
        start=1,
    ):
        file_name = str(getattr(row, "filename", ""))

        elapsed = perf_counter() - loop_start
        eta_seconds = estimate_eta_seconds(elapsed, progress - 1, total)
        LOGGER.info(
            "Processing %d/%d - %s | processed=%d failed=%d elapsed=%.1fs eta=%.1fs",
            progress,
            total,
            file_name,
            len(processed_files),
            len(failed_files),
            elapsed,
            eta_seconds,
        )

        if not file_name:
            failed_files.append("<missing filename> | missing filename value")
            LOGGER.warning("Skipping row %d: filename is empty", progress)
            continue

        csv_path = data_dir / file_name
        if not csv_path.exists():
            failed_files.append(f"{file_name} | file not found")
            LOGGER.warning("Skipping missing file: %s", csv_path)
            continue

        try:
            row_data = {
                "filename": file_name,
                "battery_id": getattr(row, "battery_id", None),
                "type": getattr(row, "type", None),
                "ambient_temperature": getattr(row, "ambient_temperature", None),
            }
            metadata = build_feature_metadata(row_data)
            feature_matrix = pipeline.process_file(csv_path, metadata=metadata)

            if feature_matrix is None:
                failed_files.append(f"{file_name} | pipeline returned None")
                LOGGER.warning("Pipeline returned None for: %s", file_name)
                continue

            if not isinstance(feature_matrix, pd.DataFrame):
                failed_files.append(
                    f"{file_name} | invalid pipeline output type: "
                    f"{type(feature_matrix).__name__}"
                )
                LOGGER.warning("Pipeline output is not DataFrame for: %s", file_name)
                continue

            if feature_matrix.empty:
                LOGGER.warning("No feature vectors generated for: %s", file_name)
            else:
                feature_matrix = ensure_metadata_columns(feature_matrix, metadata)
                if not csv_written:
                    feature_matrix.to_csv(feature_matrix_path, index=False, mode="w")
                    total_features = len(feature_matrix.columns)
                    csv_written = True
                else:
                    feature_matrix.to_csv(
                        feature_matrix_path,
                        index=False,
                        mode="a",
                        header=False,
                    )
                total_feature_vectors += len(feature_matrix)

            processed_files.append(file_name)
        except Exception as exc:  # noqa: BLE001 - keep pipeline resilient per file
            failed_files.append(f"{file_name} | {exc}")
            LOGGER.exception("Failed to process file: %s", file_name)

    return ProcessingResult(
        processed_files=processed_files,
        failed_files=failed_files,
        total_feature_vectors=total_feature_vectors,
        total_features=total_features,
    )


def validate_output_csv(feature_matrix_csv: Path) -> tuple[int, int]:
    """Validate output CSV and return row/column counts from disk."""
    if not feature_matrix_csv.exists():
        raise RuntimeError("feature_matrix.csv was not generated")

    header_df = pd.read_csv(feature_matrix_csv, nrows=0)
    total_features = len(header_df.columns)

    line_count = 0
    with feature_matrix_csv.open("r", encoding="utf-8") as csv_file:
        for _ in csv_file:
            line_count += 1

    total_rows = max(line_count - 1, 0)
    if total_rows <= 0:
        raise RuntimeError("feature_matrix.csv is empty (no feature vectors)")

    return total_rows, total_features


def save_failed_files(failed_files: list[str], failed_files_txt: Path) -> None:
    """Persist failed file diagnostics as plain text."""
    content = "\n".join(failed_files)
    failed_files_txt.write_text(content, encoding="utf-8")


def save_processing_report(report: BuildStats, report_path: Path) -> None:
    """Write processing metrics in JSON format."""
    report_payload = {
        "total_files": report.total_files,
        "processed_files": report.processed_files,
        "failed_files": report.failed_files,
        "total_feature_vectors": report.total_feature_vectors,
        "total_features": report.total_features,
        "processing_time_seconds": report.processing_time_seconds,
    }
    report_path.write_text(
        json.dumps(report_payload, indent=4),
        encoding="utf-8",
    )


def build_dataset(paths: BuildPaths) -> BuildStats:
    """Execute full metadata-driven feature building workflow."""
    paths.output_dir.mkdir(parents=True, exist_ok=True)

    start_time = perf_counter()
    metadata_df = read_metadata(paths.metadata_csv)

    pipeline = BatteryPipeline()
    result = process_experiments(
        metadata_df=metadata_df,
        data_dir=paths.data_dir,
        pipeline=pipeline,
        feature_matrix_path=paths.feature_matrix_csv,
    )

    save_failed_files(result.failed_files, paths.failed_files_txt)
    csv_rows, csv_features = validate_output_csv(paths.feature_matrix_csv)

    elapsed_seconds = perf_counter() - start_time
    report = BuildStats(
        total_files=len(metadata_df),
        processed_files=len(result.processed_files),
        failed_files=len(result.failed_files),
        total_feature_vectors=csv_rows,
        total_features=csv_features,
        processing_time_seconds=round(elapsed_seconds, 3),
    )
    save_processing_report(report, paths.report_json)

    if report.total_feature_vectors != result.total_feature_vectors:
        raise RuntimeError(
            "Report mismatch: CSV row count does not match tracked vectors"
        )
    if report.total_features != result.total_features:
        raise RuntimeError(
            "Report mismatch: CSV feature count does not match tracked features"
        )

    return report


def main() -> None:
    """Script entry point."""
    configure_logging()
    paths = get_paths()

    try:
        report = build_dataset(paths)
    except Exception:
        LOGGER.exception("Dataset build failed")
        raise

    LOGGER.info("Dataset build completed")
    LOGGER.info("Total files: %d", report.total_files)
    LOGGER.info("Processed files: %d", report.processed_files)
    LOGGER.info("Failed files: %d", report.failed_files)
    LOGGER.info("Total feature vectors: %d", report.total_feature_vectors)
    LOGGER.info("Total features: %d", report.total_features)
    LOGGER.info("Processing time (seconds): %.3f", report.processing_time_seconds)
    LOGGER.info("Saved feature matrix: %s", paths.feature_matrix_csv)
    LOGGER.info("Saved processing report: %s", paths.report_json)
    LOGGER.info("Saved failed file list: %s", paths.failed_files_txt)


if __name__ == "__main__":
    main()