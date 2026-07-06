# AegisCell BMS: Predictive Edge-AI Safety Shield for EV Battery Packs

A hybrid, dual-engine edge safety system that fuses real-time signal processing with unsupervised machine learning to predict, isolate, and mitigate lithium-ion cell failures before they escalate to thermal runaway.

---

## 🌟 Key Innovations

Traditional Battery Management Systems (BMS) are **reactive**—they only isolate the battery *after* a cell has already dropped below safety thresholds or entered a thermal runaway cycle. **AegisCell BMS** introduces a proactive safety shield running at the edge:

1.  **1D Kalman Filter Noise Rejection:** Eliminates high-current electrical noise spikes (from EV motor draw and regeneration) on incoming voltage telemetry lines directly at the edge, reducing false alarms.
2.  **Unsupervised Anomaly Scoring (Isolation Forest):** Trained exclusively on normal battery operation data. By mapping anomaly scores rather than relying on labeled fault datasets, it solves the machine learning *class imbalance problem* and detects novel, unseen cell degradation modes.
3.  **Temporal Sliding Window with Hysteresis:** Gathers a 50-sample sliding window to evaluate trends over time. Integrates a rule-based safety bypass during startup window buffering and employs a 2-sample confirm / 5-sample revert hysteresis engine to prevent relay chattering.
4.  **Directional Culprit Localization:** Calculates cell-level under-voltage and over-voltage deviations relative to the dynamic pack average, pinpointing the exact faulty cell (e.g., Cell 4) on a live 3D Digital Twin without pack disassembly.
5.  **WebGL 3D Digital Twin Dashboard:** A premium, low-latency UI built with React Three Fiber that maps real-time telemetry into dynamic cell casing status colors (Healthy Green ➔ Warning Yellow ➔ Severe Anomaly Orange ➔ Tripped Blinking Red).

---

## 📐 System Architecture

```
+-------------------------------------------------------------------------------------------------+
|                                     AEGISCELL BMS PIPELINE                                      |
+-------------------------------------------------------------------------------------------------+
|  [ESP32 / Cell Sensing] ➔ [1D Kalman Filter] ➔ [Sliding Window Generator (50 samples)]         |
|                                                      │                                          |
|                                                      v                                          |
|  [Relay Cutoff] ◀── [Hysteresis Confirm] ◀── [Isolation Forest AI] ◀── [Feature Extraction]     |
|         │                                                                                       |
|         v                                                                                       |
|  [3D WebGL Digital Twin & Diagnostics Dashboard]                                                |
+-------------------------------------------------------------------------------------------------+
```

---

## 📂 Directory Structure

```text
Model Tata innnovent/
│
├── dashboard/                  # React Vite Frontend App
│   ├── src/
│   │   ├── components/
│   │   │   ├── Battery3D.tsx   # Three.js 3D WebGL Battery Casing Render
│   │   │   └── LiveCharts.tsx  # Rolling Voltage Telemetry Line Charts
│   │   ├── App.tsx             # Main dashboard shell & WebSocket clients
│   │   └── index.css           # Corporate Landing & Dark/Light Styling
│   └── index.html
│
├── deployment/                 # Production edge server scripts
│   ├── esp32_protocol.py       # Local communications serializer
│   ├── latency_benchmark.py    # Sub-millisecond performance audits
│   └── raspberry_server.py     # Main TCP telemetry server & WebSocket broadcaster
│
├── inference/                  # Local Edge AI ML Inference engines
│   ├── decision_engine.py      # Confirmation/reversion hysteresis logic
│   └── predictor.py            # Isolation Forest evaluator & sensor validation
│
├── models/                     # Saved joblib scalers & versioned Isolation Forest trees
│   ├── isolation_forest.pkl
│   └── scaler.pkl
│
├── training/                   # Model building, calibration & tuning scripts
│   ├── dataset_builder.py
│   ├── train_model.py
│   └── tune_contamination.py
│
├── utils/                      # Helper libraries
│   └── atomic_writer.py
│
├── main.py                     # CLI Menu-driven entry point
└── requirements.txt            # Python dependencies
```

---

## 🚀 Installation & Setup

### 1. Python Backend (Raspberry Pi or PC)
Make sure you have Python 3.10+ installed. Navigate to the project root and run:

```bash
# Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install required packages
pip install -r requirements.txt
```

### 2. React Frontend Dashboard
Make sure you have Node.js installed. Navigate to the `dashboard` folder and run:

```bash
cd dashboard
npm install
npm run dev
```
Open **`http://localhost:5173/`** in your browser.

---

## 💻 How to Run the Demo (Hardware-in-the-Loop)

To simulate cell telemetry feeding into your Raspberry Pi server over the internet, we utilize secure SSH tunnels via **Pinggy**.

### 1. Start the Server on the Raspberry Pi
On your Raspberry Pi, run:
```bash
python3 main.py
```
*   Select **`5` (Start Raspberry Pi Server)**. The server will listen for telemetry on port `8888` and host the websocket on port `8765`.

### 2. Start the ESP32 TCP Tunnel on the Raspberry Pi
To let browser simulators connect to your Pi without local network blocks, open a new Pi terminal and tunnel the ESP32 port:
```bash
ssh -p 443 -R 0:127.0.0.1:8888 tcp@free.pinggy.io
```
Copy the public domain and port it outputs (e.g., `tcpproxy.pinggy.link:37547`).

### 3. Run the Wokwi Simulation
1.  Open your ESP32 Wokwi project in the browser.
2.  Update your `sketch.ino` with the new Pinggy server details:
    ```cpp
    const char* serverIP = "tcpproxy.pinggy.link";
    const uint16_t serverPort = 37547;
    ```
3.  Click the green **Play** button to begin streaming voltages.

### 4. Connect the Web Dashboard
1.  Open the Web Dashboard on your PC.
2.  Enter the Pi's local IP address (or the Pinggy HTTP tunnel domain) in the top-right IP address input box and click **Connect**.
3.  Adjust the Wokwi potentiometers. You will watch the 3D cell bodies change color states and isolate cell anomalies dynamically!
