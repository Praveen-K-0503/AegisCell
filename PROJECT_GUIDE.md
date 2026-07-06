# AegisCell Project Guide

Project: AegisCell - Edge AI Battery Anomaly Detection and Protection System

This document gives a brief but complete map of the project structure, the role of each folder and key file, the AI model flow, and the commands used to run the software stack.

## What This Project Does

AegisCell is an edge AI battery protection system. It does not predict remaining useful life. It detects abnormal battery behavior early, assigns an anomaly score with Isolation Forest, and converts that score into a safety decision:

- NORMAL: continue monitoring
- WARNING: increase monitoring
- TRIP: isolate the battery immediately

The live runtime flow is:

ESP32 telemetry -> Raspberry Pi server -> feature extraction -> scaler -> Isolation Forest -> decision engine -> relay / LED / buzzer action

## Project Status

- Software architecture: completed
- AI pipeline: completed
- Model training: completed
- Inference: completed
- Decision engine: completed
- Raspberry Pi server: completed
- Hardware / Wokwi integration: next phase

## Folder Purpose

- datasets/: source data for training and experimentation
- datasets/nasa/: NASA battery dataset area used for training inputs
- datasets/oxford/: Oxford battery dataset area reserved for future use
- preprocessing/: signal cleaning and sliding-window utilities
- feature_engineering/: feature extraction from each window
- pipeline/: end-to-end battery preprocessing pipeline
- training/: dataset building and model training scripts
- inference/: prediction and decision logic for runtime use
- deployment/: Raspberry Pi server and ESP32 protocol code
- models/: saved scaler and Isolation Forest artifacts
- outputs/: generated CSV files and reports
- synthetic_data/: synthetic data generation experiments if needed later
- utils/: shared helper functions
- notebooks/: exploration and analysis notebooks

## Key Files And Their Purpose

- main.py: menu-driven entry point for running project tasks
- README.md: short root project summary
- requirements.txt: Python dependencies for the project
- DATASET_BUILDER_REVIEW.md: engineering review and improvements made to dataset_builder.py
- training/dataset_builder.py: builds feature_matrix.csv from NASA data and metadata
- training/train_model.py: trains StandardScaler and Isolation Forest, then saves artifacts
- inference/predictor.py: loads the trained artifacts and runs anomaly prediction
- inference/decision_engine.py: converts anomaly scores into NORMAL, WARNING, or TRIP
- deployment/raspberry_server.py: TCP server that receives live telemetry and runs inference
- deployment/esp32_protocol.py: packet parsing and command formatting for ESP32 communication
- preprocessing/signal_processor.py: raw signal processing helpers
- preprocessing/window_generator.py: sliding window creation with 50-sample windows and 10-sample steps
- feature_engineering/feature_extractor.py: engineered battery feature calculation
- pipeline/battery_pipeline.py: wraps signal processing, windowing, and feature extraction for files

## Training Data And Outputs

Training source:

- NASA Battery Dataset

Metadata attached to each sample:

- Battery_ID
- Experiment_Type
- Ambient_Temperature
- Source_File

Generated outputs:

- outputs/feature_matrix.csv
- outputs/processing_report.json
- outputs/failed_files.txt
- outputs/training_predictions.csv

Saved model artifacts:

- models/scaler.pkl
- models/isolation_forest.pkl

## Model Summary

- Model type: Isolation Forest
- Why this model: unsupervised anomaly detection, lightweight, suitable for Raspberry Pi, and does not require labeled ISC failures
- Input type: engineered features from sliding windows, not raw single-sample telemetry
- Scaler: StandardScaler is applied before inference
- Runtime output: anomaly score and predicted anomaly label

## Feature Engineering Summary

The project uses engineered battery statistics instead of raw values directly:

- Voltage mean, max, min, standard deviation
- Current mean, standard deviation
- Temperature mean, standard deviation
- Voltage delta mean, current delta mean, temperature delta mean
- Voltage range, current range, temperature range

## Windowing Configuration

- Window size: 50 samples
- Step size: 10 samples

## Runtime Flow

1. ESP32 in Wokwi sends live telemetry over Ethernet or LAN TCP.
2. Raspberry Pi server receives the packets.
3. The server buffers telemetry into a rolling window.
4. The feature extractor converts the window into model features.
5. The scaler normalizes the features.
6. Isolation Forest generates an anomaly score.
7. Decision engine converts the score into NORMAL, WARNING, or TRIP.
8. The response is used to drive relay and alert outputs.

## Commands To Run

Run all commands from the project root.

Build the dataset:

```powershell
python -m training.dataset_builder
```

Train the model:

```powershell
python -m training.train_model
```

Train with custom manual contamination override:

```powershell
python -m training.train_model --contamination 0.18
```

Run contamination sweep calibration:

```powershell
python -m training.tune_contamination
```

Run feature split frequency importance audit:

```powershell
python -m training.feature_audit
```

Run sliding window step-size optimizer:

```powershell
python -m training.optimize_window
```

Run latency benchmark on target edge hardware:

```powershell
python -m deployment.latency_benchmark
```

Test inference:

```powershell
python -m inference.predictor
```

Test the decision engine:

```powershell
python -m inference.decision_engine
```

Start the Raspberry Pi TCP server:

```powershell
python -m deployment.raspberry_server
```

Run the main menu dashboard:

```powershell
python main.py
```

## Demo Mode & Fault Injection

The dashboard (`main.py`) provides an interactive simulation environment:
1.  **Toggle Demo Fault**: Choose option `7` to toggle `DEMO_FAULT` (ON/OFF).
2.  **Telemetry Stream**: When you start option `5` (Server) or `6` (Live Monitor), a background client thread connects to `127.0.0.1:8888` automatically.
3.  **Hysteresis Response**: If `DEMO_FAULT` is ON, the client injects micro-short signatures causing the decision state to transition to `WARNING` (after 3 samples) and then `TRIP` (after 2 samples). Toggling it OFF allows recovery to `NORMAL` (after 5 consecutive normal samples).

## Hardware Integration Notes

- Wokwi ESP32 is the simulated telemetry source.
- Raspberry Pi is the live inference gateway.
- The communication path should use private Ethernet LAN.
- The packet format should remain stable and numeric only.
- The Pi should keep the same 50-sample window and 10-sample step used during training.
- Relay behavior should be tied to the decision engine state, not directly to the model output.

## Current Gaps Outside Software

- Final Wokwi-to-Raspberry Pi live validation
- Relay polarity confirmation for the real module
- Physical LED and buzzer wiring verification
- End-to-end timing and stability test under live telemetry

## Practical Tip For Demo Work

For the final demo, keep the system simple and deterministic:

- Do not change packet format mid-test.
- Do not change window size or step size after training.
- Keep the Raspberry Pi as the only inference point.
- Treat the decision engine as the place where safety actions are decided.
