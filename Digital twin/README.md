# IRIS Digital Twin — Railway Simulation Platform

> **Real-time physics simulation of Indian Railway LHB coach with sensor fusion and anomaly detection**

---

## Quick Start

```bash
pip install pygame
python main.py
```

| Key | Action | Key | Action |
|-----|--------|-----|--------|
| ↑/↓ | Throttle/Brake | W | Toggle Rain |
| BACKSPACE | Emergency Stop | +/- | Temperature |
| S | Toggle Sensors | R | Record Data |
| P | Pause | 1-6 | Inject Anomaly |
| T | Start Trip | X | Export XML |
| ESC | Exit | | |

---

## Tech Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| **Core** | Python 3.9+ | Simulation logic, physics, state |
| **Graphics** | Pygame 2.x (SDL2) | 60 FPS rendering, input handling |
| **UI** | Custom (`ui_layout.py`) | Dock/Panel retained-mode layout |
| **Data** | `dataclasses`, `csv`, `xml` | Structured state, logging, export |

**Zero heavy dependencies** — no NumPy/Pandas required.

---

## Physics Engine (100 Hz)

### 1. Davis Resistance
```
R = A + B·v + C·v²
```
| Coefficient | Value | Description |
|-------------|-------|-------------|
| A | 2500 N | Rolling/bearing friction |
| B | 50 N/(m/s) | Flange friction |
| C | 0.6 N/(m/s)² | Aerodynamic drag |

### 2. Grade & Curve Resistance
```
F_grade = m·g·sin(θ)
F_curve = 6116·m_tonnes / R_curve  (Röckl's Formula)
```

### 3. Traction & Adhesion
```
F_max = μ·m·g
```
| Condition | μ (Adhesion) |
|-----------|--------------|
| Dry | 0.35 |
| Wet/Rain | 0.15 |
| Extreme Heat | 0.30 |

**Wheel Slip**: Detected when `F_tractive > F_max` → visual "SLIP!" alert.

### 4. Brake Thermal Model
```
dT/dt = (F_brake·v)/(m_disc·Cp) - k·(T - T_ambient)
```
| Parameter | Value |
|-----------|-------|
| Disc Mass | 50 kg |
| Cp | 460 J/(kg·K) |
| Cooling k | 0.02 /s |
| Max Temp | 600°C |

### 5. 2-DOF Suspension
```
Primary:   k₁ = 1.2 MN/m, c₁ = 50 kN·s/m  (Wheelset → Bogie)
Secondary: k₂ = 0.6 MN/m, c₂ = 30 kN·s/m  (Bogie → Carbody)
```
Outputs vertical displacement (mm) fed to IMU simulation.

### 6. Track Degradation
| Metric | Formula |
|--------|---------|
| Rail Wear | `∫ |F_lateral|·v·dt` |
| Settlement | `∫ v·dt` (simplified) |
| TQI | `100% - wear% - settlement%` |

---

## Sensor Simulation

### LiDAR (YDLIDAR G6)
| Spec | Value |
|------|-------|
| Range | 0.05 – 12 m |
| Angular Res | 0.18° |
| Scan Rate | 12 Hz |
| Base Noise | ±25 mm |

**Noise Model**: `σ = σ_base · (1 + 1.6·G)` where G = vibration in g

**DPCM Compression**: Differential encoding → Compression Ratio (CR) ~5-10x

### IMU
| Spec | Value |
|------|-------|
| Rate | 200 Hz |
| Accel Noise | 0.03 m/s²/√Hz |
| Gyro Noise | 0.003 rad/s/√Hz |
| Bias Walk | Simulated |

**ZUPT**: All readings zero when `v < 0.5 m/s` (stationary mode).

### Camera (Sony IMX273)
| Spec | Value |
|------|-------|
| Resolution | 1440×1080 |
| FPS | 120 |
| Exposure | 0.9 ms |

**Motion Blur**: `blur = (v · t_exp) / pixel_size`

---

## Anomaly Types

| Key | Type | Detection Method |
|-----|------|------------------|
| 1 | Missing Rail Clip | LiDAR profile |
| 2 | Ballast Deficit | Camera + LiDAR |
| 3 | Track Crack | Camera vision |
| 4 | Gauge Drift | LiDAR gauge measurement |
| 5 | Vertical Misalignment | IMU + LiDAR |
| 6 | Rail Wear | LiDAR profile |

---

## Project Structure

```
RAILWAY/
├── main.py           # Core simulation (3100+ lines)
│   ├── DigitalTwinUI      # Main loop, rendering
│   ├── PhysicsModel       # Basic dynamics
│   ├── AdvancedPhysicsModel  # Davis, thermal, suspension
│   ├── TelemetrySimulator # Sensor data generation
│   ├── LidarDPCM          # DPCM compression
│   └── AdvancedIMU        # IMU with bias model
├── ui_layout.py      # Retained-mode UI framework
├── analyze_log.py    # Post-processing charts
├── help.html         # Documentation
└── README.md         # This file
```

---

## Output Files

| File | Format | Content |
|------|--------|---------|
| `simulation_log.csv` | CSV | Time-series telemetry |
| `trip_report_*.xml` | XML | Anomaly inspection report |
| `analysis_report.html` | HTML | Interactive charts |

---

## Key Features

- ✅ **Realistic Physics**: Davis resistance, adhesion, thermal dynamics
- ✅ **Sensor Fidelity**: Noise models, dropout, DPCM compression
- ✅ **Stationary Mode**: Sensors idle when train stops
- ✅ **Environmental Effects**: Rain reduces adhesion, temperature affects sensors
- ✅ **Track Degradation**: Cumulative wear simulation
- ✅ **Trip Recording**: CSV logging + XML reports
- ✅ **Professional UI**: Non-overlapping panels, dark theme

---

## License

Proprietary — IRIS Track Inspection System
