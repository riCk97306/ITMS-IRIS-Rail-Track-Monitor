<div align="center">
  <img src="Indian_Railway_Logo_1.png" alt="IRIS Logo" width="110" />
  <h1>IRIS — Indian Railway Intelligent Scanner</h1>
  <p><strong>Indigenous, Contactless Integrated Track Monitoring System (ITMS) for Real-Time Track Recording & Predictive Maintenance</strong></p>

  <p>
    <img src="https://img.shields.io/badge/SIH%202025-PS%20SIH25020-orange?style=for-the-badge" alt="SIH 2025" />
    <img src="https://img.shields.io/badge/Team-EcoNova%20(57472)-blue?style=for-the-badge" alt="Team EcoNova" />
    <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Flask-Dashboard-000000?style=for-the-badge&logo=flask" alt="Flask" />
    <img src="https://img.shields.io/badge/YOLO-v5%20%26%20v11-00FFFF?style=for-the-badge" alt="YOLO" />
    <img src="https://img.shields.io/badge/STM32-Firmware-03234B?style=for-the-badge&logo=stmicroelectronics" alt="STM32" />
    <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="License" />
  </p>
</div>

---

## Overview

**IRIS (Indian Railway Intelligent Scanner)** is an indigenous, contactless **Integrated Track Monitoring System (ITMS)** developed by **Team EcoNova (Team ID: 57472)** for **Smart India Hackathon 2025 (Problem Statement ID: SIH25020)**.

Indian Railways traditionally relies on expensive imported track recording systems (up to ~₹18 crore) that are difficult to customize for local conditions. IRIS delivers a modular, plug-and-play multi-sensor platform under **₹100,000** (~99% cost reduction), designed for **RDSO** and **EN 13848** compliance with real-time computer vision, 360° LiDAR profiling, IMU/GPS fusion, a unified web command dashboard, and a physics-based Digital Twin simulator.

---

## Key Highlights & Performance Targets

| Parameter | Standard Requirement | IRIS Target / Achieved |
| :--- | :--- | :--- |
| **Gauge Accuracy** | ±0.5 mm | **±0.3 mm** |
| **Alignment Accuracy** | ±2.0 mm | **±1.5 mm** |
| **Sampling Interval** | ≤ 25 cm | **≤ 25 cm** (Nyquist-validated for up to 200 km/h) |
| **GPS Localization** | Sub-meter | **~0.5 m** (GPS + IMU + Hall encoder fusion) |
| **IMU Sampling Rate** | ≥ 100 Hz | **1 kHz** |
| **Data Compression** | — | **20:1** (AI-Adaptive DPCM) |
| **System Cost** | ~₹18 Cr (Imported) | **< ₹100,000** (Indigenous, 99% cost savings) |

---

## Visual Showcase

### 1. Live Rail Gauge & Deflection Dashboard
Real-time Indian Broad Gauge (`1.676 m`) measurement using Canny + Hough line detection alongside live rail deflection angle and track clearance status.

![IRIS Rail Gauge Dashboard](docs/images/dashboard_gauge.png)

### 2. Multi-Sensor Telemetry & GPS Tracking
Live streaming of environmental sensors (temperature, barometric pressure), 3-axis magnetometer, wheel rotation cycles, chainage distance, GPS map position, and IP camera feed.

![IRIS Sensor Data Dashboard](docs/images/dashboard_sensors.png)

### 3. Foreign Object & Depth Detection (MMD SOD)
Real-time track obstruction detection (`YOLOv5s`) combined with monocular depth estimation (`Depth-Anything-V2`) and one-click Excel/HTML report export.

![IRIS Foreign Object Detection](docs/images/dashboard_mmd_sod.png)

### 4. 360° LiDAR Control & Point Cloud
Interactive polar point cloud viewer with adjustable range, trail history, point size, scan rate (SPS) monitoring, recording, and instant Excel/HTML export.

![IRIS LiDAR Control](docs/images/dashboard_lidar.png)

### 5. Hardware Prototype (`IRIS V1.0`)
Physical test rig integrating STM32 microcontrollers, Hall-effect wheel encoder, 360° LiDAR mount, GPS/magnetometer node, and rail section.

![IRIS V1.0 Hardware Prototype](docs/images/hardware_prototype.jpeg)

### 6. AI Component & Defect Detection (`YOLO11`)
Sample inference outputs from the custom-trained YOLO11 railway component model (`IndianRailways/script_model/`), detecting intact fasteners, missing/defective clips, and fishplates.

| Fastener Present (`0.84` / `0.61`) | Fastener Defect (`0.85`) | Perfect Fishplate (`0.59`) |
| :---: | :---: | :---: |
| ![Fastener Present](docs/images/yolo_fastener_present.jpg) | ![Fastener Defect](docs/images/yolo_fastener_defect.jpg) | ![Perfect Fishplate](docs/images/yolo_fishplate.jpg) |

---

## System Architecture & Modules

### 1. Unified Command Server (`unified_system.py` + `unified_dashboard.html`)
A multi-threaded Flask web application (`http://localhost:5000`) that fuses all subsystems into a single operator interface:
- **OpenCV Rail Gauge Worker**: Computes track gauge distance in meters using calibrated ROI (`OpenCV_Final/calib.json`).
- **LiDAR Serial Worker (`COM9`)**: Parses 360° LiDAR packets and Hall-effect rotation counts (`CNT:<n>`), detects rail deflection/gaps, and supports JSON recording + Excel/HTML export.
- **Aux Sensor Node (`COM13`)**: Streams 3-axis magnetometer, temperature, pressure, cycle count, and GPS coordinates.
- **Foreign Object Detector**: Runs `YOLOv5s` (`foreign object on track/yolov5s.pt`) on the track ROI and queues anomaly snapshots.
- **Component Defect Worker**: Runs custom-trained `YOLO11` (`IndianRailways/script_model/`) to inspect fasteners and fishplates.

### 2. Rail Gauge Computer Vision (`OpenCV_Final/opencv_script.py`)
Multiprocessing Canny edge + Hough transform pipeline with temporal smoothing and calibration (`calib.json`) for high-FPS gauge estimation.

### 3. Foreign Object Detection (`foreign object on track/detect_anomaly.py`)
Standalone `YOLOv5s` track intrusion detector that monitors a configurable `TRACK_ROI`, estimates physical object dimensions via `PIXELS_PER_METER`, and saves timestamped anomaly snapshots.

### 4. Railway Component Inspection (`IndianRailways/`)
Custom `YOLO11` training and inference pipeline (`training_model.py`, `model_test.py`) trained on 5 track component classes (`data.yaml`):
- `Fastner_Present`
- `Fastner_Defect`
- `Perfect_Fishplate`
- `Missing_Bolt`
- `other Fastner_Present`

### 5. Monocular Depth Pipeline (`Depth-Anything-V2/`)
Integrates **Depth-Anything-V2** with a calibrated distance lookup table (`create_lut.py`, `lut.csv`) and `process_video_depth.py` / `video_depth_pipeline.py` to map pixel intensities to physical distances across track zones.

### 6. STM32 Microcontroller Firmware (`Firmware/`)
- `Stm32_lider.ino`: Forwards hardware serial LiDAR data (`128000` baud), drives motor PWM, auto-calibrates the analog Hall sensor, and emits `CNT:<count>` pulses.
- `Stm32_sensor.ino`: Reads HMC5883L 3-axis magnetometer over I²C (`PB6`/`PB7`), applies calibration offsets, counts wheel rotations via hardware interrupt, and transmits CSV telemetry (`115200` baud).

### 7. IRIS Digital Twin Simulator (`Digital twin/`)
A 100 Hz Pygame physics & sensor simulation platform (`main.py`, `ui_layout.py`, `analyze_log.py`) modeling:
- **Train Dynamics**: Davis resistance, Röckl curve resistance, grade forces, wheel-rail adhesion & slip, and brake disc thermal dynamics.
- **2-DOF Suspension & Track Degradation**: Primary/secondary suspension vertical displacement, rail wear, and Track Quality Index (TQI).
- **Sensor Models**: YDLIDAR G6 with vibration-coupled noise & DPCM compression, 200 Hz IMU with ZUPT, and Sony IMX273 motion blur.
- **Fault Injection**: Interactive injection of missing rail clips, ballast deficit, track cracks, gauge drift, vertical misalignment, and rail wear, with CSV/XML/HTML reporting.

---

## Hardware Stack

| Component | Role | Interface / Specs |
| :--- | :--- | :--- |
| **NVIDIA RTX 3050 / Jetson Nano** | Edge AI Compute | CUDA / TensorRT inference |
| **STM32F407** | Real-Time Control & Sync | 168 MHz, UART / I²C / PWM |
| **RPLIDAR A1 / YDLIDAR** | 360° Track & Clearance Scan | UART (`128000` baud) |
| **BNO055 / HMC5883L** | IMU & 3-Axis Magnetometer | I²C |
| **u-blox NEO-6M** | Geospatial Tagging | UART |
| **Hall-Effect Wheel Encoder** | Chainage & Speed | Interrupt / Analog (`3.45 m/rev`) |
| **Global Shutter / IP Camera** | Visual & Gauge Inspection | USB / RTSP / HTTP MJPEG |

---

## Getting Started

### Prerequisites
- Python 3.10+ (tested on Python 3.11)
- Arduino IDE / STM32CubeIDE (for flashing `Firmware/*.ino`)
- Optional: NVIDIA GPU with CUDA for real-time YOLO & Depth-Anything-V2 inference

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/riCk97306/ITMS-IRIS-Rail-Track-Monitor.git
cd ITMS-IRIS-Rail-Track-Monitor

# 2. Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

### Running the Unified Dashboard

```bash
python unified_system.py
```
Then open `http://localhost:5000` in your browser (or double-click `IRIS_V1.0.bat` / `run.bat` on Windows).

> **Note:** Update serial port names (`COM9` for LiDAR, `COM13` for the Sensor Node) and the IP camera URL in `unified_system.py` (or directly in the dashboard UI) to match your hardware setup.

### Running Individual Modules

- **Digital Twin Simulator:**
  ```bash
  cd "Digital twin"
  python main.py
  ```
- **Standalone Foreign Object Detector:**
  ```bash
  cd "foreign object on track"
  python detect_anomaly.py
  ```
- **Standalone LiDAR + Hall Visualizer:**
  ```bash
  python read_serial15.py
  ```
- **Depth-Anything-V2 Video Pipeline:**
  > Download `depth_anything_v2_vits.pth` into `Depth-Anything-V2/checkpoints/` before running.
  ```bash
  cd Depth-Anything-V2
  python create_lut.py
  python process_video_depth.py --video path/to/track.mp4 --encoder vits
  ```

---

## Project Structure

```text
ITMS-IRIS-Rail-Track-Monitor/
├── unified_system.py             # Main Flask server & multi-sensor orchestrator
├── unified_dashboard.html        # Unified 5-tab web command center
├── index.html                    # Standalone LiDAR deflection gauge UI
├── read_serial15.py              # Tkinter + Matplotlib LiDAR & Hall visualizer
├── visualizer.py                 # Serial telemetry CLI monitor
├── camview.py                    # IP camera stream viewer
├── lidar_settings.json           # Default LiDAR UI configuration
├── IRIS_V1.0.bat / run.bat       # Windows one-click launchers
├── Firmware/
│   ├── Stm32_lider.ino           # STM32 LiDAR bridge & Hall sensor counter
│   └── Stm32_sensor.ino          # STM32 I2C magnetometer & rotation telemetry
├── OpenCV_Final/
│   ├── opencv_script.py          # Multiprocessing Canny+Hough gauge measurement
│   └── calib.json                # Camera-to-meter calibration parameters
├── foreign object on track/
│   ├── detect_anomaly.py         # Standalone YOLOv5s track intrusion detector
│   ├── requirements.txt
│   └── yolov5s.pt                # YOLOv5s pretrained weights
├── IndianRailways/
│   ├── data.yaml                 # 5-class fastener & fishplate dataset config
│   └── script_model/
│       ├── training_model.py     # YOLO11 training pipeline
│       ├── model_test.py         # Inference, evaluation & ONNX/TorchScript export
│       ├── yolo11n.pt            # YOLO11n base weights
│       └── railway_yolo11/       # Training config (args.yaml) & metrics (results.csv)
├── Depth-Anything-V2/
│   ├── depth_anything_v2/        # Depth-Anything-V2 core model
│   ├── metric_depth/             # Metric depth estimation module
│   ├── create_lut.py             # Intensity-to-distance LUT generator
│   ├── process_video_depth.py    # Automated frame depth & zone analysis
│   └── video_depth_pipeline.py   # End-to-end depth video pipeline
├── Digital twin/
│   ├── main.py                   # 100 Hz Pygame physics & sensor simulator
│   ├── ui_layout.py              # Retained-mode UI framework
│   ├── analyze_log.py            # Post-simulation telemetry & chart generator
│   └── README.md                 # Digital Twin technical documentation
├── docs/images/                  # Dashboard screenshots & prototype photos
├── requirements.txt              # Top-level Python dependencies
├── .gitignore
└── LICENSE                       # MIT License
```

---

## Team EcoNova — Contributors

| Member | Role | GitHub |
| :--- | :--- | :--- |
| **Namrata Roy** | Team Lead | [@namrata-gif63](https://github.com/namrata-gif63) |
| **Rick Ghosh** | Hardware–Software Integration & AI-Based Unified Dashboard | [@riCk97306](https://github.com/riCk97306) |
| **AGENTSUBHRA007** | AI / ML & IRIS Digital Twin | [@AGENTSUBHRA007](https://github.com/AGENTSUBHRA007) |
| **deyr2805** | AI / ML & Depth-Anything-V2 Pipeline | [@deyr2805](https://github.com/deyr2805) |
| **rishav-13570** | Hardware Model & Prototyping | [@rishav-13570](https://github.com/rishav-13570) |

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
*(Note: The `Depth-Anything-V2/` submodule retains its original upstream `LICENSE`.)*

---

<div align="center">
  Made with ❤️ by <strong>Team EcoNova</strong> for <strong>Smart India Hackathon 2025</strong>
</div>


