"""Menu-driven entry point for the Edge AI Battery Protection System."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import pandas as pd


LOGGER = logging.getLogger("main")


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
MODELS_DIR = PROJECT_ROOT / "models"

FEATURE_MATRIX_PATH = OUTPUTS_DIR / "feature_matrix.csv"
TRAINING_PREDICTIONS_PATH = OUTPUTS_DIR / "training_predictions.csv"
MODEL_PATH = MODELS_DIR / "isolation_forest.pkl"
SCALER_PATH = MODELS_DIR / "scaler.pkl"


def configure_logging() -> None:
	"""Configure application logging."""
	logging.basicConfig(
		level=logging.INFO,
		format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
	)


def ensure_file_exists(path: Path, description: str) -> None:
	"""Raise an error if a required file does not exist."""
	if not path.exists():
		raise FileNotFoundError(f"{description} not found: {path}")


def validate_dataset_ready() -> None:
	"""Verify that the dataset build output is available."""
	ensure_file_exists(FEATURE_MATRIX_PATH, "feature_matrix.csv")


def validate_model_ready() -> None:
	"""Verify that trained model artifacts are available."""
	ensure_file_exists(MODEL_PATH, "isolation_forest.pkl")
	ensure_file_exists(SCALER_PATH, "scaler.pkl")


def build_dataset() -> None:
	"""Run the dataset builder module."""
	from training.dataset_builder import main as dataset_builder_main

	LOGGER.info("Starting dataset build")
	dataset_builder_main()
	LOGGER.info("Dataset build completed")


def train_model() -> None:
	"""Run the AI model training module."""
	validate_dataset_ready()
	from training.train_model import main as train_model_main

	LOGGER.info("Starting model training")
	train_model_main()
	LOGGER.info("Model training completed")


def test_predictor() -> None:
	"""Run predictor on the generated feature matrix."""
	validate_dataset_ready()
	validate_model_ready()

	from inference.predictor import BatteryPredictor

	predictor = BatteryPredictor()
	predictions = predictor.predict_csv(FEATURE_MATRIX_PATH)

	LOGGER.info("Predictor test completed")
	LOGGER.info("Samples: %d", len(predictions))
	LOGGER.info("Normal samples: %d", int((predictions["prediction"] == 1).sum()))
	LOGGER.info("Anomaly samples: %d", int((predictions["prediction"] == -1).sum()))
	LOGGER.info("Saved predictions file: %s", TRAINING_PREDICTIONS_PATH)


def optimize_window_step() -> None:
    """Run the window step size optimization module."""
    validate_dataset_ready()
    from training.optimize_window import main as optimize_window_main

    LOGGER.info("Starting window step size optimization")
    optimize_window_main()
    LOGGER.info("Window step size optimization completed")


def run_mock_client() -> None:
    """Mock TCP client to stream telemetry packets to localhost server for demo/testing."""
    import socket
    import time
    import deployment.esp32_protocol as proto

    LOGGER.info("Mock Client: Connecting to localhost:8888 (retrying if server is booting)...")
    s = None
    for attempt in range(15):
        time.sleep(1.0)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect(("127.0.0.1", 8888))
            break
        except Exception:
            s = None
            continue

    if s is None:
        LOGGER.warning("Mock Client: Could not connect to localhost:8888. Make sure option 5 or 6 was selected.")
        return

    LOGGER.info("Mock Client: Connected! Streaming telemetry at 10 Hz.")
    
    project_root = Path(__file__).resolve().parent
    fault_file = project_root / "outputs" / "demo_fault.txt"
    
    # Initialize fault file to OFF
    try:
        from utils.atomic_writer import atomic_write_text
        atomic_write_text(fault_file, "OFF\n")
    except Exception:
        pass

    start_time = time.time()
    logged_fault = False
    logged_recovery = False

    try:
        with s:
            while True:
                elapsed = time.time() - start_time
                
                # Check if manual override exists in demo_fault.txt
                manual_fault = False
                if fault_file.exists():
                    try:
                        state_str = fault_file.read_text(encoding="utf-8").strip().upper()
                        manual_fault = (state_str == "ON")
                    except Exception:
                        pass
                
                # Automated sequence if manual toggle is OFF:
                # 0s - 15s  : Normal (Healthy)
                # 15s - 30s : Fault (Micro-short anomaly)
                # 30s+      : Recovery (Normal again)
                if manual_fault:
                    fault_active = True
                else:
                    if elapsed < 15.0:
                        fault_active = False
                    elif elapsed < 35.0:
                        if not logged_fault:
                            LOGGER.info("\n>>> [DEMO] INJECTING BATTERY MICRO-SHORT ANOMALY (2.85V, 52°C) NOW! <<<\n")
                            logged_fault = True
                        fault_active = True
                    else:
                        if not logged_recovery:
                            LOGGER.info("\n>>> [DEMO] BATTERY TEMPERATURE COOLING DOWN & RESETTING TO NORMAL! <<<\n")
                            logged_recovery = True
                        fault_active = False
                
                packet = proto.generate_packet(fault_active)
                s.sendall(f"{packet}\n".encode("utf-8"))
                time.sleep(0.1)
    except Exception as exc:
        LOGGER.info("Mock Client: Telemetry stream stopped (%s)", exc)


def start_raspberry_server() -> None:
    """Start the Raspberry Pi TCP server in production listening mode."""
    validate_model_ready()
    from deployment.raspberry_server import main as raspberry_server_main

    LOGGER.info("Server Starting (Listening for external ESP32)...")
    raspberry_server_main()


def start_live_monitoring() -> None:
    """Start the live monitoring pipeline with mock simulation client."""
    validate_model_ready()
    import threading
    from deployment.raspberry_server import RaspberryServer

    LOGGER.info("✓ Live Edge AI Monitoring Starting...")
    client_thread = threading.Thread(target=run_mock_client, daemon=True)
    client_thread.start()
    
    RaspberryServer().serve_forever()


def toggle_demo_fault() -> None:
    """Toggle the demo fault injection flag via file-based IPC."""
    import deployment.esp32_protocol as proto
    from utils.atomic_writer import atomic_write_text

    project_root = Path(__file__).resolve().parent
    outputs_dir = project_root / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    fault_file = outputs_dir / "demo_fault.txt"
    
    current = "OFF"
    if fault_file.exists():
        current = fault_file.read_text(encoding="utf-8").strip().upper()
        
    new_state = "ON" if current == "OFF" else "OFF"
    
    # Save atomically
    atomic_write_text(fault_file, f"{new_state}\n")
    proto.DEMO_FAULT = (new_state == "ON")
    LOGGER.info("✓ Demo Fault Injection toggled: %s", new_state)


def print_menu() -> None:
    """Display the command menu."""
    project_root = Path(__file__).resolve().parent
    fault_file = project_root / "outputs" / "demo_fault.txt"
    demo_status = "OFF"
    if fault_file.exists():
        demo_status = fault_file.read_text(encoding="utf-8").strip().upper()

    print("\nEdge AI Battery Protection System")
    print("=" * 44)
    print("1. Build Dataset")
    print("2. Train AI Model (with Calibration Sweep & Feature Selection)")
    print("3. Test Predictor")
    print("4. Optimize Window Step Size")
    print("5. Start Raspberry Pi Server")
    print("6. Live Edge AI Monitoring")
    print(f"7. Toggle Demo Fault (Current: {demo_status})")
    print("8. Exit")


def handle_choice(choice: str) -> bool:
    """Dispatch the selected menu action. Returns False to exit."""
    actions: dict[str, Callable[[], None]] = {
        "1": build_dataset,
        "2": train_model,
        "3": test_predictor,
        "4": optimize_window_step,
        "5": start_raspberry_server,
        "6": start_live_monitoring,
        "7": toggle_demo_fault,
    }

    if choice == "8":
        LOGGER.info("Exiting application")
        return False

    action = actions.get(choice)
    if action is None:
        LOGGER.warning("Invalid selection: %s", choice)
        return True

    try:
        action()
    except KeyboardInterrupt:
        LOGGER.warning("Operation interrupted by user")
    except Exception as exc:  # noqa: BLE001 - keep CLI resilient
        LOGGER.exception("Action failed: %s", exc)

    return True


def main() -> None:
    """Launch the menu-driven application."""
    configure_logging()
    print("✓ Main orchestrator loaded")

    while True:
        print_menu()
        choice = input("Select an option: ").strip()
        if not handle_choice(choice):
            break


if __name__ == "__main__":
    main()
