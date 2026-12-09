import logging
import math
import random
import time
import csv
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
from enum import Enum
from datetime import datetime
import webbrowser
import os

# Optional imports for Excel and chart export
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.chart import LineChart, PieChart, Reference
    from openpyxl.utils.dataframe import dataframe_to_rows
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False

try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

# Import TripReportGenerator from analyze_log
from analyze_log import TripReportGenerator as AnalyzeReportGenerator

import pygame


# -----------------------
# Configuration and data
# -----------------------
WIDTH, HEIGHT = 1280, 760
RAIL_Y = int(HEIGHT * 0.68)
FPS = 60
GRAVITY = 9.81
FIXED_DT = 0.01

# Physics Constants
ADHESION_DRY = 0.35
ADHESION_WET = 0.15
MAX_POWER_WATTS = 800000.0  # 800 kW for faster train
BRAKE_LAG_TC = 1.5  # Time constant for brake pressure (seconds)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Industrial Grade Color Palette (Boeing Avionics / Tesla Autopilot Style)
PALETTE = {
    # Core colors
    "bg": (12, 14, 18),              # #0C0E12 charcoal
    "panel": (20, 24, 32),            # Dark panel base
    "panel_bg": (16, 20, 28),         # Panel background
    "panel_border": (45, 55, 70),     # Subtle border
    
    # Accent colors
    "accent": (0, 209, 255),          # #00D1FF cyan (primary)
    "accent2": (2, 255, 120),         # #02FF78 neon green
    
    # Status colors
    "good": (2, 255, 120),            # #02FF78 green
    "warn": (255, 179, 0),            # #FFB300 amber
    "bad": (255, 74, 74),             # #FF4A4A fault red
    "limit": (255, 74, 74),           # Same as bad
    
    # Text
    "text": (232, 232, 232),          # #E8E8E8 light gray
    "muted": (120, 130, 145),         # Muted gray
    "header_text": (255, 255, 255),   # Pure white for headers
    
    # Infrastructure
    "rail": (85, 90, 100),            # Metallic rail
    "coach": (180, 185, 195),         # Silver coach
    "grid": (30, 35, 45),             # Subtle grid
    "header_bg": (18, 22, 30),        # Header background
    
    # Glass panel (RGBA for transparency effects)
    "glass_fill": (255, 255, 255, 15),
    "glass_border": (255, 255, 255, 30),
}

FEATURES = [
    "Track Geometry Monitoring",
    "Rail Profile & Wear",
    "Fastener / Ballast Detection",
    "Predictive Maintenance",
    "Real-time Speed Restriction",
    "Work-Order Dispatch",
    "Multi-Agent Coordination",
    "Cost-Effective & Indigenous",
]

FEATURE_MATRIX: List[Tuple[str, Dict[str, bool]]] = [
    (
        "IRIS (Our Model)",
        {name: True for name in FEATURES},
    ),
    (
        "Pavemetrics (LRAIL)",
        {
            "Track Geometry Monitoring": True,
            "Rail Profile & Wear": True,
            "Fastener / Ballast Detection": True,
            "Predictive Maintenance": False,
            "Real-time Speed Restriction": False,
            "Work-Order Dispatch": False,
            "Multi-Agent Coordination": False,
            "Cost-Effective & Indigenous": False,
        },
    ),
    (
        "ENSCO",
        {
            "Track Geometry Monitoring": True,
            "Rail Profile & Wear": True,
            "Fastener / Ballast Detection": True,
            "Predictive Maintenance": True,
            "Real-time Speed Restriction": False,
            "Work-Order Dispatch": False,
            "Multi-Agent Coordination": False,
            "Cost-Effective & Indigenous": False,
        },
    ),
]

STANDARD_REQUIREMENTS: Dict[str, str] = {
    "Gauge Accuracy": "+/-0.5 mm",
    "Alignment Accuracy": "+/-2 mm",
    "Sampling Interval": "<= 25 cm",
    "GPS Localization": "Sub-meter",
    "IMU Rate": ">= 100 Hz",
}

ACHIEVED: Dict[str, str] = {
    "Gauge Accuracy": "+/-0.3 mm",
    "Alignment Accuracy": "+/-1.5 mm",
    "Sampling Interval": "2 x 120 fps cameras",
    "GPS Localization": "~0.5 m",
    "IMU Rate": "1 kHz",
}

# ============================================================================
# RDSO SPECIFICATIONS - Indian Railway Track Geometry Standards
# ============================================================================
RDSO_SPECIFICATIONS = {
    # Track Geometry Tolerances (RDSO Schedule of Dimensions)
    "gauge_tolerance_mm": 0.5,              # ±0.5mm gauge accuracy for Class A/B
    "alignment_tolerance_mm": 2.0,          # ±2mm twist/alignment (BG > 100 km/h)
    "unevenness_tolerance_mm": 3.0,         # Longitudinal level variation
    "cross_level_tolerance_mm": 2.0,        # Cross-level tolerance
    "twist_tolerance_mm_3m": 2.0,           # Twist over 3m base
    
    # Measurement System Requirements (PTGMS Spec)
    "sampling_interval_cm": 25.0,           # ≤25cm sampling at max survey speed
    "gps_accuracy_m_per_km": 1.0,           # ±1m per km position accuracy
    "imu_min_rate_hz": 100,                 # Minimum inertial rate
    "max_survey_speed_kmh": 140,            # RDSO max survey speed for BG
    
    # Track Configuration (Indian BG)
    "track_gauge_mm": 1676,                 # Broad Gauge nominal
    "rail_height_mm": 172,                  # 60 kg/m rail (60E1)
    "rail_head_width_mm": 72,               # 60E1 rail head
    
    # Detection Requirements
    "crack_detection_mm": 0.5,              # Minimum detectable crack width
    "wear_measurement_mm": 0.1,             # Rail wear precision
    "profile_points_per_rail": 100,         # Minimum profile resolution
}

# Component-based Calculation Constants
COMPONENT_SPECS = {
    "camera_mount_height_m": 1.2,           # Mounting height above rail
    "subpixel_accuracy_factor": 0.2,        # Edge detection sub-pixel accuracy
    "lidar_vibration_coefficient": 1.6,     # α in σ = σ_base × (1 + α × V_g)
    "imu_integration_time_s": 0.1,          # Integration window
    "stereo_baseline_accuracy": 0.01,       # 1% baseline error
}


@dataclass
class LidarSpec:
    model: str
    range_min_m: float
    range_max_m: float
    angular_res_deg: float
    scan_rate_hz: float
    sample_rate_hz: int
    wavelength_nm: int
    accuracy_mm: float
    channels: int


@dataclass
class CameraSpec:
    model: str
    resolution: Tuple[int, int]
    fps: int
    exposure_ms: float
    fov_deg: float
    baseline_m: float
    pixel_size_um: float


class AnomalyType(Enum):
    """Classification of track anomalies detected by IRIS sensors."""
    MISSING_CLIP = ("Missing Rail Clip", "LiDAR")
    BALLAST_ISSUE = ("Ballast Degradation", "LiDAR")
    TRACK_CRACK = ("Track Crack", "Camera")
    GAUGE_DRIFT = ("Gauge Drift", "LiDAR+Camera")
    VERTICAL_MISALIGNMENT = ("Vertical Misalignment", "IMU")
    RAIL_WEAR = ("Rail Wear", "Camera")
    
    def __init__(self, description: str, detected_by: str):
        self.description = description
        self.detected_by = detected_by


@dataclass
class ScanAnomaly:
    """Detected track anomaly with classification."""
    position_m: float
    severity: float
    anomaly_type: AnomalyType
    label: str = ""
    created_at: float = field(default_factory=time.time)
    
    def __post_init__(self):
        if not self.label:
            self.label = self.anomaly_type.description

    def age(self) -> float:
        return time.time() - self.created_at


@dataclass
class AdvancedPhysicsModel:
    """
    Advanced physics simulation for realistic train dynamics.
    Based on railway engineering standards (Davis, Kalker, Hertz).
    """
    # ========== DAVIS RESISTANCE COEFFICIENTS (R = A + Bv + Cv²) ==========
    davis_A: float = 2500.0      # N - Rolling resistance (bearing, wheel-rail)
    davis_B: float = 50.0        # N/(m/s) - Mechanical resistance
    davis_C: float = 0.6         # N/(m/s)² - Aerodynamic drag
    
    # ========== WHEEL-RAIL CONTACT (Hertz + Kalker) ==========
    wheel_radius_m: float = 0.46       # LHB wheel radius
    wheel_mass_kg: float = 800.0       # Per wheel
    contact_patch_mm: float = 12.0     # Hertz contact ellipse semi-axis
    kalker_coeff: float = 10.0e6       # Creep force coefficient (N)
    
    # ========== ADHESION ==========
    adhesion_dry: float = 0.35         # μ dry
    adhesion_wet: float = 0.15         # μ wet
    adhesion_current: float = 0.35     # Current adhesion
    wheel_slip: float = 0.0            # Current slip ratio (0-1)
    slip_threshold: float = 0.02       # Slip detection threshold
    
    # ========== 2-DOF SUSPENSION MODEL ==========
    # Primary (wheelset ↔ bogie frame)
    k_primary: float = 1.2e6           # N/m - Spring stiffness
    c_primary: float = 50000.0         # Ns/m - Damping
    m_bogie: float = 3000.0            # kg - Bogie mass
    z_primary: float = 0.0             # m - Primary deflection
    v_primary: float = 0.0             # m/s - Primary velocity
    
    # Secondary (bogie ↔ car body)
    k_secondary: float = 0.6e6         # N/m
    c_secondary: float = 80000.0       # Ns/m
    m_carbody: float = 50000.0         # kg - Car body mass
    z_secondary: float = 0.0           # m - Secondary deflection
    v_secondary: float = 0.0           # m/s - Secondary velocity
    
    # ========== THERMAL PHYSICS ==========
    brake_temp_c: float = 25.0         # Current brake disc temperature
    motor_temp_c: float = 45.0         # Traction motor temperature
    ambient_temp_c: float = 25.0       # Ambient temperature
    brake_cp: float = 500.0            # J/(kg·K) - Brake specific heat
    brake_mass_kg: float = 80.0        # Brake disc mass
    brake_cooling_k: float = 0.02      # Cooling coefficient (1/s)
    
    # ========== TRACK DEGRADATION ==========
    ballast_stiffness_pct: float = 100.0   # % of nominal
    rail_wear_mm: float = 0.0              # Cumulative wear
    track_quality_index: float = 1.0       # TQI (1.0 = perfect)
    settlement_mm: float = 0.0             # Ballast settlement
    
    # ========== ENERGY & REGENERATION ==========
    regen_efficiency: float = 0.75         # Regenerative braking efficiency
    energy_consumed_kwh: float = 0.0       # Total consumed
    energy_regenerated_kwh: float = 0.0    # Total regenerated
    
    def calculate_davis_resistance(self, velocity_mps: float, mass_kg: float) -> float:
        """Calculate total running resistance using Davis equation."""
        return self.davis_A + self.davis_B * velocity_mps + self.davis_C * velocity_mps ** 2
    
    def calculate_gradient_force(self, mass_kg: float, grade_pct: float) -> float:
        """Calculate force due to gradient."""
        theta = math.atan(grade_pct / 100.0)
        return mass_kg * GRAVITY * math.sin(theta)
    
    def calculate_curve_resistance(self, mass_kg: float, curve_radius_m: float) -> float:
        """Calculate curve resistance using Röckl formula."""
        if curve_radius_m < 10:
            return 0.0
        return 6116.0 * (mass_kg / 1000.0) / curve_radius_m  # N
    
    def calculate_adhesion_limit(self, mass_kg: float) -> float:
        """Calculate maximum tractive force before wheel slip."""
        return self.adhesion_current * mass_kg * GRAVITY
    
    def update_wheel_slip(self, tractive_force: float, mass_kg: float) -> bool:
        """Check and update wheel slip status."""
        adhesion_limit = self.calculate_adhesion_limit(mass_kg)
        if tractive_force > adhesion_limit:
            self.wheel_slip = min(1.0, (tractive_force - adhesion_limit) / adhesion_limit)
            return True
        else:
            self.wheel_slip = max(0.0, self.wheel_slip - 0.1)  # Recover
            return False
    
    def update_brake_temperature(self, dt: float, brake_force: float, velocity_mps: float):
        """Update brake disc temperature based on heating and cooling."""
        # Heat input: Q = F * v
        heat_input = brake_force * velocity_mps
        # Temperature rise: dT/dt = Q/(m*cp) - k*(T - T_ambient)
        dT = (heat_input / (self.brake_mass_kg * self.brake_cp) - 
              self.brake_cooling_k * (self.brake_temp_c - self.ambient_temp_c)) * dt
        self.brake_temp_c += dT
        self.brake_temp_c = max(self.ambient_temp_c, min(600.0, self.brake_temp_c))
    
    def update_suspension(self, dt: float, track_excitation: float):
        """Update 2-DOF suspension model."""
        # Primary suspension dynamics (simplified)
        a_primary = (self.k_primary * (track_excitation - self.z_primary) - 
                     self.c_primary * self.v_primary) / self.m_bogie
        self.v_primary += a_primary * dt
        self.z_primary += self.v_primary * dt
        
        # Secondary suspension dynamics
        a_secondary = (self.k_secondary * (self.z_primary - self.z_secondary) - 
                       self.c_secondary * self.v_secondary) / self.m_carbody
        self.v_secondary += a_secondary * dt
        self.z_secondary += self.v_secondary * dt
        
        # Damping
        self.z_primary *= 0.99
        self.z_secondary *= 0.99
    
    def update_adhesion(self, is_raining: bool, temperature_c: float):
        """Update adhesion coefficient based on environmental conditions."""
        base = self.adhesion_wet if is_raining else self.adhesion_dry
        # Temperature effect (reduced adhesion at extremes)
        temp_factor = 1.0 - 0.005 * abs(temperature_c - 25.0)
        self.adhesion_current = base * max(0.6, min(1.0, temp_factor))
    
    def update_track_degradation(self, dt: float, lateral_force: float, velocity_mps: float):
        """Simulate track degradation over time."""
        # Rail wear: proportional to lateral force and speed
        wear_rate = 1e-10 * abs(lateral_force) * velocity_mps
        self.rail_wear_mm += wear_rate * dt
        
        # Ballast settlement (very slow)
        self.settlement_mm += 1e-9 * velocity_mps * dt
        
        # Update track quality index
        self.track_quality_index = max(0.5, 1.0 - self.rail_wear_mm * 0.01 - self.settlement_mm * 0.001)
    
    def get_cant_effect(self, velocity_mps: float, curve_radius_m: float, cant_mm: float = 100.0) -> float:
        """Calculate effective lateral acceleration considering cant."""
        if curve_radius_m < 10:
            return 0.0
        centrifugal = velocity_mps ** 2 / curve_radius_m
        cant_compensation = GRAVITY * math.tan(cant_mm / 1500.0)  # 1500mm gauge
        return centrifugal - cant_compensation


class TelemetrySimulator:
    """
    Generates realistic-ish telemetry for a single-plane YDLIDAR
    and dual high-speed cameras mounted under a rail coach.
    """

    def __init__(self) -> None:
        self.lidar = LidarSpec(
            model="YDLIDAR G6 (905 nm)",
            range_min_m=0.05,
            range_max_m=12.0,
            angular_res_deg=0.18,
            scan_rate_hz=12.0,
            sample_rate_hz=18000,
            wavelength_nm=905,
            accuracy_mm=25.0,
            channels=1,
        )
        self.camera = CameraSpec(
            model="Sony IMX273 (global shutter)",
            resolution=(1440, 1080),
            fps=120,
            exposure_ms=0.9,
            fov_deg=74.0,
            baseline_m=0.6,
            pixel_size_um=3.45,
        )
        self.imu_rate_hz = 1000
        self.gps_error_m = 0.5
        self.time_accum = 0.0
        self.frame_id = 0

    def tick(self, dt: float, speed_mps: float) -> Dict[str, float]:
        self.time_accum += dt
        self.frame_id += 1

        # ========== STATIONARY MODE: Sensors idle when train is stopped ==========
        if speed_mps < 0.5:
            # Train is stopped - sensors show baseline/idle values
            return {
                "vibration_g": 0.0,
                "lidar_noise_mm": 0.0,
                "lidar_dropout": 0.0,
                "lidar_points_per_scan": 0,
                "lidar_scan_rate": 0.0,
                "exposure_ms": self.camera.exposure_ms,
                "motion_blur_index": 0.0,
                "light_level_lux": 120.0,
                "imu_rate_hz": 0.0,
                "gyro_drift_dps": 0.0,
                "gps_error_m": 0.0,
                "frame_id": self.frame_id,
                "sensor_status": "IDLE",
            }

        # ========== ACTIVE MODE: Full sensor simulation ==========
        vibration_g = 0.05 + 0.01 * speed_mps + abs(math.sin(self.time_accum * 3)) * 0.18
        lidar_noise_mm = self.lidar.accuracy_mm * (1.0 + vibration_g * 1.6)
        dropout = max(0.0, min(0.22, 0.015 + vibration_g * 0.12 + random.uniform(-0.01, 0.02)))

        exposure_ms = max(0.35, self.camera.exposure_ms * (1.0 + vibration_g * 0.4))
        motion_blur_index = min(1.0, (speed_mps / 35.0) + vibration_g * 0.6)
        light_level_lux = 120.0 + 20.0 * math.sin(self.time_accum * 0.5)

        gyro_drift_dps = 0.02 + vibration_g * 0.08
        gps_error = max(0.35, self.gps_error_m + random.uniform(-0.05, 0.05))

        return {
            "vibration_g": vibration_g,
            "lidar_noise_mm": lidar_noise_mm,
            "lidar_dropout": dropout,
            "lidar_points_per_scan": int(self.lidar.sample_rate_hz / self.lidar.scan_rate_hz),
            "lidar_scan_rate": self.lidar.scan_rate_hz,
            "exposure_ms": exposure_ms,
            "motion_blur_index": motion_blur_index,
            "light_level_lux": light_level_lux,
            "imu_rate_hz": self.imu_rate_hz,
            "gyro_drift_dps": gyro_drift_dps,
            "gps_error_m": gps_error,
            "frame_id": self.frame_id,
            "sensor_status": "ACTIVE",
        }


class LidarDPCM:
    """
    Advanced LiDAR measurement model with DPCM encoding/decoding.
    
    Implements the mathematical model:
    r_m = r_true + b_r + n_r
    where:
    - b_r = systematic bias
    - n_r ~ N(0, σ_r²) with σ_r = σ_base * (1 + α * V_g)
    
    DPCM uses 2-tap linear predictor: r_hat[k] = 2*r[k-1] - r[k-2]
    """
    
    def __init__(self, num_beams: int = 720, scan_rate_hz: float = 10.0):
        # LiDAR configuration
        self.num_beams = num_beams  # K beams per scan
        self.scan_rate_hz = scan_rate_hz
        self.angular_res_rad = 2 * math.pi / num_beams
        
        # Noise model parameters (from specification)
        self.sigma_base_m = 0.025  # 25mm base accuracy
        self.alpha = 1.6  # Vibration scaling factor
        self.bias_r = 0.002  # 2mm systematic bias
        self.dropout_base = 0.015  # Base dropout probability
        
        # DPCM parameters
        self.quantization_step = 0.02  # 2cm quantization (q)
        self.use_linear_predictor = True  # 2-tap vs 1-tap
        
        # State for DPCM encoding
        self.prev_scan_1: List[float] = [0.0] * num_beams
        self.prev_scan_2: List[float] = [0.0] * num_beams
        self.scan_count = 0
        
        # Statistics
        self.total_bits_encoded = 0
        self.total_samples = 0
        
    def generate_scan(self, base_profile: List[float], vibration_g: float) -> Dict:
        """
        Generate a LiDAR scan with realistic noise model.
        
        Args:
            base_profile: Ground truth ranges for each beam
            vibration_g: Current vibration level in g
            
        Returns:
            Dictionary with raw ranges, encoded data, and statistics
        """
        # Calculate noise standard deviation: σ_r = σ_base * (1 + α * V_g)
        sigma_r = self.sigma_base_m * (1.0 + self.alpha * vibration_g)
        
        # Calculate dropout probability
        p_dropout = min(0.25, self.dropout_base + vibration_g * 0.12)
        
        raw_ranges = []
        valid_flags = []
        
        for k in range(self.num_beams):
            # Check for dropout
            if random.random() < p_dropout:
                raw_ranges.append(float('inf'))
                valid_flags.append(False)
            else:
                # Measured range with noise and bias
                r_true = base_profile[k] if k < len(base_profile) else 5.0
                n_r = random.gauss(0, sigma_r)
                r_m = r_true + self.bias_r + n_r
                raw_ranges.append(max(0.05, r_m))  # Min range clamp
                valid_flags.append(True)
        
        # DPCM encode
        encoded_data = self._dpcm_encode(raw_ranges, valid_flags)
        
        # Decode for verification (and plotting)
        decoded_ranges = self._dpcm_decode(encoded_data)
        
        # Update state
        self.prev_scan_2 = self.prev_scan_1.copy()
        self.prev_scan_1 = raw_ranges.copy()
        self.scan_count += 1
        
        return {
            "ranges": decoded_ranges,
            "encoded_indices": encoded_data["indices"],
            "valid_flags": valid_flags,
            "sigma_r_mm": sigma_r * 1000,
            "dropout_rate": sum(1 for v in valid_flags if not v) / len(valid_flags),
            "compression_ratio": encoded_data["compression_ratio"],
            "bits_per_sample": encoded_data["avg_bits"],
        }
    
    def _dpcm_encode(self, ranges: List[float], valid: List[bool]) -> Dict:
        """DPCM encode a scan using 2-tap linear predictor."""
        indices = []
        bits_total = 0
        
        for k in range(self.num_beams):
            if not valid[k]:
                # Special overflow code for dropout
                indices.append(None)
                bits_total += 4  # Fixed code for dropout
            elif k == 0:
                # First sample: send absolute (or differential from last scan)
                r0 = ranges[k] if math.isfinite(ranges[k]) else 5.0
                indices.append(int(r0 / self.quantization_step))
                bits_total += 16  # Full precision for sync
            elif k == 1:
                # Second sample: simple difference
                # Handle infinity from previous dropout
                prev = ranges[k-1] if math.isfinite(ranges[k-1]) else 5.0
                curr = ranges[k] if math.isfinite(ranges[k]) else prev
                e = curr - prev
                idx = int(round(e / self.quantization_step))
                idx = max(-1000, min(1000, idx))  # Clamp to prevent overflow
                indices.append(idx)
                bits_total += self._estimate_bits(idx)
            else:
                # 2-tap linear predictor: r_hat = 2*r[k-1] - r[k-2]
                # Handle infinity values
                r_k2 = ranges[k-2] if math.isfinite(ranges[k-2]) else 5.0
                r_k1 = ranges[k-1] if math.isfinite(ranges[k-1]) else r_k2
                r_k = ranges[k] if math.isfinite(ranges[k]) else r_k1
                
                if self.use_linear_predictor:
                    r_hat = 2 * r_k1 - r_k2
                else:
                    r_hat = r_k1
                
                e = r_k - r_hat
                idx = int(round(e / self.quantization_step))
                idx = max(-1000, min(1000, idx))  # Clamp to prevent overflow
                indices.append(idx)
                bits_total += self._estimate_bits(idx)
        
        # Calculate compression ratio
        raw_bits = self.num_beams * 32  # float32
        compression_ratio = raw_bits / max(1, bits_total)
        
        self.total_bits_encoded += bits_total
        self.total_samples += self.num_beams
        
        return {
            "indices": indices,
            "compression_ratio": compression_ratio,
            "avg_bits": bits_total / self.num_beams if self.num_beams > 0 else 0,
        }
    
    def _dpcm_decode(self, encoded: Dict) -> List[float]:
        """Decode DPCM encoded scan."""
        indices = encoded["indices"]
        decoded = []
        
        for k, idx in enumerate(indices):
            if idx is None:
                # Dropout - use previous value or default
                decoded.append(decoded[-1] if decoded else 5.0)
            elif k == 0:
                r = idx * self.quantization_step
                decoded.append(r)
            elif k == 1:
                e_hat = idx * self.quantization_step
                r = decoded[k-1] + e_hat
                decoded.append(r)
            else:
                if self.use_linear_predictor:
                    r_hat = 2 * decoded[k-1] - decoded[k-2]
                else:
                    r_hat = decoded[k-1]
                e_hat = idx * self.quantization_step
                r = r_hat + e_hat
                decoded.append(r)
        
        return decoded
    
    def _estimate_bits(self, idx: int) -> int:
        """Estimate bits needed for index (Golomb-like coding)."""
        # Simplified: small indices need fewer bits
        abs_idx = abs(idx) + 1
        return min(16, int(math.log2(abs_idx) + 1) * 2 + 1)
    
    def get_stats(self) -> Dict:
        """Get encoding statistics."""
        avg_bps = self.total_bits_encoded / max(1, self.total_samples)
        return {
            "total_scans": self.scan_count,
            "avg_bits_per_sample": avg_bps,
            "estimated_kbps": avg_bps * self.num_beams * self.scan_rate_hz / 1000,
        }


class AdvancedIMU:
    """
    Advanced IMU model with error-state formulation.
    
    Measurement model:
    a_m = R_wb^T * (a_w - g) + b_a + n_a
    ω_m = ω_b + b_ω + n_ω
    
    Bias dynamics (random walk):
    ḃ_a = n_ba, ḃ_ω = n_bω
    """
    
    def __init__(self, rate_hz: float = 200.0):
        self.rate_hz = rate_hz
        self.dt = 1.0 / rate_hz
        
        # Noise parameters (from spec)
        self.sigma_a = 0.03  # m/s²/√Hz (accel white noise)
        self.sigma_omega = 0.003  # rad/s/√Hz (gyro white noise)
        self.sigma_ba = 1e-4  # m/s³/√Hz (accel bias random walk)
        self.sigma_bw = 1e-5  # rad/s²/√Hz (gyro bias random walk)
        
        # State: biases
        self.bias_accel = [0.0, 0.0, 0.0]  # b_a [x, y, z]
        self.bias_gyro = [0.0, 0.0, 0.0]   # b_ω [x, y, z]
        
        # Integrated state (for preintegration)
        self.delta_R = [[1,0,0], [0,1,0], [0,0,1]]  # Rotation matrix
        self.delta_v = [0.0, 0.0, 0.0]
        self.delta_p = [0.0, 0.0, 0.0]
        
        # Covariance (15x15 for full state, simplified to 3x3 for demo)
        self.P_bias = [[1e-6, 0, 0], [0, 1e-6, 0], [0, 0, 1e-6]]
        
        self.sample_count = 0
        
    def update(self, true_accel: List[float], true_omega: List[float], 
               vibration_g: float) -> Dict:
        """
        Generate IMU measurement with noise and bias.
        
        Args:
            true_accel: True acceleration [ax, ay, az] in body frame (m/s²)
            true_omega: True angular velocity [ωx, ωy, ωz] (rad/s)
            vibration_g: Vibration level (affects noise)
            
        Returns:
            Measured values with noise and bias
        """
        # Scale noise with vibration
        noise_scale = 1.0 + vibration_g * 0.5
        
        # Update biases (random walk)
        for i in range(3):
            self.bias_accel[i] += random.gauss(0, self.sigma_ba * math.sqrt(self.dt))
            self.bias_gyro[i] += random.gauss(0, self.sigma_bw * math.sqrt(self.dt))
        
        # Generate noisy measurements
        accel_measured = []
        omega_measured = []
        
        for i in range(3):
            # a_m = a_true + b_a + n_a
            n_a = random.gauss(0, self.sigma_a * noise_scale * math.sqrt(self.rate_hz))
            accel_measured.append(true_accel[i] + self.bias_accel[i] + n_a)
            
            # ω_m = ω_true + b_ω + n_ω
            n_w = random.gauss(0, self.sigma_omega * noise_scale * math.sqrt(self.rate_hz))
            omega_measured.append(true_omega[i] + self.bias_gyro[i] + n_w)
        
        # Preintegration update
        self._preintegrate(accel_measured, omega_measured)
        
        self.sample_count += 1
        
        return {
            "accel": accel_measured,
            "gyro": omega_measured,
            "bias_accel": self.bias_accel.copy(),
            "bias_gyro": self.bias_gyro.copy(),
            "delta_v": self.delta_v.copy(),
            "delta_p": self.delta_p.copy(),
        }
    
    def _preintegrate(self, accel: List[float], omega: List[float]) -> None:
        """
        Preintegration step for velocity and position.
        
        Δv_{i,k+1} = Δv_{i,k} + ΔR_{i,k} * (a_k - b_a) * Δt
        Δp_{i,k+1} = Δp_{i,k} + Δv_{i,k} * Δt + 0.5 * ΔR_{i,k} * (a_k - b_a) * Δt²
        """
        # Bias-corrected acceleration
        a_corrected = [accel[i] - self.bias_accel[i] for i in range(3)]
        
        # Simplified: assume R ≈ I for small rotations
        # In full implementation, use rotation matrix
        for i in range(3):
            # Δv update
            self.delta_v[i] += a_corrected[i] * self.dt
            
            # Δp update  
            self.delta_p[i] += self.delta_v[i] * self.dt + 0.5 * a_corrected[i] * self.dt * self.dt
    
    def reset_preintegration(self) -> None:
        """Reset preintegration state (call at keyframes)."""
        self.delta_v = [0.0, 0.0, 0.0]
        self.delta_p = [0.0, 0.0, 0.0]
        self.delta_R = [[1,0,0], [0,1,0], [0,0,1]]
    
    def get_covariance_trace(self) -> float:
        """Get trace of bias covariance for health monitoring."""
        return sum(self.P_bias[i][i] for i in range(3))


class SpecificationAnalyzer:
    """
    Mathematical analysis engine for comparing IRIS component capabilities
    against RDSO (Research Designs and Standards Organisation) specifications.
    
    Provides real-time calculations with formulas for:
    - Gauge accuracy via camera GSD
    - Rail profile accuracy via LiDAR
    - Sampling interval limits
    - IMU-based alignment precision
    - GPS localization accuracy
    """
    
    def __init__(self, camera: 'CameraSpec', lidar: 'LidarSpec', imu_rate_hz: int):
        self.camera = camera
        self.lidar = lidar
        self.imu_rate_hz = imu_rate_hz
        
    def calculate_gauge_accuracy(self, vibration_g: float = 0.0) -> Dict:
        """
        Calculate gauge measurement accuracy using camera GSD.
        
        Formula: GSD = (2 × H × tan(FOV/2)) / ImageWidth
                 Accuracy = GSD × SubPixelFactor × (1 + VibrationPenalty)
        """
        h_m = COMPONENT_SPECS["camera_mount_height_m"]
        fov_rad = math.radians(self.camera.fov_deg)
        
        # Ground Sampling Distance
        view_width_mm = 2 * h_m * math.tan(fov_rad / 2) * 1000.0
        gsd_mm_px = view_width_mm / self.camera.resolution[0]
        
        # Sub-pixel edge detection with vibration penalty
        subpixel = COMPONENT_SPECS["subpixel_accuracy_factor"]
        vibration_penalty = 1.0 + (vibration_g * 0.3)
        accuracy_mm = gsd_mm_px * subpixel * vibration_penalty
        
        # RDSO requirement
        requirement_mm = RDSO_SPECIFICATIONS["gauge_tolerance_mm"]
        meets_spec = accuracy_mm <= requirement_mm
        margin_pct = ((requirement_mm - accuracy_mm) / requirement_mm) * 100
        
        return {
            "value_mm": accuracy_mm,
            "requirement_mm": requirement_mm,
            "meets_spec": meets_spec,
            "margin_pct": margin_pct,
            "gsd_mm_px": gsd_mm_px,
            "formula": f"GSD={gsd_mm_px:.3f}mm/px × 0.2 × {vibration_penalty:.2f}",
        }
    
    def calculate_lidar_profile_accuracy(self, vibration_g: float = 0.0, points_per_profile: int = 100) -> Dict:
        """
        Calculate LiDAR rail profile accuracy.
        
        Formula: σ_effective = σ_base × (1 + α × V_g)
                 Profile_Accuracy = σ_effective / √N
        """
        sigma_base_mm = self.lidar.accuracy_mm
        alpha = COMPONENT_SPECS["lidar_vibration_coefficient"]
        
        # Vibration-affected noise
        sigma_effective = sigma_base_mm * (1.0 + alpha * vibration_g)
        
        # Averaging effect over N points
        profile_accuracy = sigma_effective / math.sqrt(max(1, points_per_profile))
        
        # RDSO requirement (wear measurement precision)
        requirement_mm = RDSO_SPECIFICATIONS["wear_measurement_mm"] * 10  # Scale for profile
        meets_spec = profile_accuracy <= requirement_mm
        
        return {
            "value_mm": profile_accuracy,
            "sigma_effective_mm": sigma_effective,
            "requirement_mm": requirement_mm,
            "meets_spec": meets_spec,
            "formula": f"σ={sigma_base_mm:.0f}×(1+{alpha}×{vibration_g:.2f})/√{points_per_profile}",
        }
    
    def calculate_sampling_interval(self, speed_mps: float) -> Dict:
        """
        Calculate achievable sampling interval at current speed.
        
        Formula: Interval = Velocity / FPS
                 Max_Speed = Required_Interval × FPS
        """
        fps = self.camera.fps
        interval_cm = (speed_mps / fps) * 100.0 if fps > 0 else 999
        
        # RDSO requirement
        requirement_cm = RDSO_SPECIFICATIONS["sampling_interval_cm"]
        meets_spec = interval_cm <= requirement_cm
        
        # Max speed for maintaining requirement
        max_speed_mps = (requirement_cm / 100.0) * fps
        max_speed_kmh = max_speed_mps * 3.6
        
        return {
            "value_cm": interval_cm,
            "requirement_cm": requirement_cm,
            "meets_spec": meets_spec,
            "max_speed_kmh": max_speed_kmh,
            "formula": f"v/{fps}fps = {interval_cm:.1f}cm",
            "limitation": f"Max {max_speed_kmh:.0f} km/h for ≤{requirement_cm}cm",
        }
    
    def calculate_alignment_accuracy(self, vibration_g: float = 0.0) -> Dict:
        """
        Calculate alignment measurement accuracy via IMU integration.
        
        Formula: Angular_Res = GyroNoise × √(Rate) × IntegrationTime
                 Displacement = Height × tan(Angular_Error)
        """
        # IMU gyro noise (simplified)
        gyro_noise_dps = 0.003 * math.degrees(1)  # rad/s to deg/s
        integration_time = COMPONENT_SPECS["imu_integration_time_s"]
        
        # Angular resolution (degrees)
        angular_res_deg = gyro_noise_dps * math.sqrt(self.imu_rate_hz) * integration_time
        angular_res_deg *= (1.0 + vibration_g * 0.5)  # Vibration penalty
        
        # Convert to displacement at mounting height
        h_m = COMPONENT_SPECS["camera_mount_height_m"]
        displacement_mm = h_m * math.tan(math.radians(angular_res_deg)) * 1000
        
        # Base mechanical accuracy
        base_accuracy_mm = 1.2
        total_accuracy_mm = base_accuracy_mm + displacement_mm
        
        # RDSO requirement
        requirement_mm = RDSO_SPECIFICATIONS["alignment_tolerance_mm"]
        meets_spec = total_accuracy_mm <= requirement_mm
        
        return {
            "value_mm": total_accuracy_mm,
            "requirement_mm": requirement_mm,
            "meets_spec": meets_spec,
            "angular_res_deg": angular_res_deg,
            "formula": f"1.2mm + H×tan({angular_res_deg:.4f}°)",
        }
    
    def calculate_crack_detection(self) -> Dict:
        """
        Calculate minimum detectable crack width.
        
        Formula: Min_Crack = GSD × DetectionFactor
        """
        h_m = COMPONENT_SPECS["camera_mount_height_m"]
        fov_rad = math.radians(self.camera.fov_deg)
        view_width_mm = 2 * h_m * math.tan(fov_rad / 2) * 1000.0
        gsd_mm_px = view_width_mm / self.camera.resolution[0]
        
        # Neural network can detect features ~2-3 pixels wide
        detection_factor = 2.5
        min_crack_mm = gsd_mm_px * detection_factor
        
        requirement_mm = RDSO_SPECIFICATIONS["crack_detection_mm"]
        meets_spec = min_crack_mm <= requirement_mm
        
        return {
            "value_mm": min_crack_mm,
            "requirement_mm": requirement_mm,
            "meets_spec": meets_spec,
            "formula": f"GSD×2.5 = {min_crack_mm:.2f}mm",
        }
    
    def get_full_analysis(self, speed_mps: float, vibration_g: float, gps_error_m: float) -> Dict:
        """Get complete specification analysis."""
        gauge = self.calculate_gauge_accuracy(vibration_g)
        profile = self.calculate_lidar_profile_accuracy(vibration_g)
        sampling = self.calculate_sampling_interval(speed_mps)
        alignment = self.calculate_alignment_accuracy(vibration_g)
        crack = self.calculate_crack_detection()
        
        # IMU rate check
        imu_meets = self.imu_rate_hz >= RDSO_SPECIFICATIONS["imu_min_rate_hz"]
        
        # GPS check
        gps_meets = gps_error_m <= RDSO_SPECIFICATIONS["gps_accuracy_m_per_km"]
        
        # Overall compliance
        all_specs = [gauge["meets_spec"], sampling["meets_spec"], 
                     alignment["meets_spec"], imu_meets, gps_meets]
        overall_compliance = sum(all_specs) / len(all_specs) * 100
        
        # Identify limitations
        limitations = []
        if not gauge["meets_spec"]:
            limitations.append(f"Gauge: {gauge['value_mm']:.2f}mm > {gauge['requirement_mm']}mm")
        if not sampling["meets_spec"]:
            limitations.append(f"Sampling: {sampling['value_cm']:.1f}cm > {sampling['requirement_cm']}cm")
        if not alignment["meets_spec"]:
            limitations.append(f"Alignment: {alignment['value_mm']:.2f}mm > {alignment['requirement_mm']}mm")
        
        # Identify strengths
        pros = []
        if gauge["meets_spec"] and gauge.get("margin_pct", 0) > 20:
            pros.append(f"Gauge ✓ {abs(gauge['margin_pct']):.0f}% margin")
        if self.imu_rate_hz > RDSO_SPECIFICATIONS["imu_min_rate_hz"] * 5:
            pros.append(f"IMU ✓ {self.imu_rate_hz}Hz (10× req)")
        if sampling.get("max_speed_kmh", 0) > 140:
            pros.append(f"Speed ✓ Up to {sampling['max_speed_kmh']:.0f} km/h")
            
        return {
            "gauge": gauge,
            "profile": profile,
            "sampling": sampling,
            "alignment": alignment,
            "crack": crack,
            "imu_rate_hz": self.imu_rate_hz,
            "imu_meets": imu_meets,
            "gps_error_m": gps_error_m,
            "gps_meets": gps_meets,
            "overall_compliance_pct": overall_compliance,
            "limitations": limitations,
            "pros": pros,
        }


class TripReportGenerator:
    """
    Advanced HTML Trip Report Generator with interactive Chart.js visualizations.
    
    Generates comprehensive trip inspection reports including:
    - Executive summary with key metrics
    - Interactive speed/acceleration charts
    - LiDAR performance trends
    - RDSO specification compliance gauges
    - Anomaly analysis with timeline and distribution
    - PDF-ready print styling
    """
    
    def __init__(self):
        self.report_version = "2.0"
    
    def _generate_chart_download_buttons(self, chart_files: list) -> str:
        """Generate HTML for chart image download buttons."""
        if not chart_files:
            return ""
        
        buttons_html = ""
        chart_labels = {
            "speed_accel": "📈 Speed Chart",
            "lidar_noise": "📡 LiDAR Chart",
            "vibration": "📳 Vibration Chart", 
            "anomaly_dist": "🔍 Anomaly Chart",
            "rdso_compliance": "🎯 RDSO Chart",
        }
        
        for chart_file in chart_files:
            # Try to match chart type from filename
            label = "📷 Chart"
            for key, val in chart_labels.items():
                if key in chart_file:
                    label = val
                    break
            buttons_html += f'<a href="{chart_file}" download style="background: #4299e1; color: white; border: none; padding: 10px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; text-decoration: none; display: flex; align-items: center; gap: 6px;">{label}</a>'
        
        return buttons_html
    
    def generate_html_report(self, trip_data: Dict, download_files: Dict = None) -> str:
        """
        Generate a complete HTML report with embedded data and Chart.js visualizations.
        
        Args:
            trip_data: Dictionary containing all trip information
            download_files: Optional dict with 'excel' and 'charts' keys for download links
            
        Returns:
            Complete HTML string ready to be saved
        """
        if download_files is None:
            download_files = {}
        # Extract data
        trip_id = trip_data.get("trip_id", "UNKNOWN")
        start_time = trip_data.get("start_time", datetime.now())
        end_time = trip_data.get("end_time", datetime.now())
        duration_s = trip_data.get("duration_s", 0)
        distance_km = trip_data.get("distance_km", 0)
        max_speed_kmh = trip_data.get("max_speed_kmh", 0)
        avg_speed_kmh = trip_data.get("avg_speed_kmh", 0)
        
        # Time series data
        time_labels = trip_data.get("time_labels", [])
        speed_data = trip_data.get("speed_data", [])
        accel_data = trip_data.get("accel_data", [])
        lidar_noise_data = trip_data.get("lidar_noise_data", [])
        compression_data = trip_data.get("compression_data", [])
        vibration_data = trip_data.get("vibration_data", [])
        
        # RDSO compliance
        rdso_compliance = trip_data.get("rdso_compliance", {})
        overall_compliance = rdso_compliance.get("overall_pct", 100)
        
        # Anomalies
        anomalies = trip_data.get("anomalies", [])
        anomaly_counts = trip_data.get("anomaly_counts", {})
        
        # Environment
        weather = trip_data.get("weather", "Clear")
        temperature = trip_data.get("temperature_c", 25)
        humidity = trip_data.get("humidity_pct", 50)
        
        # Convert data to JSON strings for JavaScript
        time_labels_json = str(time_labels).replace("'", '"')
        speed_data_json = str([round(s, 2) for s in speed_data])
        accel_data_json = str([round(a, 3) for a in accel_data])
        lidar_noise_json = str([round(n, 2) for n in lidar_noise_data])
        compression_json = str([round(c, 2) for c in compression_data])
        vibration_json = str([round(v, 3) for v in vibration_data])
        
        # Anomaly data for charts
        anomaly_types = list(anomaly_counts.keys()) if anomaly_counts else ["None"]
        anomaly_values = list(anomaly_counts.values()) if anomaly_counts else [0]
        anomaly_types_json = str(anomaly_types).replace("'", '"')
        anomaly_values_json = str(anomaly_values)
        
        # Build anomaly table rows
        anomaly_rows = ""
        for i, anomaly in enumerate(anomalies[:20]):  # Limit to 20
            severity = anomaly.get("severity", 0)
            sev_class = "critical" if severity > 0.7 else ("warning" if severity > 0.4 else "normal")
            anomaly_rows += f'''
            <tr class="{sev_class}">
                <td>{i + 1}</td>
                <td>{anomaly.get("type", "Unknown")}</td>
                <td>{anomaly.get("position_km", 0):.3f} km</td>
                <td><span class="severity-badge {sev_class}">{severity:.2f}</span></td>
                <td>{anomaly.get("detected_by", "Sensor")}</td>
                <td>{anomaly.get("time", "N/A")}</td>
            </tr>'''
        
        if not anomaly_rows:
            anomaly_rows = '<tr><td colspan="6" class="no-data">No anomalies detected during this trip</td></tr>'
        
        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>IRIS Track Inspection Report - Trip {trip_id}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-datalabels@2"></script>
    <style>
        :root {{
            --bg-primary: #0d1117;
            --bg-secondary: #161b22;
            --bg-card: #21262d;
            --accent-cyan: #00d4ff;
            --accent-green: #02ff78;
            --accent-amber: #ffb300;
            --accent-red: #ff4a4a;
            --text-primary: #e6edf3;
            --text-secondary: #8b949e;
            --border-color: #30363d;
        }}
        
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        
        body {{
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            line-height: 1.6;
            padding: 20px;
        }}
        
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        
        /* Header */
        .header {{
            background: linear-gradient(135deg, var(--bg-secondary) 0%, var(--bg-card) 100%);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        
        .header-left h1 {{
            color: var(--accent-cyan);
            font-size: 32px;
            font-weight: 700;
            margin-bottom: 8px;
        }}
        
        .header-left p {{
            color: var(--text-secondary);
            font-size: 14px;
        }}
        
        .header-right {{
            text-align: right;
        }}
        
        .trip-id {{
            font-size: 24px;
            font-weight: 600;
            color: var(--accent-green);
        }}
        
        .report-date {{
            color: var(--text-secondary);
            font-size: 14px;
        }}
        
        .pdf-btn {{
            background: var(--accent-cyan);
            color: var(--bg-primary);
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            margin-top: 12px;
            transition: all 0.3s ease;
        }}
        
        .pdf-btn:hover {{
            background: #00b8e6;
            transform: translateY(-2px);
        }}
        
        /* Stats Grid */
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        
        .stat-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 20px;
            text-align: center;
        }}
        
        .stat-card h3 {{
            color: var(--text-secondary);
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 8px;
        }}
        
        .stat-card .value {{
            font-size: 36px;
            font-weight: 700;
            color: var(--accent-cyan);
        }}
        
        .stat-card .unit {{
            font-size: 14px;
            color: var(--text-secondary);
        }}
        
        .stat-card.success .value {{ color: var(--accent-green); }}
        .stat-card.warning .value {{ color: var(--accent-amber); }}
        .stat-card.danger .value {{ color: var(--accent-red); }}
        
        /* Charts */
        .charts-grid {{
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 24px;
            margin-bottom: 24px;
        }}
        
        .chart-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 20px;
        }}
        
        .chart-card.full-width {{
            grid-column: 1 / -1;
        }}
        
        .chart-card h3 {{
            color: var(--text-primary);
            font-size: 16px;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 1px solid var(--border-color);
        }}
        
        .chart-container {{
            position: relative;
            height: 300px;
        }}
        
        /* Compliance Gauge */
        .compliance-section {{
            display: grid;
            grid-template-columns: 300px 1fr;
            gap: 24px;
            margin-bottom: 24px;
        }}
        
        .gauge-container {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 24px;
            text-align: center;
        }}
        
        .gauge-container h3 {{
            margin-bottom: 16px;
        }}
        
        .gauge-wrapper {{
            position: relative;
            width: 200px;
            height: 120px;
            margin: 0 auto;
        }}
        
        .specs-grid {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 24px;
        }}
        
        .spec-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 12px 0;
            border-bottom: 1px solid var(--border-color);
        }}
        
        .spec-row:last-child {{
            border-bottom: none;
        }}
        
        .spec-name {{
            color: var(--text-secondary);
        }}
        
        .spec-values {{
            display: flex;
            gap: 24px;
        }}
        
        .spec-values span {{
            font-weight: 500;
        }}
        
        .spec-req {{ color: var(--text-secondary); }}
        .spec-ach.pass {{ color: var(--accent-green); }}
        .spec-ach.fail {{ color: var(--accent-red); }}
        
        /* Anomaly Table */
        .anomaly-section {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
        }}
        
        .anomaly-section h3 {{
            margin-bottom: 16px;
        }}
        
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid var(--border-color);
        }}
        
        th {{
            color: var(--text-secondary);
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        
        tr.critical {{ background: rgba(255, 74, 74, 0.1); }}
        tr.warning {{ background: rgba(255, 179, 0, 0.1); }}
        
        .severity-badge {{
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
        }}
        
        .severity-badge.critical {{ background: var(--accent-red); color: white; }}
        .severity-badge.warning {{ background: var(--accent-amber); color: black; }}
        .severity-badge.normal {{ background: var(--accent-green); color: black; }}
        
        .no-data {{
            text-align: center;
            color: var(--text-secondary);
            padding: 40px !important;
        }}
        
        /* Environment Card */
        .env-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 20px;
            display: flex;
            gap: 40px;
        }}
        
        .env-item {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        
        .env-icon {{
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: var(--bg-secondary);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
        }}
        
        /* Footer */
        .footer {{
            text-align: center;
            padding: 24px;
            color: var(--text-secondary);
            font-size: 12px;
            border-top: 1px solid var(--border-color);
            margin-top: 40px;
        }}
        
        /* Print Styles */
        @media print {{
            body {{
                background: white;
                color: black;
                padding: 10px;
            }}
            
            .header, .chart-card, .stat-card, .anomaly-section, 
            .gauge-container, .specs-grid, .env-card {{
                background: white;
                border: 1px solid #ddd;
                -webkit-print-color-adjust: exact;
                print-color-adjust: exact;
            }}
            
            .pdf-btn {{ display: none; }}
            
            .charts-grid {{ grid-template-columns: 1fr; }}
            
            .chart-container {{ height: 250px; }}
            
            .stat-card .value {{ color: #333; }}
            
            h1, h3 {{ color: #333 !important; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <div class="header-left">
                <h1>🚂 IRIS Track Inspection Report</h1>
                <p>Indian Railway Intelligent Scanner - Digital Twin Analysis</p>
            </div>
            <div class="header-right">
                <div class="trip-id">Trip ID: {trip_id}</div>
                <div class="report-date">Generated: {datetime.now().strftime("%d %B %Y, %I:%M %p")}</div>
                <button class="pdf-btn" onclick="window.print()">📄 Download PDF</button>
            </div>
        </div>
        
        <!-- Download Panel -->
        <div class="download-panel" style="background: linear-gradient(135deg, #1a365d 0%, #2d3748 100%); border: 1px solid var(--border-color); border-radius: 12px; padding: 20px; margin-bottom: 24px; display: flex; gap: 16px; flex-wrap: wrap; align-items: center;">
            <span style="color: var(--text-secondary); font-weight: 600; margin-right: 10px;">📥 Download Reports:</span>
            <button class="pdf-btn" onclick="window.print()" style="background: #e53e3e; color: white; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-weight: 600; display: flex; align-items: center; gap: 8px;">
                📄 PDF Report
            </button>
            {f'<a href="{download_files.get("excel", "")}" download style="background: #38a169; color: white; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-weight: 600; text-decoration: none; display: flex; align-items: center; gap: 8px;">📊 Excel Report</a>' if download_files.get("excel") else ''}
            {self._generate_chart_download_buttons(download_files.get("charts", []))}
        </div>
        
        <!-- Stats Grid -->
        <div class="stats-grid">
            <div class="stat-card">
                <h3>Duration</h3>
                <div class="value">{int(duration_s // 60)}:{int(duration_s % 60):02d}</div>
                <div class="unit">minutes</div>
            </div>
            <div class="stat-card success">
                <h3>Distance</h3>
                <div class="value">{distance_km:.2f}</div>
                <div class="unit">kilometers</div>
            </div>
            <div class="stat-card">
                <h3>Max Speed</h3>
                <div class="value">{max_speed_kmh:.0f}</div>
                <div class="unit">km/h</div>
            </div>
            <div class="stat-card">
                <h3>Avg Speed</h3>
                <div class="value">{avg_speed_kmh:.0f}</div>
                <div class="unit">km/h</div>
            </div>
            <div class="stat-card {'success' if len(anomalies) == 0 else ('warning' if len(anomalies) < 5 else 'danger')}">
                <h3>Anomalies</h3>
                <div class="value">{len(anomalies)}</div>
                <div class="unit">detected</div>
            </div>
            <div class="stat-card {'success' if overall_compliance >= 80 else ('warning' if overall_compliance >= 60 else 'danger')}">
                <h3>RDSO Compliance</h3>
                <div class="value">{overall_compliance:.0f}%</div>
                <div class="unit">overall</div>
            </div>
        </div>
        
        <!-- Environment Conditions -->
        <div class="env-card" style="margin-bottom: 24px;">
            <div class="env-item">
                <div class="env-icon">{'🌧️' if weather == 'Rain' else '☀️'}</div>
                <div>
                    <div style="font-weight: 600;">{weather}</div>
                    <div style="color: var(--text-secondary); font-size: 12px;">Weather</div>
                </div>
            </div>
            <div class="env-item">
                <div class="env-icon">🌡️</div>
                <div>
                    <div style="font-weight: 600;">{temperature:.0f}°C</div>
                    <div style="color: var(--text-secondary); font-size: 12px;">Temperature</div>
                </div>
            </div>
            <div class="env-item">
                <div class="env-icon">💧</div>
                <div>
                    <div style="font-weight: 600;">{humidity:.0f}%</div>
                    <div style="color: var(--text-secondary); font-size: 12px;">Humidity</div>
                </div>
            </div>
            <div class="env-item">
                <div class="env-icon">📅</div>
                <div>
                    <div style="font-weight: 600;">{start_time.strftime("%d %b %Y") if isinstance(start_time, datetime) else "N/A"}</div>
                    <div style="color: var(--text-secondary); font-size: 12px;">Inspection Date</div>
                </div>
            </div>
        </div>
        
        <!-- Charts Grid -->
        <div class="charts-grid">
            <!-- Speed Profile Chart -->
            <div class="chart-card full-width">
                <h3>📈 Speed & Acceleration Profile</h3>
                <div class="chart-container">
                    <canvas id="speedChart"></canvas>
                </div>
            </div>
            
            <!-- LiDAR Performance -->
            <div class="chart-card">
                <h3>📡 LiDAR Performance</h3>
                <div class="chart-container">
                    <canvas id="lidarChart"></canvas>
                </div>
            </div>
            
            <!-- Vibration Analysis -->
            <div class="chart-card">
                <h3>📳 Vibration Analysis</h3>
                <div class="chart-container">
                    <canvas id="vibrationChart"></canvas>
                </div>
            </div>
            
            <!-- Anomaly Distribution -->
            <div class="chart-card">
                <h3>🔍 Anomaly Distribution</h3>
                <div class="chart-container">
                    <canvas id="anomalyPieChart"></canvas>
                </div>
            </div>
            
            <!-- DPCM Compression -->
            <div class="chart-card">
                <h3>📦 DPCM Compression Ratio</h3>
                <div class="chart-container">
                    <canvas id="compressionChart"></canvas>
                </div>
            </div>
        </div>
        
        <!-- RDSO Compliance Section -->
        <div class="compliance-section">
            <div class="gauge-container">
                <h3>🎯 Overall RDSO Compliance</h3>
                <div class="gauge-wrapper">
                    <canvas id="complianceGauge"></canvas>
                </div>
                <div style="font-size: 48px; font-weight: 700; color: {'#02ff78' if overall_compliance >= 80 else ('#ffb300' if overall_compliance >= 60 else '#ff4a4a')}; margin-top: 10px;">
                    {overall_compliance:.0f}%
                </div>
            </div>
            
            <div class="specs-grid">
                <h3>📋 RDSO Specification Details</h3>
                <div class="spec-row">
                    <span class="spec-name">Gauge Accuracy</span>
                    <div class="spec-values">
                        <span class="spec-req">Req: ±0.5 mm</span>
                        <span class="spec-ach {('pass' if rdso_compliance.get('gauge_meets', True) else 'fail')}">
                            Ach: ±{rdso_compliance.get('gauge_mm', 0.25):.2f} mm
                        </span>
                    </div>
                </div>
                <div class="spec-row">
                    <span class="spec-name">Alignment Accuracy</span>
                    <div class="spec-values">
                        <span class="spec-req">Req: ±2.0 mm</span>
                        <span class="spec-ach {('pass' if rdso_compliance.get('alignment_meets', True) else 'fail')}">
                            Ach: ±{rdso_compliance.get('alignment_mm', 1.5):.2f} mm
                        </span>
                    </div>
                </div>
                <div class="spec-row">
                    <span class="spec-name">Sampling Interval</span>
                    <div class="spec-values">
                        <span class="spec-req">Req: ≤25 cm</span>
                        <span class="spec-ach {('pass' if rdso_compliance.get('sampling_meets', True) else 'fail')}">
                            Ach: {rdso_compliance.get('sampling_cm', 10):.1f} cm
                        </span>
                    </div>
                </div>
                <div class="spec-row">
                    <span class="spec-name">IMU Rate</span>
                    <div class="spec-values">
                        <span class="spec-req">Req: ≥100 Hz</span>
                        <span class="spec-ach pass">Ach: 1000 Hz</span>
                    </div>
                </div>
                <div class="spec-row">
                    <span class="spec-name">GPS Accuracy</span>
                    <div class="spec-values">
                        <span class="spec-req">Req: ±1.0 m</span>
                        <span class="spec-ach {('pass' if rdso_compliance.get('gps_meets', True) else 'fail')}">
                            Ach: ±{rdso_compliance.get('gps_m', 0.5):.2f} m
                        </span>
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Anomaly Table -->
        <div class="anomaly-section">
            <h3>⚠️ Detected Anomalies ({len(anomalies)})</h3>
            <table>
                <thead>
                    <tr>
                        <th>#</th>
                        <th>Type</th>
                        <th>Position</th>
                        <th>Severity</th>
                        <th>Detected By</th>
                        <th>Time</th>
                    </tr>
                </thead>
                <tbody>
                    {anomaly_rows}
                </tbody>
            </table>
        </div>
        
        <!-- Footer -->
        <div class="footer">
            <p>Generated by IRIS Digital Twin v{self.report_version} | Indian Railway Intelligent Scanner</p>
            <p>This report is for inspection and maintenance planning purposes only.</p>
        </div>
    </div>
    
    <script>
        // Chart.js Configuration
        Chart.defaults.color = '#8b949e';
        Chart.defaults.borderColor = '#30363d';
        
        // Speed & Acceleration Chart
        new Chart(document.getElementById('speedChart'), {{
            type: 'line',
            data: {{
                labels: {time_labels_json},
                datasets: [{{
                    label: 'Speed (km/h)',
                    data: {speed_data_json},
                    borderColor: '#00d4ff',
                    backgroundColor: 'rgba(0, 212, 255, 0.1)',
                    fill: true,
                    tension: 0.4,
                    yAxisID: 'y'
                }}, {{
                    label: 'Acceleration (m/s²)',
                    data: {accel_data_json},
                    borderColor: '#02ff78',
                    backgroundColor: 'rgba(2, 255, 120, 0.1)',
                    fill: false,
                    tension: 0.4,
                    yAxisID: 'y1'
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                interaction: {{ mode: 'index', intersect: false }},
                scales: {{
                    y: {{ 
                        type: 'linear', 
                        position: 'left',
                        title: {{ display: true, text: 'Speed (km/h)' }}
                    }},
                    y1: {{ 
                        type: 'linear', 
                        position: 'right',
                        title: {{ display: true, text: 'Accel (m/s²)' }},
                        grid: {{ drawOnChartArea: false }}
                    }}
                }}
            }}
        }});
        
        // LiDAR Performance Chart
        new Chart(document.getElementById('lidarChart'), {{
            type: 'line',
            data: {{
                labels: {time_labels_json},
                datasets: [{{
                    label: 'Noise σ (mm)',
                    data: {lidar_noise_json},
                    borderColor: '#ffa94d',
                    backgroundColor: 'rgba(255, 169, 77, 0.2)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{ title: {{ display: true, text: 'Noise (mm)' }} }}
                }}
            }}
        }});
        
        // Vibration Chart
        new Chart(document.getElementById('vibrationChart'), {{
            type: 'line',
            data: {{
                labels: {time_labels_json},
                datasets: [{{
                    label: 'Vibration (g)',
                    data: {vibration_json},
                    borderColor: '#ff6b6b',
                    backgroundColor: 'rgba(255, 107, 107, 0.2)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{ title: {{ display: true, text: 'Vibration (g)' }} }}
                }}
            }}
        }});
        
        // Anomaly Pie Chart
        new Chart(document.getElementById('anomalyPieChart'), {{
            type: 'doughnut',
            data: {{
                labels: {anomaly_types_json},
                datasets: [{{
                    data: {anomaly_values_json},
                    backgroundColor: ['#ff6b6b', '#ffa94d', '#ffd43b', '#69db7c', '#4dabf7', '#cc5de8'],
                    borderWidth: 0
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{ position: 'right' }}
                }}
            }}
        }});
        
        // Compression Ratio Chart
        new Chart(document.getElementById('compressionChart'), {{
            type: 'line',
            data: {{
                labels: {time_labels_json},
                datasets: [{{
                    label: 'Compression Ratio',
                    data: {compression_json},
                    borderColor: '#4dabf7',
                    backgroundColor: 'rgba(77, 171, 247, 0.2)',
                    fill: true,
                    tension: 0.4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{ 
                        title: {{ display: true, text: 'Compression Ratio' }},
                        min: 0
                    }}
                }}
            }}
        }});
        
        // Compliance Gauge
        new Chart(document.getElementById('complianceGauge'), {{
            type: 'doughnut',
            data: {{
                datasets: [{{
                    data: [{overall_compliance}, {100 - overall_compliance}],
                    backgroundColor: [
                        {overall_compliance} >= 80 ? '#02ff78' : ({overall_compliance} >= 60 ? '#ffb300' : '#ff4a4a'),
                        '#21262d'
                    ],
                    borderWidth: 0,
                    circumference: 180,
                    rotation: 270
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                cutout: '75%',
                plugins: {{
                    legend: {{ display: false }},
                    tooltip: {{ enabled: false }}
                }}
            }}
        }});
    </script>
</body>
</html>'''
        
        return html
    
    def save_report(self, trip_data: Dict, filename: str = None, download_files: Dict = None) -> str:
        """Generate and save the HTML report to a file."""
        if filename is None:
            trip_id = trip_data.get("trip_id", "unknown")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"iris_trip_report_{trip_id}_{timestamp}.html"
        
        html_content = self.generate_html_report(trip_data, download_files)
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        return filename
    
    def save_excel_report(self, trip_data: Dict, filename: str = None) -> str:
        """Generate and save an Excel report with trip data and charts."""
        if not EXCEL_AVAILABLE:
            logger.warning("openpyxl not installed. Excel export skipped.")
            return None
        
        if filename is None:
            trip_id = trip_data.get("trip_id", "unknown")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"iris_trip_report_{trip_id}_{timestamp}.xlsx"
        
        wb = Workbook()
        
        # ========== SUMMARY SHEET ==========
        ws_summary = wb.active
        ws_summary.title = "Trip Summary"
        
        # Styling
        header_fill = PatternFill(start_color="0D1117", end_color="0D1117", fill_type="solid")
        header_font = Font(color="00D4FF", bold=True, size=12)
        value_font = Font(color="FFFFFF", size=11)
        
        # Title
        ws_summary.merge_cells('A1:D1')
        ws_summary['A1'] = "IRIS Track Inspection Report"
        ws_summary['A1'].font = Font(color="00D4FF", bold=True, size=16)
        
        # Summary data
        summary_data = [
            ("Trip ID", trip_data.get("trip_id", "N/A")),
            ("Date", trip_data.get("start_time", datetime.now()).strftime("%d %B %Y")),
            ("Duration", f"{int(trip_data.get('duration_s', 0) // 60)}:{int(trip_data.get('duration_s', 0) % 60):02d}"),
            ("Distance (km)", f"{trip_data.get('distance_km', 0):.2f}"),
            ("Max Speed (km/h)", f"{trip_data.get('max_speed_kmh', 0):.0f}"),
            ("Avg Speed (km/h)", f"{trip_data.get('avg_speed_kmh', 0):.0f}"),
            ("Anomalies Detected", len(trip_data.get("anomalies", []))),
            ("RDSO Compliance %", f"{trip_data.get('rdso_compliance', {}).get('overall_pct', 100):.0f}%"),
            ("Weather", trip_data.get("weather", "Clear")),
            ("Temperature (°C)", trip_data.get("temperature_c", 25)),
            ("Humidity (%)", trip_data.get("humidity_pct", 50)),
        ]
        
        for i, (label, value) in enumerate(summary_data, start=3):
            ws_summary[f'A{i}'] = label
            ws_summary[f'B{i}'] = value
            ws_summary[f'A{i}'].font = Font(bold=True)
        
        # ========== TIME SERIES SHEET ==========
        ws_data = wb.create_sheet("Time Series Data")
        headers = ["Time", "Speed (km/h)", "Acceleration (m/s²)", "LiDAR Noise (mm)", "Compression Ratio", "Vibration (g)"]
        for col, header in enumerate(headers, start=1):
            cell = ws_data.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
        
        time_labels = trip_data.get("time_labels", [])
        speed_data = trip_data.get("speed_data", [])
        accel_data = trip_data.get("accel_data", [])
        lidar_noise = trip_data.get("lidar_noise_data", [])
        compression = trip_data.get("compression_data", [])
        vibration = trip_data.get("vibration_data", [])
        
        for i in range(len(time_labels)):
            ws_data.cell(row=i+2, column=1, value=time_labels[i] if i < len(time_labels) else "")
            ws_data.cell(row=i+2, column=2, value=speed_data[i] if i < len(speed_data) else 0)
            ws_data.cell(row=i+2, column=3, value=accel_data[i] if i < len(accel_data) else 0)
            ws_data.cell(row=i+2, column=4, value=lidar_noise[i] if i < len(lidar_noise) else 0)
            ws_data.cell(row=i+2, column=5, value=compression[i] if i < len(compression) else 0)
            ws_data.cell(row=i+2, column=6, value=vibration[i] if i < len(vibration) else 0)
        
        # ========== RDSO COMPLIANCE SHEET ==========
        ws_rdso = wb.create_sheet("RDSO Compliance")
        rdso = trip_data.get("rdso_compliance", {})
        rdso_data = [
            ("Specification", "Required", "Achieved", "Status"),
            ("Gauge Accuracy (mm)", "±0.5", f"±{rdso.get('gauge_mm', 0.25):.2f}", "PASS" if rdso.get('gauge_meets', True) else "FAIL"),
            ("Alignment Accuracy (mm)", "±2.0", f"±{rdso.get('alignment_mm', 1.5):.2f}", "PASS" if rdso.get('alignment_meets', True) else "FAIL"),
            ("Sampling Interval (cm)", "≤25", f"{rdso.get('sampling_cm', 10):.1f}", "PASS" if rdso.get('sampling_meets', True) else "FAIL"),
            ("IMU Rate (Hz)", "≥100", "1000", "PASS"),
            ("GPS Accuracy (m)", "±1.0", f"±{rdso.get('gps_m', 0.5):.2f}", "PASS" if rdso.get('gps_meets', True) else "FAIL"),
        ]
        
        for row_idx, row_data in enumerate(rdso_data, start=1):
            for col_idx, value in enumerate(row_data, start=1):
                cell = ws_rdso.cell(row=row_idx, column=col_idx, value=value)
                if row_idx == 1:
                    cell.font = Font(bold=True)
                if col_idx == 4 and row_idx > 1:
                    cell.font = Font(color="00FF00" if value == "PASS" else "FF0000", bold=True)
        
        # ========== ANOMALIES SHEET ==========
        ws_anomalies = wb.create_sheet("Anomalies")
        anom_headers = ["#", "Type", "Position (km)", "Severity", "Detected By", "Time"]
        for col, header in enumerate(anom_headers, start=1):
            ws_anomalies.cell(row=1, column=col, value=header).font = Font(bold=True)
        
        for i, anom in enumerate(trip_data.get("anomalies", []), start=2):
            ws_anomalies.cell(row=i, column=1, value=i-1)
            ws_anomalies.cell(row=i, column=2, value=anom.get("type", ""))
            ws_anomalies.cell(row=i, column=3, value=f"{anom.get('position_km', 0):.3f}")
            ws_anomalies.cell(row=i, column=4, value=f"{anom.get('severity', 0):.2f}")
            ws_anomalies.cell(row=i, column=5, value=anom.get("detected_by", ""))
            ws_anomalies.cell(row=i, column=6, value=anom.get("time", ""))
        
        # Adjust column widths
        for ws in [ws_summary, ws_data, ws_rdso, ws_anomalies]:
            for column in ws.columns:
                max_length = max(len(str(cell.value or "")) for cell in column)
                ws.column_dimensions[column[0].column_letter].width = min(50, max_length + 2)
        
        wb.save(filename)
        return filename
    
    def save_chart_images(self, trip_data: Dict, prefix: str = None) -> list:
        """Generate and save JPG chart images for the trip data."""
        if not MATPLOTLIB_AVAILABLE:
            logger.warning("matplotlib not installed. Chart image export skipped.")
            return []
        
        if prefix is None:
            trip_id = trip_data.get("trip_id", "unknown")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            prefix = f"iris_chart_{trip_id}_{timestamp}"
        
        saved_files = []
        
        # Dark theme styling
        plt.style.use('dark_background')
        colors = {
            'speed': '#00D4FF',
            'accel': '#02FF78',
            'lidar': '#FFA94D',
            'vibration': '#FF6B6B',
            'compression': '#4DABF7',
        }
        
        time_labels = trip_data.get("time_labels", [])
        x_indices = list(range(len(time_labels)))
        
        # 1. Speed & Acceleration Chart
        fig, ax1 = plt.subplots(figsize=(12, 6))
        fig.patch.set_facecolor('#0D1117')
        ax1.set_facecolor('#0D1117')
        
        speed_data = trip_data.get("speed_data", [])
        accel_data = trip_data.get("accel_data", [])
        
        if speed_data:
            ax1.plot(x_indices, speed_data, color=colors['speed'], linewidth=2, label='Speed (km/h)')
            ax1.set_xlabel('Time', color='#8B949E')
            ax1.set_ylabel('Speed (km/h)', color=colors['speed'])
            ax1.tick_params(axis='y', labelcolor=colors['speed'])
            ax1.tick_params(axis='x', labelcolor='#8B949E')
            
            ax2 = ax1.twinx()
            if accel_data:
                ax2.plot(x_indices, accel_data, color=colors['accel'], linewidth=2, label='Accel (m/s²)')
                ax2.set_ylabel('Acceleration (m/s²)', color=colors['accel'])
                ax2.tick_params(axis='y', labelcolor=colors['accel'])
            
            ax1.set_title('Speed & Acceleration Profile', color='#E6EDF3', fontsize=14, fontweight='bold')
            fig.tight_layout()
            fname = f"{prefix}_speed_accel.jpg"
            plt.savefig(fname, dpi=150, facecolor='#0D1117', edgecolor='none', bbox_inches='tight')
            saved_files.append(fname)
            plt.close()
        
        # 2. LiDAR Noise Chart
        lidar_data = trip_data.get("lidar_noise_data", [])
        if lidar_data:
            fig, ax = plt.subplots(figsize=(10, 5))
            fig.patch.set_facecolor('#0D1117')
            ax.set_facecolor('#0D1117')
            ax.fill_between(x_indices, lidar_data, alpha=0.3, color=colors['lidar'])
            ax.plot(x_indices, lidar_data, color=colors['lidar'], linewidth=2)
            ax.set_title('LiDAR Noise σ (mm)', color='#E6EDF3', fontsize=14, fontweight='bold')
            ax.set_xlabel('Time', color='#8B949E')
            ax.set_ylabel('Noise (mm)', color=colors['lidar'])
            ax.tick_params(colors='#8B949E')
            fig.tight_layout()
            fname = f"{prefix}_lidar_noise.jpg"
            plt.savefig(fname, dpi=150, facecolor='#0D1117', bbox_inches='tight')
            saved_files.append(fname)
            plt.close()
        
        # 3. Vibration Chart
        vib_data = trip_data.get("vibration_data", [])
        if vib_data:
            fig, ax = plt.subplots(figsize=(10, 5))
            fig.patch.set_facecolor('#0D1117')
            ax.set_facecolor('#0D1117')
            ax.fill_between(x_indices, vib_data, alpha=0.3, color=colors['vibration'])
            ax.plot(x_indices, vib_data, color=colors['vibration'], linewidth=2)
            ax.set_title('Vibration Analysis (g)', color='#E6EDF3', fontsize=14, fontweight='bold')
            ax.set_xlabel('Time', color='#8B949E')
            ax.set_ylabel('Vibration (g)', color=colors['vibration'])
            ax.tick_params(colors='#8B949E')
            fig.tight_layout()
            fname = f"{prefix}_vibration.jpg"
            plt.savefig(fname, dpi=150, facecolor='#0D1117', bbox_inches='tight')
            saved_files.append(fname)
            plt.close()
        
        # 4. Anomaly Distribution Pie Chart
        anomaly_counts = trip_data.get("anomaly_counts", {})
        if anomaly_counts:
            fig, ax = plt.subplots(figsize=(8, 8))
            fig.patch.set_facecolor('#0D1117')
            ax.set_facecolor('#0D1117')
            pie_colors = ['#FF6B6B', '#FFA94D', '#FFD43B', '#69DB7C', '#4DABF7', '#CC5DE8']
            wedges, texts, autotexts = ax.pie(
                anomaly_counts.values(),
                labels=anomaly_counts.keys(),
                colors=pie_colors[:len(anomaly_counts)],
                autopct='%1.0f%%',
                pctdistance=0.75,
                textprops={'color': '#E6EDF3', 'fontsize': 10}
            )
            for autotext in autotexts:
                autotext.set_color('#0D1117')
                autotext.set_fontweight('bold')
            ax.set_title('Anomaly Distribution', color='#E6EDF3', fontsize=14, fontweight='bold')
            fig.tight_layout()
            fname = f"{prefix}_anomaly_dist.jpg"
            plt.savefig(fname, dpi=150, facecolor='#0D1117', bbox_inches='tight')
            saved_files.append(fname)
            plt.close()
        
        # 5. RDSO Compliance Gauge (using bar chart)
        rdso = trip_data.get("rdso_compliance", {})
        if rdso:
            fig, ax = plt.subplots(figsize=(10, 6))
            fig.patch.set_facecolor('#0D1117')
            ax.set_facecolor('#0D1117')
            
            specs = ['Gauge\n(mm)', 'Alignment\n(mm)', 'Sampling\n(cm)', 'IMU\n(Hz)', 'GPS\n(m)']
            achieved = [
                rdso.get('gauge_mm', 0.25),
                rdso.get('alignment_mm', 1.5),
                rdso.get('sampling_cm', 10),
                1000,
                rdso.get('gps_m', 0.5)
            ]
            required = [0.5, 2.0, 25, 100, 1.0]
            
            x = range(len(specs))
            width = 0.35
            
            bars1 = ax.bar([i - width/2 for i in x], required, width, label='Required', color='#30363D', edgecolor='#8B949E')
            bars2 = ax.bar([i + width/2 for i in x], achieved, width, label='Achieved', color='#02FF78', edgecolor='#8B949E')
            
            ax.set_ylabel('Value', color='#8B949E')
            ax.set_title('RDSO Specification Compliance', color='#E6EDF3', fontsize=14, fontweight='bold')
            ax.set_xticks(x)
            ax.set_xticklabels(specs, color='#8B949E')
            ax.tick_params(colors='#8B949E')
            ax.legend(facecolor='#21262D', edgecolor='#30363D', labelcolor='#E6EDF3')
            ax.set_ylim(0, max(max(required), max(achieved)) * 1.2)
            
            fig.tight_layout()
            fname = f"{prefix}_rdso_compliance.jpg"
            plt.savefig(fname, dpi=150, facecolor='#0D1117', bbox_inches='tight')
            saved_files.append(fname)
            plt.close()
        
        return saved_files


@dataclass
class TrackSegment:
    length_m: float
    grade_pct: float
    curvature_1pm: float
    speed_limit_mps: float
    description: str


class TrackSystem:
    def __init__(self):
        self.segments: List[TrackSegment] = [
            TrackSegment(500, 0.0, 0.0, 55.56, "Station Departure"),      # 200 km/h
            TrackSegment(1000, 1.5, 0.0, 55.56, "Uphill Climb"),          # 200 km/h
            TrackSegment(800, 0.0, 0.002, 45.0, "Curved Section"),        # 162 km/h (curves)
            TrackSegment(1200, -1.0, 0.0, 55.56, "Downhill Straight"),    # 200 km/h
            TrackSegment(2000, 0.0, 0.0, 55.56, "High Speed Section"),    # 200 km/h
        ]
        self.total_length = sum(s.length_m for s in self.segments)

    def get_data(self, position_m: float) -> Tuple[float, float, float, str]:
        # Wrap position for infinite loop
        pos = position_m % self.total_length
        current_dist = 0.0
        for seg in self.segments:
            if current_dist + seg.length_m > pos:
                return (
                    seg.grade_pct / 100.0,
                    seg.curvature_1pm,
                    seg.speed_limit_mps,
                    seg.description,
                )
            current_dist += seg.length_m
        return 0.0, 0.0, 30.0, "Unknown"

    def get_next_limit(self, position_m: float) -> Tuple[float, float]:
        # Returns distance to next change and the new limit
        pos = position_m % self.total_length
        current_dist = 0.0
        for i, seg in enumerate(self.segments):
            if current_dist + seg.length_m > pos:
                remaining = (current_dist + seg.length_m) - pos
                next_seg = self.segments[(i + 1) % len(self.segments)]
                return remaining, next_seg.speed_limit_mps
            current_dist += seg.length_m
        return 0.0, 0.0


class PhysicsModel:
    """Advanced train physics with Davis equation, adhesion, and brake lag."""

    def __init__(self) -> None:
        self.mass_kg = 45000.0  # 45t loaded
        self.frontal_area_m2 = 10.5
        self.drag_coeff = 0.35
        self.air_density = 1.225

        # Davis Equation Coefficients (A + Bv + Cv^2)
        # A: Bearing friction + Rolling resistance
        self.davis_a = 1000.0  # Newtons (Base resistance)
        # B: Flange friction / oscillation (proportional to v)
        self.davis_b = 50.0  # N / (m/s)
        # C: Aerodynamic drag (proportional to v^2) - calculated from drag_coeff
        self.davis_c = 0.5 * self.air_density * self.drag_coeff * self.frontal_area_m2

        self.max_tractive_force = 120000.0  # Starting tractive effort (N)
        self.max_power_watts = MAX_POWER_WATTS
        self.max_brake_force = 150000.0

        self.velocity_mps = 0.0
        self.accel_mps2 = 0.0
        self.jerk_mps3 = 0.0
        self.position_m = 0.0

        self.brake_cylinder_pressure = 0.0  # 0.0 to 1.0
        self.wheel_slip = False
        self.energy_kwh = 0.0

        self.track = TrackSystem()
        self.grade = 0.0
        self.curvature_1pm = 0.0
        self.speed_limit = 0.0
        self.segment_desc = ""

    def update(
        self, dt: float, throttle: float, brake_cmd: float
    ) -> Dict[str, float]:
        # 1. Get Track Data
        (
            self.grade,
            self.curvature_1pm,
            self.speed_limit,
            self.segment_desc,
        ) = self.track.get_data(self.position_m)

        # 2. Brake System Dynamics (Lag)
        # Simple first-order lag to simulate air brake propagation/filling
        if dt > 0:
            rate = 1.0 / BRAKE_LAG_TC
            self.brake_cylinder_pressure += (
                brake_cmd - self.brake_cylinder_pressure
            ) * rate * dt

        v = max(0.0, self.velocity_mps)

        # 3. Resistances (Davis Equation + Grade + Curve)
        # R_total = A + Bv + Cv^2 + Grade + Curve
        f_resist_roll = self.davis_a + self.davis_b * v
        f_resist_aero = self.davis_c * v * v
        f_grade = (
            self.mass_kg * GRAVITY * self.grade
        )  # Positive grade = uphill = resistance

        # Curve resistance approx: 0.0004 * curvature_deg * mass * g (simplified)
        # Using 500/R (meters) rule of thumb for N/tonne?
        # Let's use: F_curve = Mass * g * (6.3 / R_meters) (approx for standard gauge)
        # R = 1/curvature
        f_curve = 0.0
        if abs(self.curvature_1pm) > 1e-5:
            radius = 1.0 / abs(self.curvature_1pm)
            f_curve = self.mass_kg * GRAVITY * (6.3 / radius) * 0.001  # Very rough approx

        # 4. Tractive Effort (Propulsion)
        # Force limited by Power: F = P / v
        f_tractive_target = throttle * self.max_tractive_force
        if v > 1.0:
            power_limit_force = self.max_power_watts / v
            f_tractive_target = min(f_tractive_target, power_limit_force)

        # 5. Adhesion Limit (Wheel Slip)
        normal_force = self.mass_kg * GRAVITY * math.cos(math.atan(self.grade))
        max_adhesion_force = normal_force * ADHESION_DRY

        self.wheel_slip = False
        if f_tractive_target > max_adhesion_force:
            f_tractive_target = (
                max_adhesion_force * 0.6
            )  # Drop significantly when slipping
            self.wheel_slip = True

        # 6. Braking Force
        # Also limited by adhesion, but usually ABS/WSP handles it. We'll just apply it.
        f_brake = self.brake_cylinder_pressure * self.max_brake_force

        # 7. Net Force and Integration
        net_force = (
            f_tractive_target
            - f_resist_roll
            - f_resist_aero
            - f_grade
            - f_curve
            - f_brake
        )

        new_accel = net_force / self.mass_kg

        if dt > 0:
            self.jerk_mps3 = (new_accel - self.accel_mps2) / dt
            
            # Energy Calculation
            # Power = Force * Velocity
            # Propulsion Power
            power_inst = f_tractive_target * v
            
            # Regen (simplified: 50% efficiency if braking and moving)
            # Assuming electric brake blends with air brake
            if f_brake > 0 and v > 1.0:
                 # Limit regen to max motor power
                 regen_force = min(f_brake, self.max_tractive_force) 
                 power_inst -= regen_force * v * 0.5
            
            self.energy_kwh += (power_inst * dt) / (3600.0 * 1000.0)

        self.accel_mps2 = new_accel
        self.velocity_mps = max(0.0, self.velocity_mps + self.accel_mps2 * dt)
        self.position_m += self.velocity_mps * dt

        lateral_accel = v * v * self.curvature_1pm

        return {
            "velocity_mps": self.velocity_mps,
            "accel_mps2": self.accel_mps2,
            "jerk_mps3": self.jerk_mps3,
            "drag_force": f_resist_aero,
            "rolling_force": f_resist_roll,
            "grade_force": f_grade,
            "curve_force": f_curve,
            "drive_force": f_tractive_target,
            "brake_force": f_brake,
            "lateral_accel": lateral_accel,
            "position_m": self.position_m,
            "grade_pct": self.grade * 100,
            "curvature": self.curvature_1pm,
            "speed_limit": self.speed_limit,
            "segment_desc": self.segment_desc,
            "wheel_slip": 1.0 if self.wheel_slip else 0.0,
            "brake_pressure": self.brake_cylinder_pressure,
            "energy_kwh": self.energy_kwh,
        }


class DigitalTwinUI:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("ITMS COCKPIT - Indian Railway Intelligent Scanner (IRIS)")
        info = pygame.display.Info()
        global WIDTH, HEIGHT, RAIL_Y
        WIDTH, HEIGHT = info.current_w, info.current_h
        RAIL_Y = int(HEIGHT * 0.68)
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN)
        self.clock = pygame.time.Clock()

        # Fonts for ITMS Cockpit UI
        self.font_small = pygame.font.SysFont("segoeui", 14)
        self.font_body = pygame.font.SysFont("segoeui", 16)
        self.font_title = pygame.font.SysFont("segoeui", 18, bold=True)
        self.font_header = pygame.font.SysFont("segoeui", 22, bold=True)
        self.font_speed = pygame.font.SysFont("consolas", 72, bold=True)
        self.font_speed_unit = pygame.font.SysFont("segoeui", 24)

        self.track_offset = 0.0
        self.scan_phase = 0.0
        self.speed = 18.0  # m/s simulated (driven by physics)
        self.last_anomaly = 0.0
        self.anomalies: List[ScanAnomaly] = []
        self.telemetry = TelemetrySimulator()
        self.telemetry_state: Dict[str, float] = {}
        self.physics = PhysicsModel()
        self.physics_state: Dict[str, float] = {}
        self.throttle = 0.85  # High initial throttle for faster movement
        self.brake = 0.0
        self.fixed_dt = FIXED_DT
        self.accumulator = 0.0
        self.sim_time = 0.0
        self.last_log_time = time.time()
        
        # Control flags
        self.scanning_enabled = True  # S key to toggle
        self.recording_enabled = False  # R key to toggle
        self.simulation_paused = False  # P key to toggle
        
        # Advanced sensor models
        self.lidar_dpcm = LidarDPCM(num_beams=360, scan_rate_hz=12.0)
        self.advanced_imu = AdvancedIMU(rate_hz=200.0)
        self.last_lidar_scan: Dict = {}
        self.last_imu_reading: Dict = {}
        self.dpcm_history: List[float] = []  # Store recent compression ratios
        self.lidar_waveform: List[float] = []  # Store recent ranges for plotting
        
        # Data recording buffers for charts
        self.recorded_data: Dict[str, List] = {
            "time": [],
            "speed": [],
            "accel": [],
            "lidar_sigma": [],
            "compression_ratio": [],
            "dropout_rate": [],
            "imu_bias_x": [],
            "imu_bias_y": [],
        }
        self.max_recorded_points = 600  # 1 minute at 10Hz

        # ========== TRIP MANAGEMENT ==========
        self.trip_active = False
        self.trip_id: Optional[str] = None
        self.trip_start_time: Optional[float] = None
        self.trip_start_position: float = 0.0
        self.trip_data: List[Dict] = []
        self.trip_anomalies: List[ScanAnomaly] = []
        self.trip_max_speed: float = 0.0
        self.trip_total_distance: float = 0.0
        
        # ========== ENVIRONMENTAL CONDITIONS ==========
        self.temperature_c: float = 25.0  # Celsius (user adjustable)
        self.humidity_pct: float = 50.0   # Percent (user adjustable)
        self.is_raining: bool = False     # Toggle with W key
        self.env_noise_multiplier: float = 1.0  # Affects sensor noise
        
        # ========== SENSOR HEALTH TRACKING ==========
        self.sensor_health = {
            "lidar": {"status": "OK", "avg_noise": 0.0, "samples": []},
            "camera": {"status": "OK", "avg_blur": 0.0, "samples": []},
            "imu": {"status": "OK", "avg_drift": 0.0, "samples": []},
            "gps": {"status": "OK", "avg_error": 0.0, "samples": []},
        }
    
        # ========== ADVANCED PHYSICS MODEL ==========
        self.advanced_physics = AdvancedPhysicsModel()
        self.advanced_physics.ambient_temp_c = self.temperature_c

        # ========== SPECIFICATION ANALYZER (RDSO Comparison) ==========
        self.spec_analyzer = SpecificationAnalyzer(
            camera=self.telemetry.camera,
            lidar=self.telemetry.lidar,
            imu_rate_hz=self.telemetry.imu_rate_hz
        )
        
        # ========== TRIP REPORT GENERATOR ==========
        self.trip_report_generator = TripReportGenerator()
        
        # ========== TRIP TIME-SERIES DATA BUFFERS ==========
        self.trip_timeseries = {
            "time_labels": [],
            "speed_data": [],
            "accel_data": [],
            "lidar_noise_data": [],
            "compression_data": [],
            "vibration_data": [],
            # RDSO Compliance Data
            "vertical_accel_data": [],
            "lateral_accel_data": [],
            # GPS Log with timestamps
            "gps_log": [],
        }
        self.trip_last_sample_time = 0.0

        # CSV Logging Setup
        self.csv_file = open('simulation_log.csv', 'w', newline='')
        self.csv_writer = csv.writer(self.csv_file)
        self.csv_writer.writerow([
            "time_s", "speed_mps", "accel_mps2", "throttle", "brake", 
            "grade_pct", "curvature", "vibration_g", "lidar_noise_mm", 
            "gps_error_m", "anomalies_count", "energy_kwh"
        ])
        self.start_time = time.time()
        self.last_csv_time = 0.0

    # -------- drawing helpers --------
    def draw_grid(self) -> None:
        """Draw a professional responsive grid with spacing based on screen size."""
        # Calculate optimal grid spacing based on screen dimensions
        base_spacing = min(WIDTH, HEIGHT) // 40  # Responsive spacing
        spacing = max(24, min(48, base_spacing))  # Clamp between 24-48px
        
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        
        # Main grid lines (subtle)
        grid_color = (*PALETTE["grid"], 40)
        for x in range(0, WIDTH, spacing):
            pygame.draw.line(surf, grid_color, (x, 0), (x, HEIGHT), 1)
        for y in range(0, HEIGHT, spacing):
            pygame.draw.line(surf, grid_color, (0, y), (WIDTH, y), 1)
        
        # Major grid lines every 4th line (slightly brighter)
        major_color = (*PALETTE["grid"], 70)
        major_spacing = spacing * 4
        for x in range(0, WIDTH, major_spacing):
            pygame.draw.line(surf, major_color, (x, 0), (x, HEIGHT), 1)
        for y in range(0, HEIGHT, major_spacing):
            pygame.draw.line(surf, major_color, (0, y), (WIDTH, y), 1)
        
        self.screen.blit(surf, (0, 0))

    def draw_glass_panel(self, rect: pygame.Rect, title: str = None, accent_color=None) -> None:
        """Draw a glassmorphism panel with frosted glass effect."""
        if accent_color is None:
            accent_color = PALETTE["accent"]
        
        # Create transparent surface
        surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        
        # Glass background with gradient
        for i in range(rect.height):
            alpha = max(8, 20 - int(i * 0.05))
            pygame.draw.line(surf, (255, 255, 255, alpha), (0, i), (rect.width, i), 1)
        
        # Subtle border glow
        pygame.draw.rect(surf, (255, 255, 255, 25), surf.get_rect(), 1, border_radius=8)
        
        # Top accent line
        pygame.draw.line(surf, (*accent_color[:3], 180), (2, 0), (rect.width - 2, 0), 2)
        
        self.screen.blit(surf, rect.topleft)
        
        # Title if provided
        if title:
            title_surf = self.font_small.render(title, True, accent_color)
            self.screen.blit(title_surf, (rect.x + 10, rect.y + 6))

    def draw_status_indicator(self, x: int, y: int, status: str, size: int = 8) -> None:
        """Draw a colored status indicator dot."""
        colors = {
            "good": PALETTE["good"],
            "warn": PALETTE["warn"],
            "bad": PALETTE["bad"],
            "sync": PALETTE["accent"],
        }
        color = colors.get(status, PALETTE["muted"])
        
        # Glow effect
        glow_surf = pygame.Surface((size * 4, size * 4), pygame.SRCALPHA)
        pygame.draw.circle(glow_surf, (*color, 40), (size * 2, size * 2), size * 2)
        pygame.draw.circle(glow_surf, (*color, 80), (size * 2, size * 2), size + 2)
        self.screen.blit(glow_surf, (x - size * 2, y - size * 2))
        
        # Core dot
        pygame.draw.circle(self.screen, color, (x, y), size)
        pygame.draw.circle(self.screen, (255, 255, 255), (x - 2, y - 2), size // 3)

    def draw_track(self, dt: float) -> None:
        """Draw realistic railway track with ballast, sleepers, and rail profile."""
        self.track_offset += self.speed * dt * 3.5
        
        # Track configuration
        track_gauge = 50  # Visual track gauge (pixels between rails)
        rail_y_center = RAIL_Y
        
        # ========== GROUND/EMBANKMENT ==========
        # Ground gradient from darker to lighter
        ground_top = rail_y_center + 35
        pygame.draw.rect(self.screen, (35, 40, 48), 
                        pygame.Rect(0, ground_top, WIDTH, HEIGHT - ground_top))
        # Ballast shoulder gradient
        for i in range(15):
            alpha_color = (45 + i * 2, 50 + i * 2, 58 + i)
            pygame.draw.line(self.screen, alpha_color, 
                           (0, ground_top + i * 2), (WIDTH, ground_top + i * 2), 2)
        
        # ========== BALLAST BED ==========
        ballast_height = 25
        ballast_top = rail_y_center - 5
        ballast_rect = pygame.Rect(0, ballast_top, WIDTH, ballast_height + 30)
        
        # Ballast base color
        pygame.draw.rect(self.screen, (85, 80, 75), ballast_rect)
        
        # Ballast gravel texture (scattered stones)
        for i in range(200):
            bx = (i * 17 + int(self.track_offset * 0.3)) % WIDTH
            by = ballast_top + 8 + (i * 7) % (ballast_height + 15)
            stone_size = 2 + (i % 3)
            stone_color = (70 + (i % 25), 65 + (i % 20), 60 + (i % 15))
            pygame.draw.circle(self.screen, stone_color, (bx, by), stone_size)
        
        # ========== CONCRETE SLEEPERS (PSC type) ==========
        sleeper_count = 50
        sleeper_spacing = WIDTH / sleeper_count
        sleeper_width = 12
        sleeper_length = 75  # Total length across both rails
        
        for i in range(sleeper_count + 2):
            x = (i * sleeper_spacing - self.track_offset) % (WIDTH + sleeper_spacing) - sleeper_spacing
            
            # Sleeper body - concrete gray with slight variation
            sleeper_color = (140 + (i % 10), 138 + (i % 8), 135 + (i % 6))
            sleeper_rect = pygame.Rect(
                int(x - sleeper_width // 2), 
                rail_y_center - sleeper_length // 2,
                sleeper_width,
                sleeper_length
            )
            pygame.draw.rect(self.screen, sleeper_color, sleeper_rect, border_radius=2)
            
            # Sleeper shadow (3D effect)
            pygame.draw.line(self.screen, (100, 98, 95),
                           (sleeper_rect.right, sleeper_rect.top + 2),
                           (sleeper_rect.right, sleeper_rect.bottom - 2), 2)
            
            # Rail fastening plates (at rail positions)
            for rail_offset in [-track_gauge//2, track_gauge//2]:
                plate_y = rail_y_center + rail_offset
                pygame.draw.rect(self.screen, (60, 58, 55),
                               pygame.Rect(int(x - 6), plate_y - 5, 12, 10), border_radius=1)
        
        # ========== RAILS (60kg/m profile) ==========
        rail_head_height = 4
        rail_web_height = 6
        rail_foot_height = 3
        
        for rail_offset in [-track_gauge//2, track_gauge//2]:
            rail_y = rail_y_center + rail_offset
            
            # Rail foot (bottom, wider)
            pygame.draw.rect(self.screen, (55, 52, 48),
                           pygame.Rect(0, rail_y + rail_head_height + rail_web_height, 
                                      WIDTH, rail_foot_height))
            
            # Rail web (middle, narrow)
            pygame.draw.rect(self.screen, (70, 68, 65),
                           pygame.Rect(0, rail_y + rail_head_height, WIDTH, rail_web_height))
            
            # Rail head (top, shiny from wheel contact)
            pygame.draw.rect(self.screen, (130, 135, 140),
                           pygame.Rect(0, rail_y, WIDTH, rail_head_height))
            
            # Rail head shine highlight
            pygame.draw.line(self.screen, (160, 165, 170),
                           (0, rail_y + 1), (WIDTH, rail_y + 1), 1)
        
        # ========== RAIL JOINTS (fish plates) ==========
        joint_spacing = 200  # Every 200 pixels
        for i in range(int(WIDTH / joint_spacing) + 2):
            joint_x = (i * joint_spacing - self.track_offset * 1.5) % (WIDTH + joint_spacing) - joint_spacing
            for rail_offset in [-track_gauge//2, track_gauge//2]:
                rail_y = rail_y_center + rail_offset
                # Fish plate
                pygame.draw.rect(self.screen, (90, 85, 80),
                               pygame.Rect(int(joint_x - 10), rail_y + 2, 20, 8), border_radius=1)
                # Bolts
                for bolt in [-6, 6]:
                    pygame.draw.circle(self.screen, (50, 48, 45), 
                                      (int(joint_x + bolt), rail_y + 6), 2)

    def draw_coach(self, dt: float) -> None:
        """Draw realistic LHB-style Indian Railways coach (SVG vector style)."""
        # ========== COACH DIMENSIONS (matching reference proportions) ==========
        coach_width = int(WIDTH * 0.70)  # Long coach
        coach_height = 110
        coach_x = int(WIDTH * 0.12)
        coach_y = RAIL_Y - coach_height - 28
        
        body_rect = pygame.Rect(coach_x, coach_y, coach_width, coach_height)
        
        # ========== MAIN BODY - Silver/Gray with gradient ==========
        body_surf = pygame.Surface((coach_width, coach_height), pygame.SRCALPHA)
        
        # Gradient from top (lighter) to bottom (darker) - subtle
        for i in range(coach_height):
            # Silver-gray base with slight variation
            base = 190 - int(i * 0.3)  # 190 at top, ~157 at bottom
            color = (base, base + 3, base + 8)  # Slight blue tint
            pygame.draw.line(body_surf, color, (0, i), (coach_width, i), 1)
        
        self.screen.blit(body_surf, body_rect.topleft)
        
        # ========== ROOF SECTION ==========
        roof_height = 8
        roof_color = (170, 175, 180)
        pygame.draw.rect(self.screen, roof_color,
                        pygame.Rect(body_rect.x + 2, body_rect.y - roof_height, 
                                   body_rect.width - 4, roof_height + 2),
                        border_radius=4)
        
        # Roof edge highlight
        pygame.draw.line(self.screen, (195, 200, 205),
                        (body_rect.x + 5, body_rect.y - roof_height + 1),
                        (body_rect.right - 5, body_rect.y - roof_height + 1), 1)
        
        # AC units on roof (3 units)
        ac_width = int(coach_width * 0.14)
        ac_height = 10
        ac_spacing = int(coach_width * 0.28)
        for i in range(3):
            ac_x = body_rect.x + int(coach_width * 0.18) + i * ac_spacing
            pygame.draw.rect(self.screen, (145, 150, 155),
                           pygame.Rect(ac_x, body_rect.y - roof_height - 6, ac_width, ac_height),
                           border_radius=2)
            # AC grilles
            for g in range(5):
                gx = ac_x + 6 + g * int(ac_width * 0.18)
                pygame.draw.line(self.screen, (120, 125, 130),
                               (gx, body_rect.y - roof_height - 4),
                               (gx, body_rect.y - roof_height + 2), 1)
        
        # ========== BLUE STRIPE BAND (prominent) ==========
        stripe_y = body_rect.y + int(coach_height * 0.45)
        stripe_height = int(coach_height * 0.22)
        blue_color = (30, 110, 180)  # Indian Railways blue
        pygame.draw.rect(self.screen, blue_color,
                        pygame.Rect(body_rect.x, stripe_y, body_rect.width, stripe_height))
        
        # White accent line above blue stripe
        pygame.draw.line(self.screen, (220, 225, 230),
                        (body_rect.x, stripe_y - 1), (body_rect.right, stripe_y - 1), 2)
        
        # ========== WINDOW BAND (tinted glass with frames) ==========
        window_band_y = body_rect.y + int(coach_height * 0.14)
        window_height = int(coach_height * 0.28)
        window_width = int(coach_width * 0.042)
        window_spacing = int(coach_width * 0.052)
        window_start_x = body_rect.x + int(coach_width * 0.08)
        num_windows = 14
        
        for i in range(num_windows):
            wx = window_start_x + i * window_spacing
            
            # Skip positions for doors (positions 2-3 and 11-12)
            if i in [2, 3, 11, 12]:
                continue
            
            # Window outer frame (dark gray)
            pygame.draw.rect(self.screen, (50, 55, 65),
                           pygame.Rect(wx - 2, window_band_y - 2, window_width + 4, window_height + 4),
                           border_radius=2)
            
            # Window glass (tinted blue-gray)
            glass_color = (120, 160, 200)
            pygame.draw.rect(self.screen, glass_color,
                           pygame.Rect(wx, window_band_y, window_width, window_height),
                           border_radius=1)
            
            # Window reflection (top highlight)
            pygame.draw.line(self.screen, (180, 200, 220),
                           (wx + 2, window_band_y + 2), (wx + window_width - 4, window_band_y + 2), 1)
            
            # Subtle vertical divider
            mid_x = wx + window_width // 2
            pygame.draw.line(self.screen, (100, 130, 160),
                           (mid_x, window_band_y + 3), (mid_x, window_band_y + window_height - 3), 1)
        
        # ========== DOORS (2 passenger doors) ==========
        door_positions = [
            (body_rect.x + int(coach_width * 0.14), "left"),
            (body_rect.x + int(coach_width * 0.58), "right")
        ]
        door_width = int(coach_width * 0.055)
        door_height = int(coach_height * 0.55)
        
        for door_x, side in door_positions:
            door_y = body_rect.y + int(coach_height * 0.14)
            
            # Door frame
            pygame.draw.rect(self.screen, (60, 65, 75),
                           pygame.Rect(door_x - 3, door_y - 3, door_width + 6, door_height + 6),
                           border_radius=3)
            
            # Door body (slightly lighter than coach)
            pygame.draw.rect(self.screen, (180, 185, 190),
                           pygame.Rect(door_x, door_y, door_width, door_height),
                           border_radius=2)
            
            # Door window (upper 60%)
            dw_height = int(door_height * 0.55)
            pygame.draw.rect(self.screen, (110, 150, 190),
                           pygame.Rect(door_x + 4, door_y + 4, door_width - 8, dw_height),
                           border_radius=2)
            
            # Door window reflection
            pygame.draw.line(self.screen, (160, 190, 220),
                           (door_x + 5, door_y + 5), (door_x + door_width - 8, door_y + 5), 1)
            
            # Door handle
            handle_y = door_y + int(door_height * 0.7)
            pygame.draw.rect(self.screen, (90, 95, 100),
                           pygame.Rect(door_x + door_width - 10, handle_y, 6, 12),
                           border_radius=2)
        
        # ========== UNDERFRAME (equipment area) ==========
        uf_y = body_rect.y + int(coach_height * 0.78)
        uf_height = coach_height - int(coach_height * 0.78)
        pygame.draw.rect(self.screen, (70, 75, 85),
                        pygame.Rect(body_rect.x, uf_y, body_rect.width, uf_height),
                        border_radius=2)
        
        # Equipment boxes
        equip_positions = [0.1, 0.25, 0.4, 0.55, 0.7, 0.85]
        for pos in equip_positions:
            ex = body_rect.x + int(coach_width * pos)
            pygame.draw.rect(self.screen, (50, 55, 65),
                           pygame.Rect(ex, uf_y + 3, 30, uf_height - 6),
                           border_radius=2)
        
        # ========== END VESTIBULES ==========
        vestibule_width = int(coach_width * 0.04)
        
        # Left vestibule
        pygame.draw.rect(self.screen, (175, 180, 185),
                        pygame.Rect(body_rect.x - 2, body_rect.y + 5, vestibule_width, coach_height - 28),
                        border_radius=3)
        pygame.draw.rect(self.screen, (100, 140, 180),
                        pygame.Rect(body_rect.x + 4, body_rect.y + 12, 18, int(coach_height * 0.45)),
                        border_radius=2)
        
        # Right vestibule
        pygame.draw.rect(self.screen, (175, 180, 185),
                        pygame.Rect(body_rect.right - vestibule_width + 2, body_rect.y + 5, vestibule_width, coach_height - 28),
                        border_radius=3)
        pygame.draw.rect(self.screen, (100, 140, 180),
                        pygame.Rect(body_rect.right - 24, body_rect.y + 12, 18, int(coach_height * 0.45)),
                        border_radius=2)
        
        # ========== COACH OUTLINE (thin stroke) ==========
        pygame.draw.rect(self.screen, (45, 50, 60), body_rect, 1, border_radius=2)
        
        # ========== COACH DESIGNATION ==========
        label_text = "IRIS AC 3T"
        label = self.font_small.render(label_text, True, (255, 255, 255))
        self.screen.blit(label, (body_rect.x + int(coach_width * 0.75), stripe_y + 5))
        
        # ========== BOGIES WITH ANIMATED WHEELS ==========
        wheel_rotation = (self.physics.position_m / 0.46) * (180 / math.pi)  # 0.46m wheel radius
        self._draw_detailed_bogie(body_rect.x + int(coach_width * 0.13), RAIL_Y - 2, wheel_rotation)
        self._draw_detailed_bogie(body_rect.x + int(coach_width * 0.87), RAIL_Y - 2, wheel_rotation)
        
        # ========== LIDAR BEAMS (scanning effect) ==========
        self._draw_lidar_beams_detailed(body_rect)
        
        # ========== SENSOR ARRAY ==========
        self.draw_sensor_array(body_rect)

    def _draw_bogie(self, center_x: int, wheel_y: int) -> None:
        """Draw a detailed bogie/wheel assembly."""
        # Bogie frame
        bogie_width = 80
        bogie_height = 20
        pygame.draw.rect(self.screen, (40, 45, 55), 
                        pygame.Rect(center_x - bogie_width//2, wheel_y - 35, bogie_width, bogie_height),
                        border_radius=4)
        
        # Wheels (2 per bogie)
        wheel_radius = 22
        wheel_spacing = 40
        for offset in [-wheel_spacing//2, wheel_spacing//2]:
            wx = center_x + offset
            # Wheel rim
            pygame.draw.circle(self.screen, (25, 28, 35), (wx, wheel_y), wheel_radius)
            pygame.draw.circle(self.screen, (60, 65, 75), (wx, wheel_y), wheel_radius - 4)
            pygame.draw.circle(self.screen, (35, 40, 50), (wx, wheel_y), wheel_radius - 8)
            
            # Wheel spokes (animated)
            spoke_angle = self.track_offset * 0.1
            for s in range(6):
                ang = spoke_angle + s * math.pi / 3
                sx = wx + math.cos(ang) * (wheel_radius - 10)
                sy = wheel_y + math.sin(ang) * (wheel_radius - 10)
                pygame.draw.line(self.screen, (80, 85, 95), (wx, wheel_y), (int(sx), int(sy)), 2)
            
            # Wheel center hub
            pygame.draw.circle(self.screen, (50, 55, 65), (wx, wheel_y), 6)

    def _draw_detailed_bogie(self, center_x: int, wheel_y: int, rotation_deg: float) -> None:
        """Draw detailed bogie with animated wheels matching reference image."""
        # Primary suspension springs
        spring_y = wheel_y - 50
        for offset in [-30, 30]:
            sx = center_x + offset
            pygame.draw.rect(self.screen, (80, 85, 95),
                           pygame.Rect(sx - 4, spring_y, 8, 15), border_radius=2)
        
        # Bogie frame (H-frame style)
        bogie_width = 100
        bogie_height = 14
        frame_y = wheel_y - 42
        pygame.draw.rect(self.screen, (55, 60, 70),
                        pygame.Rect(center_x - bogie_width//2, frame_y, bogie_width, bogie_height),
                        border_radius=3)
        
        # Side frames
        for offset in [-bogie_width//2 + 5, bogie_width//2 - 12]:
            pygame.draw.rect(self.screen, (45, 50, 60),
                           pygame.Rect(center_x + offset, frame_y + bogie_height - 2, 8, 20),
                           border_radius=2)
        
        # Wheel axle housing
        pygame.draw.rect(self.screen, (40, 45, 55),
                        pygame.Rect(center_x - 45, wheel_y - 6, 90, 12),
                        border_radius=4)
        
        # Detailed wheels (2 per bogie)
        wheel_radius = 24
        wheel_spacing = 55
        
        for offset in [-wheel_spacing//2, wheel_spacing//2]:
            wx = center_x + offset
            
            # Wheel tyre (outer ring - contact surface)
            pygame.draw.circle(self.screen, (30, 32, 38), (wx, wheel_y), wheel_radius)
            
            # Wheel flange
            pygame.draw.circle(self.screen, (45, 48, 55), (wx, wheel_y), wheel_radius - 3)
            
            # Wheel disc (inner)
            pygame.draw.circle(self.screen, (65, 70, 80), (wx, wheel_y), wheel_radius - 8)
            
            # Animated spokes based on actual wheel rotation
            num_spokes = 8
            for s in range(num_spokes):
                ang = math.radians(rotation_deg + s * (360 / num_spokes))
                inner_r = 4
                outer_r = wheel_radius - 10
                sx1 = wx + math.cos(ang) * inner_r
                sy1 = wheel_y + math.sin(ang) * inner_r
                sx2 = wx + math.cos(ang) * outer_r
                sy2 = wheel_y + math.sin(ang) * outer_r
                pygame.draw.line(self.screen, (85, 90, 100), (int(sx1), int(sy1)), (int(sx2), int(sy2)), 2)
            
            # Center hub
            pygame.draw.circle(self.screen, (50, 55, 65), (wx, wheel_y), 8)
            pygame.draw.circle(self.screen, (70, 75, 85), (wx, wheel_y), 4)
            
            # Wheel highlight (top)
            pygame.draw.arc(self.screen, (90, 95, 105), 
                          pygame.Rect(wx - wheel_radius + 2, wheel_y - wheel_radius + 2, 
                                     (wheel_radius - 2) * 2, (wheel_radius - 2) * 2),
                          math.pi * 0.8, math.pi * 1.2, 2)
        
        # Brake blocks
        for offset in [-wheel_spacing//2 + wheel_radius + 2, wheel_spacing//2 + wheel_radius + 2]:
            bx = center_x + offset
            pygame.draw.rect(self.screen, (100, 70, 50),
                           pygame.Rect(bx, wheel_y - 5, 6, 10), border_radius=1)

    def _draw_lidar_beams_detailed(self, body_rect: pygame.Rect) -> None:
        """Draw detailed LiDAR scanning beams with glow effect."""
        beam_origin_y = body_rect.bottom + 8
        beam_origin_x = body_rect.centerx
        
        # Create glow surface
        glow_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        
        # Multiple scanning beams
        num_beams = 7
        beam_spread = 60  # degrees total spread
        
        for i in range(num_beams):
            angle = -beam_spread/2 + i * (beam_spread / (num_beams - 1))
            
            # Beam endpoint
            beam_length = 45
            end_x = beam_origin_x + int(math.tan(math.radians(angle)) * beam_length)
            
            # Vary horizontal position
            start_x = beam_origin_x + (i - num_beams//2) * 25
            end_y = RAIL_Y - 5
            
            # Outer glow (wide, faint)
            pygame.draw.line(glow_surf, (0, 209, 255, 15), (start_x, beam_origin_y), (end_x, end_y), 8)
            # Middle glow
            pygame.draw.line(glow_surf, (0, 209, 255, 40), (start_x, beam_origin_y), (end_x, end_y), 4)
            # Core beam (bright, thin)
            pygame.draw.line(glow_surf, (0, 240, 255, 120), (start_x, beam_origin_y), (end_x, end_y), 2)
            
            # Scan point (where beam hits track)
            pygame.draw.circle(glow_surf, (0, 255, 200, 80), (end_x, end_y), 4)
        
        self.screen.blit(glow_surf, (0, 0))
        
        # Sensor housing indicator
        pygame.draw.rect(self.screen, PALETTE["accent"],
                        pygame.Rect(beam_origin_x - 15, beam_origin_y - 5, 30, 6),
                        border_radius=2)

    def draw_sensor_array(self, body_rect: pygame.Rect) -> None:
        """Draw sensor indicators (GPS/GSM on roof only to avoid overlap)."""
        coach_width = body_rect.width
        coach_x = body_rect.x
        
        # ========== GPS & GSM ANTENNAS ON ROOF ==========
        roof_y = body_rect.y - 12
        
        # GPS antenna (left side)
        gps_x = coach_x + int(coach_width * 0.25)
        pygame.draw.rect(self.screen, (200, 50, 50), pygame.Rect(gps_x - 2, roof_y, 4, 6))
        pygame.draw.polygon(self.screen, (200, 50, 50), [
            (gps_x - 5, roof_y), (gps_x, roof_y - 7), (gps_x + 5, roof_y)
        ])
        lbl = self.font_small.render("GPS", True, (200, 50, 50))
        self.screen.blit(lbl, (gps_x - lbl.get_width()//2, roof_y - 20))
        
        # GSM antenna (right side)
        gsm_x = coach_x + int(coach_width * 0.75)
        pygame.draw.rect(self.screen, (200, 50, 50), pygame.Rect(gsm_x - 2, roof_y, 4, 6))
        pygame.draw.polygon(self.screen, (200, 50, 50), [
            (gsm_x - 5, roof_y), (gsm_x, roof_y - 7), (gsm_x + 5, roof_y)
        ])
        lbl = self.font_small.render("GSM", True, (200, 50, 50))
        self.screen.blit(lbl, (gsm_x - lbl.get_width()//2, roof_y - 20))
        
        # ========== SENSOR STATUS TEXT (on coach body, not overlapping) ==========
        # Show sensor status as text inside the coach blue stripe area
        sensor_y = body_rect.y + int(body_rect.height * 0.35)
        sensor_text = self.font_small.render("IRIS SENSORS ACTIVE", True, (255, 255, 255))
        text_x = body_rect.centerx - sensor_text.get_width() // 2
        self.screen.blit(sensor_text, (text_x, sensor_y))

    def draw_line_alpha(self, start: Tuple[float, float], end: Tuple[float, float], color, width: int) -> None:
        surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.line(surface, color, start, end, width)
        self.screen.blit(surface, (0, 0))

    # -------- UI panels --------
    def draw_header(self) -> None:
        """Draw industrial-style header with glassmorphism and system status."""
        margin = int(WIDTH * 0.015)
        header_width = int(WIDTH * 0.55)
        header_height = 60
        
        header_rect = pygame.Rect(margin, margin, header_width, header_height)
        
        # Draw glass panel
        self.draw_glass_panel(header_rect, accent_color=PALETTE["accent"])
        
        # IRIS Logo/Title
        title = "IRIS"
        title_surf = self.font_header.render(title, True, PALETTE["accent"])
        self.screen.blit(title_surf, (header_rect.x + 12, header_rect.y + 8))
        
        # Full title
        full_title = "Digital Twin | Track Geometry & Defect Monitoring"
        title2 = self.font_body.render(full_title, True, PALETTE["text"])
        self.screen.blit(title2, (header_rect.x + 70, header_rect.y + 12))
        
        # Subtitle
        subtitle = "LiDAR + dual 120fps cameras | Real-time AI classification"
        subtext = self.font_small.render(subtitle, True, PALETTE["muted"])
        self.screen.blit(subtext, (header_rect.x + 70, header_rect.y + 35))
        
        # System Status indicator on the right
        status_x = header_rect.right - 100
        status_y = header_rect.centery
        
        # Determine system status
        anomaly_count = len(self.anomalies)
        if anomaly_count == 0:
            status = "good"
            status_text = "NOMINAL"
        elif anomaly_count < 3:
            status = "warn"
            status_text = "WARNING"
        else:
            status = "bad"
            status_text = "ALERT"
        
        self.draw_status_indicator(status_x, status_y, status, size=6)
        status_label = self.font_small.render(status_text, True, PALETTE[status])
        self.screen.blit(status_label, (status_x + 12, status_y - 7))

    def draw_speed_banner(self) -> None:
        """Draw industrial speed display with glassmorphism and neon gauge."""
        margin = int(WIDTH * 0.015)
        banner_width = 300
        banner_height = 110
        banner_x = WIDTH - banner_width - margin
        
        banner_rect = pygame.Rect(banner_x, margin, banner_width, banner_height)
        
        # Draw glass panel
        self.draw_glass_panel(banner_rect, title="SYSTEM HEALTH", accent_color=PALETTE["accent"])
        
        # Speed and limit values
        speed = self.speed
        limit = self.physics_state.get("speed_limit", 55.56)
        speed_kmh = speed * 3.6
        limit_kmh = limit * 3.6
        
        # Speed color based on limit proximity
        speed_color = PALETTE["accent"]
        if speed > limit:
            speed_color = PALETTE["bad"]
        elif speed > limit * 0.85:
            speed_color = PALETTE["warn"]
        
        # Large speed display with glow
        speed_text = self.font_speed.render(f"{speed_kmh:0.1f}", True, speed_color)
        unit_text = self.font_small.render("km/h", True, PALETTE["muted"])
        
        speed_x = banner_rect.x + 15
        speed_y = banner_rect.y + 25
        
        # Glow effect for speed
        glow_surf = pygame.Surface((speed_text.get_width() + 20, speed_text.get_height() + 10), pygame.SRCALPHA)
        pygame.draw.rect(glow_surf, (*speed_color, 20), glow_surf.get_rect(), border_radius=5)
        self.screen.blit(glow_surf, (speed_x - 10, speed_y - 5))
        
        self.screen.blit(speed_text, (speed_x, speed_y))
        self.screen.blit(unit_text, (speed_x + speed_text.get_width() + 5, speed_y + 30))
        
        # Speed limit indicator
        limit_label = self.font_small.render(f"Limit: {limit_kmh:0.0f}", True, PALETTE["muted"])
        self.screen.blit(limit_label, (speed_x, banner_rect.bottom - 22))
        
        # System status on right side
        status_x = banner_rect.right - 80
        status_y = banner_rect.y + 28
        
        # Status indicator
        degraded = len(self.anomalies) > 2
        status = "bad" if degraded else "good"
        status_text = "DEGRADED" if degraded else "NOMINAL"
        
        self.draw_status_indicator(status_x, status_y + 10, status, size=5)
        status_label = self.font_small.render(status_text, True, PALETTE[status])
        self.screen.blit(status_label, (status_x + 10, status_y + 3))
        
        # Vibration indicator
        vibration = self.telemetry_state.get("vibration_g", 0.0)
        vib_color = PALETTE["good"] if vibration < 0.3 else (PALETTE["warn"] if vibration < 0.5 else PALETTE["bad"])
        vib_text = self.font_small.render(f"Vib: {vibration:0.2f}g", True, vib_color)
        self.screen.blit(vib_text, (status_x - 10, banner_rect.bottom - 22))

    def draw_telemetry_card(self) -> None:
        """Draw telemetry panel with responsive layout and organized sections."""
        # Fixed layout to prevent overlap
        margin = 20
        header_offset = 100  # Below header area
        panel_width = int(WIDTH * 0.42)
        panel_height = 160
        
        panel = pygame.Rect(margin, header_offset, panel_width, panel_height)
        
        # Draw panel background with gradient
        panel_surf = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        for i in range(panel_height):
            alpha = 240 - int(i * 0.15)
            pygame.draw.line(panel_surf, (20, 24, 32, alpha), (0, i), (panel_width, i), 1)
        self.screen.blit(panel_surf, (panel.x, panel.y))
        pygame.draw.rect(self.screen, PALETTE["accent"], panel, 2, border_radius=12)
        
        # Section header
        header_rect = pygame.Rect(panel.x, panel.y, panel_width, 32)
        pygame.draw.rect(self.screen, (28, 32, 42), header_rect, border_radius=12)
        pygame.draw.rect(self.screen, (28, 32, 42), 
                        pygame.Rect(panel.x, panel.y + 16, panel_width, 16))
        
        title = self.font_title.render("SENSOR TELEMETRY", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 16, panel.y + 8))
        
        # Status indicator
        status_color = PALETTE["good"]
        pygame.draw.circle(self.screen, status_color, 
                          (panel.right - 24, panel.y + 16), 6)
        
        lidar = self.telemetry.lidar
        cam = self.telemetry.camera
        t = self.telemetry_state
        
        # Calculate responsive line height
        content_height = panel_height - 45
        line_height = max(18, min(24, content_height // 8))
        
        # LiDAR Section
        y = panel.y + 42
        section_label = self.font_small.render("LiDAR", True, PALETTE["accent"])
        self.screen.blit(section_label, (panel.x + 16, y))
        
        y += line_height
        lidar_info = f"{lidar.model} | {lidar.scan_rate_hz:.0f}Hz | ±{lidar.accuracy_mm:.0f}mm"
        text = self.font_small.render(lidar_info, True, PALETTE["text"])
        self.screen.blit(text, (panel.x + 100, y - line_height))
        
        noise_val = t.get('lidar_noise_mm', 0)
        noise_color = PALETTE["good"] if noise_val < 30 else PALETTE["warn"]
        noise_text = self.font_small.render(f"Noise: {noise_val:.1f}mm", True, noise_color)
        self.screen.blit(noise_text, (panel.x + 16, y))
        
        dropout_val = t.get('lidar_dropout', 0)
        dropout_text = self.font_small.render(f"Dropout: {dropout_val:.2%}", True, PALETTE["muted"])
        self.screen.blit(dropout_text, (panel.x + 160, y))
        
        pts_text = self.font_small.render(f"Pts/scan: {t.get('lidar_points_per_scan', 0)}", True, PALETTE["muted"])
        self.screen.blit(pts_text, (panel.x + 320, y))
        
        # Camera Section
        y += line_height + 8
        section_label = self.font_small.render("Camera", True, PALETTE["accent"])
        self.screen.blit(section_label, (panel.x + 16, y))
        
        cam_info = f"{cam.model} | {cam.resolution[0]}x{cam.resolution[1]} @ {cam.fps}fps"
        text = self.font_small.render(cam_info, True, PALETTE["text"])
        self.screen.blit(text, (panel.x + 100, y))
        
        y += line_height
        exp_text = self.font_small.render(f"Exp: {t.get('exposure_ms', cam.exposure_ms):.2f}ms", True, PALETTE["muted"])
        self.screen.blit(exp_text, (panel.x + 16, y))
        
        blur_val = t.get('motion_blur_index', 0)
        blur_color = PALETTE["good"] if blur_val < 0.3 else (PALETTE["warn"] if blur_val < 0.6 else PALETTE["bad"])
        blur_text = self.font_small.render(f"Blur: {blur_val:.2f}", True, blur_color)
        self.screen.blit(blur_text, (panel.x + 160, y))
        
        light_text = self.font_small.render(f"Light: {t.get('light_level_lux', 0):.0f} lux", True, PALETTE["muted"])
        self.screen.blit(light_text, (panel.x + 280, y))
        
        # IMU/GPS Section
        y += line_height + 8
        section_label = self.font_small.render("IMU/GPS", True, PALETTE["accent"])
        self.screen.blit(section_label, (panel.x + 16, y))
        
        imu_text = self.font_small.render(f"{self.telemetry.imu_rate_hz}Hz | Drift: {t.get('gyro_drift_dps', 0):.3f}°/s", 
                                         True, PALETTE["text"])
        self.screen.blit(imu_text, (panel.x + 100, y))
        
        gps_err = t.get('gps_error_m', 0)
        gps_color = PALETTE["good"] if gps_err < 0.5 else PALETTE["warn"]
        gps_text = self.font_small.render(f"GPS: ±{gps_err:.2f}m", True, gps_color)
        self.screen.blit(gps_text, (panel.x + 350, y))
        
        # Frame counter
        frame_text = self.font_small.render(f"Frame: {t.get('frame_id', 0)}", True, PALETTE["muted"])
        self.screen.blit(frame_text, (panel.right - 100, panel.bottom - 20))

    def draw_physics_card(self) -> None:
        """Draw physics panel with responsive layout and organized data display."""
        # Fixed layout to prevent overlap
        margin = 20
        telemetry_bottom = 100 + 160  # header_offset + telemetry_height
        gap = 10
        panel_y = telemetry_bottom + gap
        
        panel_width = int(WIDTH * 0.42)
        panel_height = 140
        
        panel = pygame.Rect(margin, panel_y, panel_width, panel_height)
        
        # Draw panel background with gradient
        panel_surf = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        for i in range(panel_height):
            alpha = 235 - int(i * 0.15)
            pygame.draw.line(panel_surf, (18, 22, 30, alpha), (0, i), (panel_width, i), 1)
        self.screen.blit(panel_surf, (panel.x, panel.y))
        pygame.draw.rect(self.screen, PALETTE["rail"], panel, 2, border_radius=12)
        
        # Section header
        header_rect = pygame.Rect(panel.x, panel.y, panel_width, 32)
        pygame.draw.rect(self.screen, (28, 32, 42), header_rect, border_radius=12)
        pygame.draw.rect(self.screen, (28, 32, 42), 
                        pygame.Rect(panel.x, panel.y + 16, panel_width, 16))
        
        title = self.font_title.render("VEHICLE DYNAMICS", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 16, panel.y + 8))
        
        p = self.physics_state
        speed = p.get("velocity_mps", 0.0)
        accel = p.get("accel_mps2", 0.0)
        jerk = p.get("jerk_mps3", 0.0)
        grade = p.get("grade_pct", 0.0)
        curvature = p.get("curvature", 0.0)
        radius_m = (1.0 / curvature) if abs(curvature) > 1e-5 else float('inf')
        lat_accel = p.get("lateral_accel", 0.0)
        pos_km = p.get("position_m", 0.0) / 1000.0
        desc = p.get("segment_desc", "")
        slip = p.get("wheel_slip", 0.0) > 0.5
        brake_p = p.get("brake_pressure", 0.0)
        energy = p.get("energy_kwh", 0.0)
        
        # Wheel slip warning
        if slip:
            slip_surf = pygame.Surface((100, 24), pygame.SRCALPHA)
            slip_surf.fill((*PALETTE["bad"], 180))
            self.screen.blit(slip_surf, (panel.right - 115, panel.y + 4))
            slip_text = self.font_small.render("WHEEL SLIP", True, PALETTE["text"])
            self.screen.blit(slip_text, (panel.right - 110, panel.y + 8))
        
        # Data grid - 2 columns
        col1_x = panel.x + 16
        col2_x = panel.x + int(panel_width * 0.5)
        y = panel.y + 42
        line_height = max(18, min(22, (panel_height - 80) // 4))
        
        # Column 1: Motion data
        speed_color = PALETTE["good"] if speed <= p.get("speed_limit", 30) else PALETTE["bad"]
        self.screen.blit(self.font_small.render(f"Speed: {speed:.2f} m/s ({speed*3.6:.1f} km/h)", True, speed_color), (col1_x, y))
        
        y += line_height
        accel_color = PALETTE["good"] if abs(accel) < 1.5 else (PALETTE["warn"] if abs(accel) < 2.5 else PALETTE["bad"])
        self.screen.blit(self.font_small.render(f"Accel: {accel:+.2f} m/s² | Jerk: {jerk:+.2f} m/s³", True, accel_color), (col1_x, y))
        
        y += line_height
        self.screen.blit(self.font_small.render(f"Position: {pos_km:.3f} km | {desc}", True, PALETTE["muted"]), (col1_x, y))
        
        # Column 2: Track data
        y = panel.y + 42
        grade_color = PALETTE["warn"] if abs(grade) > 1.0 else PALETTE["text"]
        self.screen.blit(self.font_small.render(f"Grade: {grade:+.2f}%", True, grade_color), (col2_x, y))
        
        y += line_height
        radius_str = f"{radius_m:.0f}m" if radius_m < 10000 else "∞"
        self.screen.blit(self.font_small.render(f"Curve: {curvature:.5f}/m (R={radius_str})", True, PALETTE["text"]), (col2_x, y))
        
        y += line_height
        lat_color = PALETTE["good"] if abs(lat_accel) < 0.5 else (PALETTE["warn"] if abs(lat_accel) < 1.0 else PALETTE["bad"])
        self.screen.blit(self.font_small.render(f"Lat Accel: {lat_accel:.2f} m/s² | E: {energy:.2f} kWh", True, lat_color), (col2_x, y))
        
        # Throttle/Brake bars at bottom
        bar_area_y = panel.bottom - 32
        bar_width = int((panel_width - 80) / 2)
        bar_height = 12
        
        # Throttle bar
        throttle_bg = pygame.Rect(col1_x, bar_area_y, bar_width, bar_height)
        pygame.draw.rect(self.screen, (26, 28, 36), throttle_bg, border_radius=6)
        
        throttle_fill = throttle_bg.copy()
        throttle_fill.width = int(bar_width * self.throttle)
        if throttle_fill.width > 0:
            pygame.draw.rect(self.screen, PALETTE["good"], throttle_fill, border_radius=6)
        
        t_label = self.font_small.render(f"THR {self.throttle*100:.0f}%", True, PALETTE["muted"])
        self.screen.blit(t_label, (col1_x, bar_area_y - 16))
        
        # Brake bar
        brake_bg = pygame.Rect(col2_x, bar_area_y, bar_width, bar_height)
        pygame.draw.rect(self.screen, (26, 28, 36), brake_bg, border_radius=6)
        
        brake_fill = brake_bg.copy()
        brake_fill.width = int(bar_width * self.brake)
        if brake_fill.width > 0:
            pygame.draw.rect(self.screen, PALETTE["bad"], brake_fill, border_radius=6)
        
        b_label = self.font_small.render(f"BRK {self.brake*100:.0f}% ({brake_p*100:.0f}kPa)", True, PALETTE["muted"])
        self.screen.blit(b_label, (col2_x, bar_area_y - 16))

    def draw_system_health(self) -> None:
        """Draw industrial system health panel with sensor fusion indicators."""
        margin = 20
        panel_width = 320
        panel_height = 280
        panel_x = WIDTH - panel_width - margin
        panel_y = 130
        
        panel = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
        
        # Draw glass panel
        self.draw_glass_panel(panel, title="SENSOR STATUS", accent_color=PALETTE["accent"])
        
        t = self.telemetry_state
        p = self.physics_state
        
        # Sensor status grid
        y = panel.y + 35
        row_height = 32
        
        sensors = [
            ("LiDAR", [
                ("Noise", f"{t.get('lidar_noise_mm', 0):.1f}mm", t.get('lidar_noise_mm', 0) < 35),
                ("Dropout", f"{t.get('lidar_dropout', 0):.0%}", t.get('lidar_dropout', 0) < 0.15),
                ("Rate", f"{self.telemetry.lidar.scan_rate_hz:.0f}Hz", True),
            ]),
            ("Camera", [
                ("Blur", f"{t.get('motion_blur_index', 0):.2f}", t.get('motion_blur_index', 0) < 0.5),
                ("Exp", f"{t.get('exposure_ms', 0):.1f}ms", True),
                ("Light", f"{t.get('light_level_lux', 0):.0f}lx", t.get('light_level_lux', 0) > 50),
            ]),
            ("IMU", [
                ("Rate", f"{self.telemetry.imu_rate_hz}Hz", True),
                ("Drift", f"{t.get('gyro_drift_dps', 0):.3f}°/s", t.get('gyro_drift_dps', 0) < 0.1),
                ("Vib", f"{t.get('vibration_g', 0):.2f}g", t.get('vibration_g', 0) < 0.4),
            ]),
            ("GPS", [
                ("Error", f"±{t.get('gps_error_m', 0):.2f}m", t.get('gps_error_m', 0) < 0.6),
                ("Pos", f"{p.get('position_m', 0)/1000:.2f}km", True),
                ("Fix", "3D", True),
            ]),
        ]
        
        for sensor_name, items in sensors:
            # Sensor name
            name_text = self.font_small.render(sensor_name, True, PALETTE["accent"])
            self.screen.blit(name_text, (panel.x + 12, y))
            
            # Items
            item_x = panel.x + 75
            for label, value, is_good in items:
                status = "good" if is_good else "warn"
                self.draw_status_indicator(item_x, y + 7, status, size=4)
                val_text = self.font_small.render(f"{label} {value}", True, PALETTE["text"] if is_good else PALETTE["warn"])
                self.screen.blit(val_text, (item_x + 8, y))
                item_x += 80
            
            y += row_height
        
        # Divider
        y += 5
        pygame.draw.line(self.screen, (*PALETTE["muted"], 80), (panel.x + 15, y), (panel.right - 15, y), 1)
        y += 10
        
        # Sensor Fusion Indicators
        fusion_label = self.font_small.render("SENSOR FUSION", True, PALETTE["accent"])
        self.screen.blit(fusion_label, (panel.x + 12, y))
        y += 20
        
        fusion_pairs = [
            ("LiDAR ↔ IMU", random.random() > 0.05),  # 95% sync
            ("IMU ↔ GPS", random.random() > 0.1),     # 90% sync
            ("DPCM ↔ Track", random.random() > 0.08), # 92% sync
            ("Cam ↔ LiDAR", random.random() > 0.03),  # 97% sync
        ]
        
        fx = panel.x + 15
        for pair_name, is_synced in fusion_pairs:
            status = "good" if is_synced else "warn"
            self.draw_status_indicator(fx + 5, y + 7, status, size=4)
            pair_text = self.font_small.render(pair_name, True, PALETTE["text"])
            self.screen.blit(pair_text, (fx + 14, y))
            fx += 78
        
        y += 30
        
        # Performance stats
        energy = p.get('energy_kwh', 0)
        self.screen.blit(self.font_small.render(f"Energy: {energy:.2f} kWh", True, PALETTE["muted"]), 
                        (panel.x + 12, y))
        self.screen.blit(self.font_small.render(f"Anomalies: {len(self.anomalies)}", True, PALETTE["muted"]), 
                        (panel.x + 160, y))

    def _draw_sensor_row(self, x: int, y: int, width: int, name: str, 
                         items: List[Tuple[str, str, bool]]) -> None:
        """Draw a sensor status row with name and value indicators."""
        # Background
        row_rect = pygame.Rect(x, y, width, 46)
        pygame.draw.rect(self.screen, (24, 28, 38), row_rect, border_radius=8)
        
        # Sensor name
        name_text = self.font_body.render(name, True, PALETTE["accent"])
        self.screen.blit(name_text, (x + 12, y + 4))
        
        # Status indicators
        item_width = (width - 100) // len(items)
        item_x = x + 90
        
        for label, value, is_good in items:
            color = PALETTE["good"] if is_good else PALETTE["warn"]
            
            # Small indicator dot
            pygame.draw.circle(self.screen, color, (item_x + 6, y + 14), 4)
            
            # Label and value
            self.screen.blit(self.font_small.render(label, True, PALETTE["muted"]), (item_x + 16, y + 6))
            self.screen.blit(self.font_small.render(value, True, color), (item_x + 16, y + 24))
            
            item_x += item_width

    def draw_requirements(self) -> None:
        """Draw RDSO specification analysis panel matching the Req/Ach format with calculation proof."""
        panel = pygame.Rect(WIDTH - 455, 130, 435, 320)
        pygame.draw.rect(self.screen, (18, 22, 32), panel, border_radius=12)
        pygame.draw.rect(self.screen, PALETTE["rail"], panel, 2, border_radius=12)

        # Title
        title = self.font_body.render("Standard Requirements vs Achieved", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 14, panel.y + 10))
        
        # Get current telemetry values
        vib_g = self.telemetry_state.get("vibration_g", 0.0)
        gps_err = self.telemetry_state.get("gps_error_m", 0.5)
        speed_mps = max(0.1, self.speed)
        
        # Get full analysis from SpecificationAnalyzer
        analysis = self.spec_analyzer.get_full_analysis(speed_mps, vib_g, gps_err)
        
        # Build specification rows with calculation proof
        gauge = analysis["gauge"]
        align = analysis["alignment"]
        sampling = analysis["sampling"]
        
        specs = [
            {
                "name": "Gauge Accuracy",
                "req": "+/-0.5 mm",
                "ach": f"+/-{gauge['value_mm']:.2f} mm",
                "proof": f"({gauge['gsd_mm_px']:.1f}px GSD)",
                "meets": gauge["meets_spec"]
            },
            {
                "name": "Alignment Accuracy",
                "req": "+/-2 mm",
                "ach": f"+/-{align['value_mm']:.2f} mm",
                "proof": f"(vib {vib_g:.2f}g)",
                "meets": align["meets_spec"]
            },
            {
                "name": "Sampling Interval",
                "req": "<= 25 cm",
                "ach": f"{sampling['value_cm']:.1f} cm",
                "proof": f"@ {speed_mps:.0f} m/s",
                "meets": sampling["meets_spec"]
            },
            {
                "name": "GPS Localization",
                "req": "Sub-meter",
                "ach": f"~{gps_err:.2f} m",
                "proof": "(simulated)",
                "meets": analysis["gps_meets"]
            },
            {
                "name": "IMU Rate",
                "req": ">= 100 Hz",
                "ach": f"{analysis['imu_rate_hz']} Hz",
                "proof": "",
                "meets": analysis["imu_meets"]
            },
        ]
        
        # Render each specification row
        y = panel.y + 42
        row_height = 52
        
        for spec in specs:
            # Parameter name (left column)
            name_text = self.font_small.render(spec["name"], True, PALETTE["muted"])
            self.screen.blit(name_text, (panel.x + 14, y))
            
            # Requirement (right column, first line)
            req_text = self.font_small.render(f"Req: {spec['req']}", True, PALETTE["text"])
            self.screen.blit(req_text, (panel.x + 180, y))
            
            # Achieved value with proof (right column, second line)
            ach_color = PALETTE["good"] if spec["meets"] else PALETTE["warn"]
            if spec["proof"]:
                ach_full = f"Ach: {spec['ach']} {spec['proof']}"
            else:
                ach_full = f"Ach: {spec['ach']}"
            ach_text = self.font_small.render(ach_full, True, ach_color)
            self.screen.blit(ach_text, (panel.x + 180, y + 20))
            
            y += row_height
        
        # Separator line
        pygame.draw.line(self.screen, PALETTE["rail"], 
                        (panel.x + 14, y - 8), (panel.right - 14, y - 8))
        
        # Overall compliance summary
        compliance = analysis["overall_compliance_pct"]
        comp_color = PALETTE["good"] if compliance >= 80 else (PALETTE["warn"] if compliance >= 60 else PALETTE["bad"])
        comp_text = self.font_small.render(f"RDSO Compliance: {compliance:.0f}%", True, comp_color)
        self.screen.blit(comp_text, (panel.x + 14, y))
        
        # Max speed capability
        max_speed = analysis["sampling"].get("max_speed_kmh", 0)
        if max_speed > 0:
            speed_text = self.font_small.render(f"Max Survey Speed: {max_speed:.0f} km/h", True, PALETTE["accent"])
            self.screen.blit(speed_text, (panel.x + 220, y))


    def draw_feature_table(self) -> None:
        panel = pygame.Rect(20, HEIGHT - 295, int(WIDTH * 0.7), 275)
        pygame.draw.rect(self.screen, (16, 20, 28), panel, border_radius=12)
        pygame.draw.rect(self.screen, PALETTE["rail"], panel, 2, border_radius=12)

        title = self.font_body.render("Feature comparison", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 14, panel.y + 10))

        col_width = (panel.width - 320) / 3
        header_x = [int(panel.x + 260 + i * col_width) for i in range(3)]
        for i, name in enumerate(["IRIS (Our Model)", "Pavemetrics (LRAIL)", "ENSCO"]):
            hdr = self.font_small.render(name, True, PALETTE["muted"])
            self.screen.blit(hdr, (header_x[i], panel.y + 38))

        y = panel.y + 70
        for feat in FEATURES:
            feat_text = self.font_small.render(feat, True, PALETTE["text"])
            self.screen.blit(feat_text, (panel.x + 14, y))
            for col, (vendor, matrix) in enumerate(FEATURE_MATRIX):
                val = matrix.get(feat, False)
                color = PALETTE["good"] if val else PALETTE["bad"]
                box = pygame.Rect(header_x[col], y + 4, 18, 18)
                pygame.draw.rect(self.screen, (28, 32, 42), pygame.Rect(header_x[col], y + 4, 110, 18), border_radius=4)
                pygame.draw.circle(self.screen, color, box.center, 8)
                mark = "Y" if val else "N"
                mark_text = self.font_small.render(mark, True, PALETTE["text"])
                self.screen.blit(mark_text, (box.centerx - 5, box.centery - 8))
            y += 32

    def draw_dpcm_graph(self) -> None:
        """Draw engineering-grade DPCM signal graph (MATLAB/LabVIEW style)."""
        margin = 20
        panel_width = int(WIDTH * 0.28)
        panel_height = 140
        panel_x = 760  # After physics monitor (360 + 380 + 20 gap)
        panel_y = RAIL_Y + 40  # Align with other bottom panels
        
        panel = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
        
        # Draw glass panel
        self.draw_glass_panel(panel, title="DPCM SIGNAL ANALYSIS", accent_color=PALETTE["accent"])
        
        # Get LiDAR data
        scan = self.last_lidar_scan
        sigma_r_mm = scan.get("sigma_r_mm", 25.0)
        dropout_rate = scan.get("dropout_rate", 0.0)
        compression_ratio = scan.get("compression_ratio", 1.0)
        
        # Stats row
        stats_y = panel.y + 22
        stats = [
            (f"σ: {sigma_r_mm:.1f}mm", PALETTE["good"] if sigma_r_mm < 35 else PALETTE["warn"]),
            (f"CR: {compression_ratio:.1f}x", PALETTE["good"] if compression_ratio > 5 else PALETTE["warn"]),
            (f"DROP: {dropout_rate*100:.1f}%", PALETTE["good"] if dropout_rate < 0.05 else PALETTE["warn"]),
        ]
        sx = panel.x + 120
        for txt, col in stats:
            self.screen.blit(self.font_small.render(txt, True, col), (sx, stats_y))
            sx += 90
        
        # Graph area with black background
        graph_x = panel.x + 12
        graph_y = panel.y + 40
        graph_width = panel_width - 24
        graph_height = panel_height - 52
        
        pygame.draw.rect(self.screen, (8, 10, 14), 
                        pygame.Rect(graph_x, graph_y, graph_width, graph_height),
                        border_radius=4)
        
        # Thin grid lines
        for i in range(5):
            gy = graph_y + int(graph_height * i / 4)
            pygame.draw.line(self.screen, (30, 35, 45), (graph_x, gy), (graph_x + graph_width, gy), 1)
        for i in range(10):
            gx = graph_x + int(graph_width * i / 9)
            pygame.draw.line(self.screen, (30, 35, 45), (gx, graph_y), (gx, graph_y + graph_height), 1)
        
        # Threshold line
        threshold_y = graph_y + int(graph_height * 0.25)
        pygame.draw.line(self.screen, (*PALETTE["warn"], 150), 
                        (graph_x, threshold_y), (graph_x + graph_width, threshold_y), 1)
        
        # Draw waveform with neon cyan glow
        ranges = self.lidar_waveform if self.lidar_waveform else []
        rms_val = 0.0
        peak_val = 0.0
        spike_count = 0
        
        if len(ranges) > 1:
            num_points = min(len(ranges), 100)
            step_x = graph_width / num_points
            
            points = []
            for i in range(num_points):
                r = ranges[i] if i < len(ranges) else 1.5
                normalized = (r - 1.0) / 1.5
                py = graph_y + graph_height * (1 - normalized * 0.8)
                py = max(graph_y + 2, min(graph_y + graph_height - 2, py))
                px = graph_x + i * step_x
                points.append((px, py))
                
                # Calculate stats
                rms_val += (r - 1.5) ** 2
                if py < threshold_y:
                    spike_count += 1
                if r > peak_val:
                    peak_val = r
            
            rms_val = math.sqrt(rms_val / num_points)
            
            # Glow effect (draw thicker line behind)
            if len(points) > 1:
                pygame.draw.lines(self.screen, (0, 240, 255, 40), False, points, 4)
                pygame.draw.lines(self.screen, (0, 240, 255), False, points, 2)
            
            # Peak markers (red)
            for px, py in points:
                if py < threshold_y:
                    pygame.draw.circle(self.screen, PALETTE["bad"], (int(px), int(py)), 3)
        
        # Stats overlay (RMS, Peak, Spikes)
        stat_y = graph_y + graph_height - 14
        self.screen.blit(self.font_small.render(f"RMS: {rms_val:.3f}", True, PALETTE["muted"]), 
                        (graph_x + 5, stat_y))
        self.screen.blit(self.font_small.render(f"Peak: {peak_val:.2f}m", True, PALETTE["muted"]), 
                        (graph_x + 80, stat_y))
        self.screen.blit(self.font_small.render(f"Spikes: {spike_count}", True, 
                        PALETTE["bad"] if spike_count > 3 else PALETTE["muted"]), 
                        (graph_x + 175, stat_y))

    def draw_alerts(self) -> None:
        # Fixed position on right side, below system health
        margin = 20
        panel_width = 380
        system_health_bottom = 100 + 320  # system health panel
        gap = 10
        panel_y = system_health_bottom + gap
        panel_height = HEIGHT - panel_y - 80  # Fill remaining space
        panel_height = max(100, min(180, panel_height))
        panel_x = WIDTH - panel_width - margin
        
        panel = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
        pygame.draw.rect(self.screen, (22, 26, 36), panel, border_radius=12)
        pygame.draw.rect(self.screen, PALETTE["accent"], panel, 2, border_radius=12)

        title = self.font_body.render("Alerts and dispatch", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 14, panel.y + 10))

        if not self.anomalies:
            empty = self.font_small.render("Press SPACE to inject crack / misalignment event", True, PALETTE["muted"])
            self.screen.blit(empty, (panel.x + 14, panel.y + 50))
            return

        y = panel.y + 44
        for anomaly in self.anomalies[-5:][::-1]:
            age = anomaly.age()
            severity = anomaly.severity
            color = PALETTE["warn"] if severity < 0.6 else PALETTE["bad"]
            msg = f"{anomaly.label} | Severity {severity:0.2f} | {age:0.1f}s ago"
            text = self.font_small.render(msg, True, color)
            self.screen.blit(text, (panel.x + 14, y))
            y += 28

        hint = self.font_small.render("Dispatch -> Work order pushed to crew tablet", True, PALETTE["muted"])
        self.screen.blit(hint, (panel.x + 14, panel.bottom - 32))

    def draw_environment_panel(self) -> None:
        """Draw large, prominent Trip Control Center panel."""
        # Position: Bottom-left, above controls
        margin = 20
        panel_width = 320
        panel_height = 200
        panel_x = margin
        panel_y = RAIL_Y + 40
        
        panel = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
        
        # Draw panel with prominent border
        pygame.draw.rect(self.screen, (15, 18, 25), panel, border_radius=12)
        pygame.draw.rect(self.screen, PALETTE["accent"], panel, 3, border_radius=12)
        
        # Title
        title = self.font_title.render("TRIP CONTROL CENTER", True, PALETTE["accent"])
        self.screen.blit(title, (panel.x + 15, panel.y + 8))
        
        y = panel.y + 40
        
        # ========== TRIP STATUS (BIG) ==========
        trip_box = pygame.Rect(panel.x + 15, y, panel_width - 30, 45)
        if self.trip_active:
            # Recording - red pulsing background
            pulse = int(abs(math.sin(time.time() * 3)) * 30)
            pygame.draw.rect(self.screen, (180 + pulse, 50, 50), trip_box, border_radius=8)
            status_text = f"● REC  Trip ID: {self.trip_id}"
            trip_time = time.time() - self.trip_start_time
            time_text = f"Duration: {int(trip_time // 60):02d}:{int(trip_time % 60):02d}"
        else:
            pygame.draw.rect(self.screen, (40, 45, 55), trip_box, border_radius=8)
            status_text = "○ STANDBY"
            time_text = ""
        
        pygame.draw.rect(self.screen, (100, 105, 115), trip_box, 2, border_radius=8)
        status_render = self.font_body.render(status_text, True, (255, 255, 255))
        self.screen.blit(status_render, (trip_box.x + 12, trip_box.y + 5))
        if time_text:
            time_render = self.font_small.render(time_text, True, (220, 220, 220))
            self.screen.blit(time_render, (trip_box.x + 12, trip_box.y + 25))
        
        y += 50
        
        # ========== CLICKABLE START/END TRIP BUTTON ==========
        button_width = panel_width - 30
        button_height = 36
        self.trip_button_rect = pygame.Rect(panel.x + 15, y, button_width, button_height)
        
        # Check hover
        mouse_pos = pygame.mouse.get_pos()
        is_hovered = self.trip_button_rect.collidepoint(mouse_pos)
        
        if self.trip_active:
            # End Trip button - red with white text
            base_color = (220, 60, 60) if is_hovered else (200, 50, 50)
            pygame.draw.rect(self.screen, base_color, self.trip_button_rect, border_radius=8)
            pygame.draw.rect(self.screen, (255, 100, 100), self.trip_button_rect, 2, border_radius=8)
            button_text = "■  END TRIP & GENERATE REPORT"
            text_color = (255, 255, 255)
        else:
            # Start Trip button - cyan/teal with white text
            base_color = (0, 180, 200) if is_hovered else (0, 160, 180)
            pygame.draw.rect(self.screen, base_color, self.trip_button_rect, border_radius=8)
            pygame.draw.rect(self.screen, (0, 220, 240), self.trip_button_rect, 2, border_radius=8)
            button_text = "▶  START TRIP"
            text_color = (255, 255, 255)
        
        # Button text centered
        btn_text_surf = self.font_body.render(button_text, True, text_color)
        text_x = self.trip_button_rect.centerx - btn_text_surf.get_width() // 2
        text_y = self.trip_button_rect.centery - btn_text_surf.get_height() // 2
        self.screen.blit(btn_text_surf, (text_x, text_y))
        
        y += 45
        
        # ========== ENVIRONMENT ROW ==========
        col1_x = panel.x + 15
        col2_x = panel.x + 115
        col3_x = panel.x + 215
        
        # Temperature box
        temp_box = pygame.Rect(col1_x, y, 90, 50)
        pygame.draw.rect(self.screen, (30, 35, 45), temp_box, border_radius=6)
        pygame.draw.rect(self.screen, (80, 85, 95), temp_box, 1, border_radius=6)
        self.screen.blit(self.font_small.render("TEMP", True, PALETTE["muted"]), (col1_x + 5, y + 3))
        temp_color = PALETTE["good"] if 10 <= self.temperature_c <= 35 else PALETTE["warn"]
        temp_val = self.font_body.render(f"{self.temperature_c:.0f}°C", True, temp_color)
        self.screen.blit(temp_val, (col1_x + 10, y + 22))
        # +/- hint
        self.screen.blit(self.font_small.render("+/-", True, PALETTE["muted"]), (col1_x + 60, y + 32))
        
        # Humidity box
        hum_box = pygame.Rect(col2_x, y, 90, 50)
        pygame.draw.rect(self.screen, (30, 35, 45), hum_box, border_radius=6)
        pygame.draw.rect(self.screen, (80, 85, 95), hum_box, 1, border_radius=6)
        self.screen.blit(self.font_small.render("HUMIDITY", True, PALETTE["muted"]), (col2_x + 5, y + 3))
        hum_color = PALETTE["good"] if 30 <= self.humidity_pct <= 70 else PALETTE["warn"]
        hum_val = self.font_body.render(f"{self.humidity_pct:.0f}%", True, hum_color)
        self.screen.blit(hum_val, (col2_x + 10, y + 22))
        # H hint
        self.screen.blit(self.font_small.render("H", True, PALETTE["muted"]), (col2_x + 70, y + 32))
        
        # Weather box
        weather_box = pygame.Rect(col3_x, y, 90, 50)
        if self.is_raining:
            pygame.draw.rect(self.screen, (40, 60, 100), weather_box, border_radius=6)
            weather_text = "RAIN"
            weather_color = PALETTE["warn"]
        else:
            pygame.draw.rect(self.screen, (30, 45, 35), weather_box, border_radius=6)
            weather_text = "CLEAR"
            weather_color = PALETTE["good"]
        pygame.draw.rect(self.screen, (80, 85, 95), weather_box, 1, border_radius=6)
        self.screen.blit(self.font_small.render("WEATHER", True, PALETTE["muted"]), (col3_x + 5, y + 3))
        self.screen.blit(self.font_body.render(weather_text, True, weather_color), (col3_x + 10, y + 22))
        self.screen.blit(self.font_small.render("W", True, PALETTE["muted"]), (col3_x + 70, y + 32))
        
        y += 60
        
        # ========== ANOMALY INJECTION ROW ==========
        self.screen.blit(self.font_small.render("Inject Anomaly: 1-6 keys", True, PALETTE["text"]), (col1_x, y))
        y += 18
        
        anomaly_hints = ["1:Clip", "2:Ballast", "3:Crack", "4:Gauge", "5:Align", "6:Wear"]
        ax = col1_x
        for hint in anomaly_hints:
            self.screen.blit(self.font_small.render(hint, True, PALETTE["muted"]), (ax, y))
            ax += 48

    def draw_physics_panel(self) -> None:
        """Draw advanced physics monitoring panel."""
        # Position: Bottom-center, next to Trip Control
        margin = 20
        panel_width = 380
        panel_height = 200
        panel_x = 360  # Next to trip control
        panel_y = RAIL_Y + 40
        
        panel = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
        
        # Panel background
        pygame.draw.rect(self.screen, (15, 18, 25), panel, border_radius=12)
        pygame.draw.rect(self.screen, (0, 180, 220), panel, 2, border_radius=12)
        
        # Title
        title = self.font_title.render("PHYSICS MONITOR", True, (0, 200, 255))
        self.screen.blit(title, (panel.x + 15, panel.y + 8))
        
        y = panel.y + 35
        col1_x = panel.x + 15
        col2_x = panel.x + 200
        
        ap = self.advanced_physics
        ps = self.physics_state
        
        # Row 1: Davis Resistance & Adhesion
        # Davis Resistance
        davis_r = ap.calculate_davis_resistance(self.speed, 45000)
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col1_x, y, 170, 38), border_radius=6)
        self.screen.blit(self.font_small.render("DAVIS RESISTANCE", True, PALETTE["muted"]), (col1_x + 5, y + 2))
        davis_color = PALETTE["good"] if davis_r < 5000 else PALETTE["warn"] if davis_r < 10000 else PALETTE["bad"]
        self.screen.blit(self.font_body.render(f"{davis_r/1000:.1f} kN", True, davis_color), (col1_x + 10, y + 18))
        
        # Adhesion Status
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col2_x, y, 165, 38), border_radius=6)
        self.screen.blit(self.font_small.render("ADHESION", True, PALETTE["muted"]), (col2_x + 5, y + 2))
        slip_status = "SLIP!" if ap.wheel_slip > 0.02 else "OK"
        slip_color = PALETTE["bad"] if ap.wheel_slip > 0.02 else PALETTE["good"]
        self.screen.blit(self.font_body.render(f"μ={ap.adhesion_current:.2f} {slip_status}", True, slip_color), (col2_x + 10, y + 18))
        
        y += 45
        
        # Row 2: Brake Temperature & Motor Temp
        # Brake Temperature with color bar
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col1_x, y, 170, 38), border_radius=6)
        self.screen.blit(self.font_small.render("BRAKE TEMP", True, PALETTE["muted"]), (col1_x + 5, y + 2))
        brake_pct = min(1.0, (ap.brake_temp_c - 25) / 300)
        brake_color = (int(50 + 200 * brake_pct), int(200 * (1 - brake_pct)), 50)
        self.screen.blit(self.font_body.render(f"{ap.brake_temp_c:.0f}°C", True, brake_color), (col1_x + 10, y + 18))
        # Heat bar
        bar_width = int(80 * brake_pct)
        pygame.draw.rect(self.screen, brake_color, pygame.Rect(col1_x + 80, y + 22, bar_width, 8), border_radius=3)
        
        # Motor Temperature
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col2_x, y, 165, 38), border_radius=6)
        self.screen.blit(self.font_small.render("MOTOR TEMP", True, PALETTE["muted"]), (col2_x + 5, y + 2))
        motor_color = PALETTE["good"] if ap.motor_temp_c < 80 else PALETTE["warn"] if ap.motor_temp_c < 120 else PALETTE["bad"]
        self.screen.blit(self.font_body.render(f"{ap.motor_temp_c:.0f}°C", True, motor_color), (col2_x + 10, y + 18))
        
        y += 45
        
        # Row 3: Suspension & Track Quality
        # Suspension Deflection
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col1_x, y, 170, 38), border_radius=6)
        self.screen.blit(self.font_small.render("SUSPENSION", True, PALETTE["muted"]), (col1_x + 5, y + 2))
        defl_mm = ap.z_secondary * 1000
        susp_color = PALETTE["good"] if abs(defl_mm) < 20 else PALETTE["warn"]
        self.screen.blit(self.font_body.render(f"{defl_mm:+.1f} mm", True, susp_color), (col1_x + 10, y + 18))
        
        # Track Quality Index
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col2_x, y, 165, 38), border_radius=6)
        self.screen.blit(self.font_small.render("TRACK QUALITY", True, PALETTE["muted"]), (col2_x + 5, y + 2))
        tqi_color = PALETTE["good"] if ap.track_quality_index > 0.9 else PALETTE["warn"] if ap.track_quality_index > 0.7 else PALETTE["bad"]
        self.screen.blit(self.font_body.render(f"{ap.track_quality_index*100:.0f}%", True, tqi_color), (col2_x + 10, y + 18))
        
        y += 45
        
        # Row 4: Energy Stats
        pygame.draw.rect(self.screen, (25, 30, 40), pygame.Rect(col1_x, y, 350, 28), border_radius=6)
        energy = ps.get('energy_kwh', 0)
        regen = ap.energy_regenerated_kwh
        self.screen.blit(self.font_small.render(f"ENERGY: {energy:.2f} kWh consumed | {regen:.2f} kWh regen", True, PALETTE["text"]), (col1_x + 10, y + 6))

    def draw_waveform(self) -> None:
        panel = pygame.Rect(WIDTH - 455, HEIGHT - 145, 435, 115)
        pygame.draw.rect(self.screen, (18, 20, 30), panel, border_radius=12)
        pygame.draw.rect(self.screen, PALETTE["rail"], panel, 2, border_radius=12)

        title = self.font_small.render("Lidar return | Track geometry residual", True, PALETTE["text"])
        self.screen.blit(title, (panel.x + 14, panel.y + 6))

        base_y = panel.y + 60
        
        # Generate a realistic looking track profile signal using multiple frequencies
        points = []
        num_points = 100
        step_x = (panel.width - 20) / num_points
        
        # Use track_offset to scroll the signal spatially
        # We want to show the track "under" the sensor and slightly ahead/behind
        # Let's say the graph covers 20 meters of track centered on the sensor
        graph_range_m = 20.0
        m_per_step = graph_range_m / num_points
        
        current_pos = self.physics.position_m
        start_m = current_pos - graph_range_m / 2

        for i in range(num_points):
            # Sample position in world coordinates
            sample_pos_m = start_m + i * m_per_step
            
            # Composition of frequencies to simulate track roughness
            y_offset = 0
            y_offset += math.sin(sample_pos_m * 0.5) * 8.0   # Long wavelength (Alignment)
            y_offset += math.sin(sample_pos_m * 1.7 + 1.4) * 4.0
            y_offset += math.sin(sample_pos_m * 5.1) * 1.5   # Medium wavelength
            y_offset += math.sin(sample_pos_m * 13.0) * 0.8  # Short wavelength (Roughness)
            
            # Check for anomalies near this sample position
            for anomaly in self.anomalies:
                dist = abs(sample_pos_m - anomaly.position_m)
                if dist < 1.0: # Anomaly affects 1 meter of track
                    # Create a spike/dip shape
                    # Gaussian-ish shape
                    intensity = math.exp(-dist*dist * 10.0) * anomaly.severity * 40.0
                    # Randomize direction of spike based on anomaly hash or similar to keep it consistent
                    direction = 1 if hash(anomaly.label) % 2 == 0 else -1
                    y_offset += intensity * direction
            
            # Add sensor noise
            noise_level = self.telemetry_state.get("lidar_noise_mm", 1.0) * 0.1
            jitter = random.uniform(-1, 1) * noise_level
            
            px = panel.x + 10 + i * step_x
            py = base_y + y_offset + jitter
            
            # Clamp to panel
            py = max(panel.y + 25, min(panel.bottom - 10, py))
            
            points.append((px, py))

        if len(points) > 1:
            pygame.draw.lines(self.screen, PALETTE["good"], False, points, 2)
            
        # Draw a vertical line indicating "Current Sensor Position" (center)
        center_x = panel.x + 10 + (num_points // 2) * step_x
        pygame.draw.line(self.screen, PALETTE["accent"], (center_x, panel.y + 25), (center_x, panel.bottom - 10), 1)

    def draw_controls_hint(self) -> None:
        # Status indicators
        status_y = HEIGHT - 55
        indicators = []
        
        # Scanning status
        scan_color = PALETTE["good"] if self.scanning_enabled else PALETTE["bad"]
        indicators.append(("SCAN", scan_color, self.scanning_enabled))
        
        # Recording status
        rec_color = PALETTE["bad"] if self.recording_enabled else PALETTE["muted"]
        indicators.append(("REC", rec_color, self.recording_enabled))
        
        # Pause status
        pause_color = PALETTE["warn"] if self.simulation_paused else PALETTE["muted"]
        indicators.append(("PAUSED", pause_color, self.simulation_paused))
        
        # Draw status indicators
        x_pos = 30
        for label, color, active in indicators:
            # Draw circle indicator
            pygame.draw.circle(self.screen, color, (x_pos, status_y + 8), 6)
            if active:
                pygame.draw.circle(self.screen, (255, 255, 255), (x_pos, status_y + 8), 3)
            
            # Draw label
            lbl = self.font_small.render(label, True, color)
            self.screen.blit(lbl, (x_pos + 12, status_y))
            x_pos += lbl.get_width() + 35
        
        # Recording counter
        if self.recording_enabled:
            count = len(self.recorded_data.get("time", []))
            rec_text = self.font_small.render(f"[{count} pts]", True, PALETTE["bad"])
            self.screen.blit(rec_text, (x_pos, status_y))
        
        # Controls hint
        text = "S scan | R record | P pause | C clear | E export | SPACE anomaly | ESC quit"
        surf = self.font_small.render(text, True, PALETTE["muted"])
        bg = pygame.Surface((surf.get_width() + 20, surf.get_height() + 10), pygame.SRCALPHA)
        bg.fill((10, 12, 16, 180))
        pos_y = HEIGHT - 27
        self.screen.blit(bg, (20, pos_y))
        self.screen.blit(surf, (30, pos_y + 2))
    
    def _record_data_point(self) -> None:
        """Record current sensor data to buffers."""
        data = self.recorded_data
        
        # Limit buffer size
        if len(data["time"]) >= self.max_recorded_points:
            for key in data:
                data[key].pop(0)
        
        # Record values
        data["time"].append(self.sim_time)
        data["speed"].append(self.speed)
        data["accel"].append(self.physics_state.get("accel_mps2", 0))
        data["lidar_sigma"].append(self.last_lidar_scan.get("sigma_r_mm", 0))
        data["compression_ratio"].append(self.last_lidar_scan.get("compression_ratio", 0))
        data["dropout_rate"].append(self.last_lidar_scan.get("dropout_rate", 0))
        data["imu_bias_x"].append(self.last_imu_reading.get("bias_accel", [0, 0, 0])[0] * 1000)
        data["imu_bias_y"].append(self.last_imu_reading.get("bias_accel", [0, 0, 0])[1] * 1000)
    
    def export_chart_html(self) -> None:
        """Export recorded data to an interactive HTML chart."""
        data = self.recorded_data
        if not data["time"]:
            return
        
        html = f'''<!DOCTYPE html>
<html><head>
<title>IRIS Sensor Recording</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
body {{ font-family: 'Segoe UI', sans-serif; background: #1a1d24; color: #e8e8e8; padding: 20px; }}
.container {{ max-width: 1400px; margin: 0 auto; }}
h1 {{ color: #4dabf7; }}
.chart-container {{ background: #252830; padding: 20px; border-radius: 12px; margin: 20px 0; }}
.stats {{ display: flex; gap: 20px; margin: 20px 0; }}
.stat {{ background: #252830; padding: 15px 25px; border-radius: 8px; border-left: 4px solid #4dabf7; }}
.stat h3 {{ margin: 0; color: #888; font-size: 12px; }}
.stat p {{ margin: 5px 0 0; font-size: 24px; font-weight: bold; }}
</style>
</head><body>
<div class="container">
<h1>IRIS Sensor Data Recording</h1>
<div class="stats">
<div class="stat"><h3>Duration</h3><p>{data["time"][-1] - data["time"][0]:.1f} s</p></div>
<div class="stat"><h3>Points</h3><p>{len(data["time"])}</p></div>
<div class="stat"><h3>Max Speed</h3><p>{max(data["speed"]):.1f} m/s</p></div>
<div class="stat"><h3>Avg Compression</h3><p>{sum(data["compression_ratio"])/len(data["compression_ratio"]):.1f}x</p></div>
</div>
<div class="chart-container"><canvas id="speedChart"></canvas></div>
<div class="chart-container"><canvas id="lidarChart"></canvas></div>
<div class="chart-container"><canvas id="imuChart"></canvas></div>
</div>
<script>
const timeLabels = {list([f"{t:.1f}" for t in data["time"]])};
new Chart(document.getElementById('speedChart'), {{
type: 'line', 
data: {{ labels: timeLabels, datasets: [
  {{ label: 'Speed (m/s)', data: {data["speed"]}, borderColor: '#4dabf7', fill: false }},
  {{ label: 'Accel (m/s²)', data: {data["accel"]}, borderColor: '#69db7c', fill: false, yAxisID: 'y1' }}
]}},
options: {{ responsive: true, plugins: {{ title: {{ display: true, text: 'Vehicle Dynamics' }} }},
scales: {{ y: {{ title: {{ display: true, text: 'Speed' }} }}, y1: {{ position: 'right', title: {{ display: true, text: 'Accel' }} }} }} }}
}});
new Chart(document.getElementById('lidarChart'), {{
type: 'line',
data: {{ labels: timeLabels, datasets: [
  {{ label: 'Sigma (mm)', data: {data["lidar_sigma"]}, borderColor: '#ffa94d', fill: false }},
  {{ label: 'Compression', data: {data["compression_ratio"]}, borderColor: '#4dabf7', fill: false, yAxisID: 'y1' }},
  {{ label: 'Dropout %', data: {[r*100 for r in data["dropout_rate"]]}, borderColor: '#ff6b6b', fill: false }}
]}},
options: {{ responsive: true, plugins: {{ title: {{ display: true, text: 'LiDAR DPCM Performance' }} }} }}
}});
new Chart(document.getElementById('imuChart'), {{
type: 'line',
data: {{ labels: timeLabels, datasets: [
  {{ label: 'Bias X (mm/s²)', data: {data["imu_bias_x"]}, borderColor: '#ff6b6b', fill: false }},
  {{ label: 'Bias Y (mm/s²)', data: {data["imu_bias_y"]}, borderColor: '#4dabf7', fill: false }}
]}},
options: {{ responsive: true, plugins: {{ title: {{ display: true, text: 'IMU Bias Random Walk' }} }} }}
}});
</script></body></html>'''
        
        with open("recorded_data_chart.html", "w") as f:
            f.write(html)
        webbrowser.open("recorded_data_chart.html")

    # -------- simulation logic --------
    def maybe_add_anomaly(self) -> None:
        now = time.time()
        if now - self.last_anomaly > 6 and random.random() < 0.01:
            self.spawn_anomaly()

    def spawn_anomaly(self, anomaly_type: Optional[AnomalyType] = None) -> None:
        """Spawn a track anomaly, optionally of a specific type."""
        # Random type if not specified
        if anomaly_type is None:
            anomaly_type = random.choice(list(AnomalyType))
        
        severity = random.uniform(0.35, 0.95)
        
        # Spawn anomaly ahead of the train
        current_pos = self.physics.position_m
        spawn_dist = random.uniform(50, 150)  # 50-150m ahead
        
        anomaly = ScanAnomaly(
            position_m=current_pos + spawn_dist,
            severity=severity,
            anomaly_type=anomaly_type,
        )
        
        self.anomalies.append(anomaly)
        
        # Track in trip if active
        if self.trip_active:
            self.trip_anomalies.append(anomaly)
        
        self.last_anomaly = time.time()
        logger.info("Anomaly injected: %s | severity=%.2f | total=%d", 
                   anomaly_type.description, severity, len(self.anomalies))

    def toggle_trip(self) -> None:
        """Start or end a trip recording."""
        if not self.trip_active:
            # Start new trip
            self.trip_active = True
            self.trip_id = str(uuid.uuid4())[:8]
            self.trip_start_time = time.time()
            self.trip_start_position = self.physics.position_m
            self.trip_data.clear()
            self.trip_anomalies.clear()
            self.trip_max_speed = 0.0
            self.trip_total_distance = 0.0
            
            # Clear time-series data buffers
            for key in self.trip_timeseries:
                self.trip_timeseries[key].clear()
            self.trip_last_sample_time = time.time()
            
            logger.info(f"TRIP STARTED: ID={self.trip_id}")
        else:
            # End trip and export
            self.trip_active = False
            trip_duration = time.time() - self.trip_start_time
            self.trip_total_distance = self.physics.position_m - self.trip_start_position
            logger.info(f"TRIP ENDED: ID={self.trip_id} | Duration={trip_duration:.1f}s | Distance={self.trip_total_distance/1000:.2f}km")
            
            # Generate HTML report
            self.generate_html_trip_report()
    
    def collect_trip_data_point(self) -> None:
        """Collect a data point for trip time-series (called during main loop when trip active)."""
        if not self.trip_active:
            return
        
        # Sample every 0.5 seconds
        now = time.time()
        if now - self.trip_last_sample_time < 0.5:
            return
        self.trip_last_sample_time = now
        
        # Update max speed
        if self.speed > self.trip_max_speed:
            self.trip_max_speed = self.speed
        
        # Record time-series data
        elapsed = now - self.trip_start_time
        ts = self.trip_timeseries
        ts["time_labels"].append(f"{elapsed:.1f}s")
        ts["speed_data"].append(self.speed * 3.6)  # km/h
        ts["accel_data"].append(self.physics_state.get("accel_mps2", 0))
        ts["lidar_noise_data"].append(self.telemetry_state.get("lidar_noise_mm", 25))
        ts["compression_data"].append(self.last_lidar_scan.get("compression_ratio", 5.0))
        ts["vibration_data"].append(self.telemetry_state.get("vibration_g", 0))
        
        # Enhanced data for RDSO compliance
        # Vertical acceleration (from vibration sensor - represents track-induced vertical movement)
        vertical_g = self.telemetry_state.get("vibration_g", 0)
        ts["vertical_accel_data"].append(vertical_g)
        
        # Lateral acceleration (simulate from curvature and speed: a = v²/r)
        curvature = self.physics_state.get("curvature_1pm", 0)
        if curvature > 0:
            lateral_accel = (self.speed ** 2) * curvature / 9.81  # in g
        else:
            lateral_accel = random.uniform(0.02, 0.08)  # Base lateral noise
        ts["lateral_accel_data"].append(min(0.5, lateral_accel))
        
        # GPS data with timestamp (simulated coordinates based on position)
        position_km = self.physics.position_m / 1000.0
        # Delhi area simulation: lat ~28.6, lon ~77.2, moving along track
        base_lat, base_lon = 28.6139, 77.2090
        lat = base_lat + position_km * 0.001  # ~100m per 0.001 degrees
        lon = base_lon + position_km * 0.0008
        
        ts["gps_log"].append({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "lat": lat,
            "lon": lon,
            "speed_kmh": self.speed * 3.6,
            "vibration_g": vertical_g,
            "position_km": position_km,
        })
    
    def generate_html_trip_report(self) -> None:
        """Generate the advanced HTML trip report with visualizations using analyze_log.py."""
        # Calculate aggregate statistics
        speed_data_raw = self.trip_timeseries.get("speed_data", [])
        avg_speed = sum(speed_data_raw) / len(speed_data_raw) if speed_data_raw else 0
        
        # Build anomaly list
        anomalies_list = []
        for a in self.trip_anomalies:
            anomalies_list.append({
                "type": a.anomaly_type.description,
                "position_km": a.position_m / 1000.0,
                "severity": a.severity,
                "detected_by": a.anomaly_type.detected_by,
                "time": datetime.fromtimestamp(a.created_at).strftime("%I:%M:%S %p"),
            })
        
        # Convert time labels to numeric for charts
        time_labels = self.trip_timeseries.get("time_labels", [])
        time_data = []
        for t in time_labels:
            try:
                # Parse "1.5s" format to float
                time_data.append(float(t.replace("s", "")))
            except:
                time_data.append(0)
        
        # Build trip data dictionary for AnalyzeReportGenerator
        trip_data = {
            "trip_id": self.trip_id,
            "date": datetime.now().strftime("%d %B %Y"),
            "duration_s": time.time() - self.trip_start_time,
            "distance_km": self.trip_total_distance / 1000.0,
            "max_speed_kmh": self.trip_max_speed * 3.6,
            "avg_speed_kmh": avg_speed,
            "anomaly_count": len(self.trip_anomalies),
            "max_vibration": max(self.trip_timeseries.get("vibration_data", [0.1])),
            "max_lidar_noise": max(self.trip_timeseries.get("lidar_noise_data", [25])),
            "total_energy": self.physics_state.get("energy_kwh", 0),
            
            # Environment conditions during trip
            "temperature_c": self.temperature_c,
            "humidity_pct": self.humidity_pct,
            "weather": "Rain" if self.is_raining else "Clear",
            
            # Time-series data for charts
            "time_data": time_data,
            "speed_data": self.trip_timeseries.get("speed_data", []),
            "accel_data": self.trip_timeseries.get("accel_data", []),
            "vibration_data": self.trip_timeseries.get("vibration_data", []),
            "lidar_noise_data": self.trip_timeseries.get("lidar_noise_data", []),
            "compression_data": self.trip_timeseries.get("compression_data", []),
            "throttle_data": [self.throttle] * len(time_data) if time_data else [],
            "brake_data": [self.brake] * len(time_data) if time_data else [],
            
            # RDSO Compliance Data (accelerometer)
            "vertical_accel_data": self.trip_timeseries.get("vertical_accel_data", []),
            "lateral_accel_data": self.trip_timeseries.get("lateral_accel_data", []),
            
            # GPS Log with timestamps
            "gps_log": self.trip_timeseries.get("gps_log", []),
            
            # Anomalies
            "anomalies": anomalies_list,
        }
        
        # Use AnalyzeReportGenerator from analyze_log.py
        generator = AnalyzeReportGenerator()
        files = generator.generate_report(trip_data, auto_open=True)
        
        # Log generated files
        for ftype, fpath in files.items():
            if isinstance(fpath, list):
                for f in fpath:
                    logger.info(f"Generated: {f}")
            else:
                logger.info(f"Generated: {fpath}")

    def export_trip_xml(self) -> None:
        """Export user-friendly anomaly report in XML format."""
        # Create XML structure
        root = ET.Element("TrackInspectionReport")
        root.set("generated", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        
        # ========== TRIP INFORMATION (Simple) ==========
        trip_info = ET.SubElement(root, "TripInformation")
        ET.SubElement(trip_info, "TripID").text = self.trip_id or "MANUAL"
        
        # Format time nicely
        start_time = datetime.fromtimestamp(self.trip_start_time or time.time())
        end_time = datetime.now()
        duration = time.time() - (self.trip_start_time or time.time())
        
        ET.SubElement(trip_info, "Date").text = start_time.strftime("%d %B %Y")
        ET.SubElement(trip_info, "StartTime").text = start_time.strftime("%I:%M %p")
        ET.SubElement(trip_info, "EndTime").text = end_time.strftime("%I:%M %p")
        ET.SubElement(trip_info, "Duration").text = f"{int(duration // 60)} minutes {int(duration % 60)} seconds"
        ET.SubElement(trip_info, "DistanceCovered").text = f"{self.trip_total_distance/1000:.2f} km"
        ET.SubElement(trip_info, "MaxSpeed").text = f"{self.trip_max_speed * 3.6:.0f} km/h"
        
        # Weather conditions (simple)
        weather = ET.SubElement(trip_info, "Weather")
        weather.text = "Rainy" if self.is_raining else "Clear"
        weather.set("temperature", f"{self.temperature_c:.0f}°C")
        weather.set("humidity", f"{self.humidity_pct:.0f}%")
        
        # ========== ANOMALY SUMMARY ==========
        summary = ET.SubElement(root, "AnomalySummary")
        ET.SubElement(summary, "TotalAnomaliesFound").text = str(len(self.trip_anomalies))
        
        # Count by severity
        critical = sum(1 for a in self.trip_anomalies if a.severity >= 0.8)
        high = sum(1 for a in self.trip_anomalies if 0.6 <= a.severity < 0.8)
        medium = sum(1 for a in self.trip_anomalies if 0.4 <= a.severity < 0.6)
        low = sum(1 for a in self.trip_anomalies if a.severity < 0.4)
        
        severity_counts = ET.SubElement(summary, "BySeverity")
        ET.SubElement(severity_counts, "Critical").text = str(critical)
        ET.SubElement(severity_counts, "High").text = str(high)
        ET.SubElement(severity_counts, "Medium").text = str(medium)
        ET.SubElement(severity_counts, "Low").text = str(low)
        
        # Count by type
        type_counts = {}
        for a in self.trip_anomalies:
            type_name = a.anomaly_type.description
            type_counts[type_name] = type_counts.get(type_name, 0) + 1
        
        by_type = ET.SubElement(summary, "ByType")
        for type_name, count in type_counts.items():
            type_elem = ET.SubElement(by_type, "Type")
            type_elem.set("name", type_name)
            type_elem.text = str(count)
        
        # ========== DETAILED ANOMALY LIST (User-Friendly) ==========
        anomalies_list = ET.SubElement(root, "DetectedAnomalies")
        
        for i, anomaly in enumerate(self.trip_anomalies, 1):
            anom = ET.SubElement(anomalies_list, "Anomaly")
            anom.set("number", str(i))
            
            # Severity level in words
            if anomaly.severity >= 0.8:
                severity_level = "CRITICAL"
                priority = "Immediate Action Required"
            elif anomaly.severity >= 0.6:
                severity_level = "HIGH"
                priority = "Schedule Urgent Repair"
            elif anomaly.severity >= 0.4:
                severity_level = "MEDIUM"
                priority = "Plan Maintenance"
            else:
                severity_level = "LOW"
                priority = "Monitor"
            
            # Human-readable info
            ET.SubElement(anom, "DefectType").text = anomaly.anomaly_type.description
            ET.SubElement(anom, "SeverityLevel").text = severity_level
            ET.SubElement(anom, "SeverityScore").text = f"{anomaly.severity * 100:.0f}%"
            ET.SubElement(anom, "Location").text = f"KM {anomaly.position_m/1000:.3f}"
            ET.SubElement(anom, "DetectionTime").text = datetime.fromtimestamp(anomaly.created_at).strftime("%I:%M:%S %p")
            ET.SubElement(anom, "DetectedUsing").text = anomaly.anomaly_type.detected_by
            ET.SubElement(anom, "MaintenancePriority").text = priority
            
            # Additional user-friendly description
            descriptions = {
                "MISSING_CLIP": "A rail fastening clip is missing. This can cause rail movement and gauge issues.",
                "BALLAST_ISSUE": "Track ballast shows signs of degradation or fouling. Affects drainage and stability.",
                "TRACK_CRACK": "A crack has been detected in the rail. May require immediate inspection.",
                "GAUGE_DRIFT": "Track gauge is deviating from standard. Can affect wheel passage.",
                "VERTICAL_MISALIGNMENT": "Vertical profile irregularity detected. May cause ride discomfort.",
                "RAIL_WEAR": "Rail head shows excessive wear. Monitor for potential rail replacement.",
            }
            ET.SubElement(anom, "Description").text = descriptions.get(anomaly.anomaly_type.name, "Track anomaly detected.")
        
        # ========== RECOMMENDATIONS ==========
        if self.trip_anomalies:
            recommendations = ET.SubElement(root, "Recommendations")
            
            if critical > 0:
                rec = ET.SubElement(recommendations, "Recommendation")
                rec.set("priority", "URGENT")
                rec.text = f"{critical} critical defect(s) require immediate attention. Deploy inspection team."
            
            if high > 0:
                rec = ET.SubElement(recommendations, "Recommendation")
                rec.set("priority", "HIGH")
                rec.text = f"{high} high-severity defect(s) should be repaired within 7 days."
            
            if medium > 0:
                rec = ET.SubElement(recommendations, "Recommendation")
                rec.set("priority", "MEDIUM")
                rec.text = f"{medium} defect(s) to be included in next scheduled maintenance."
            
            if low > 0:
                rec = ET.SubElement(recommendations, "Recommendation")
                rec.set("priority", "LOW")
                rec.text = f"{low} minor defect(s) noted for monitoring."
        
        # Write to file with nice formatting
        filename = f"anomaly_report_{self.trip_id or 'manual'}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xml"
        tree = ET.ElementTree(root)
        ET.indent(tree, space="    ")
        tree.write(filename, encoding="utf-8", xml_declaration=True)
        
        logger.info(f"Anomaly report exported: {filename}")
        
        # Print to console
        abs_path = os.path.abspath(filename)
        print(f"\n{'='*70}")
        print(f"  TRACK INSPECTION REPORT SAVED")
        print(f"{'='*70}")
        print(f"  File: {filename}")
        print(f"  Anomalies Found: {len(self.trip_anomalies)}")
        print(f"    - Critical: {critical}  |  High: {high}  |  Medium: {medium}  |  Low: {low}")
        print(f"{'='*70}\n")

    def handle_input(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        
        # Throttle (0-100%)
        if keys[pygame.K_UP]:
            self.throttle = min(1.0, self.throttle + 0.5 * dt)
            self.brake = 0.0 # Interlock
        elif keys[pygame.K_DOWN]:
            self.throttle = max(0.0, self.throttle - 0.5 * dt)
            
        # Brake (0-100%)
        # We can use W/S for brake if we want separate controls, 
        # but let's stick to the "Master Controller" feel where DOWN eventually brakes?
        # Actually, let's make it explicit:
        # UP: Increase Power / Decrease Brake
        # DOWN: Decrease Power / Increase Brake
        
        # But the previous logic was:
        # UP: Throttle Up, Brake Down
        # DOWN: Brake Up, Throttle Down
        # That is actually a good "Combined Handle" logic.
        
        if keys[pygame.K_UP]:
            if self.brake > 0:
                self.brake = max(0.0, self.brake - 1.0 * dt)
                self.throttle = 0.0
            else:
                self.throttle = min(1.0, self.throttle + 0.5 * dt)
                
        if keys[pygame.K_DOWN]:
            if self.throttle > 0:
                self.throttle = max(0.0, self.throttle - 1.0 * dt)
                self.brake = 0.0
            else:
                self.brake = min(1.0, self.brake + 0.5 * dt)

        # Emergency
        if keys[pygame.K_BACKSPACE]:
            self.brake = 1.0
            self.throttle = 0.0

    def draw_anomalies_on_track(self) -> None:
        current_pos = self.physics.position_m
        
        # Train is visually located at roughly WIDTH * 0.3 (coach body center)
        # But let's say the "sensor" point is at WIDTH * 0.5 for simplicity of visualization relative to track
        # Actually, draw_coach puts the body at WIDTH * 0.12 + WIDTH * 0.52 / 2 ~= WIDTH * 0.38
        train_screen_x = WIDTH * 0.38
        
        # Pixels per meter. 
        # In draw_track, track_offset += speed * dt * 0.6. 
        # This implies 1 meter moves 0.6 pixels? No, that's just a scrolling speed factor.
        # Let's define a visual scale.
        # If sleeper spacing is WIDTH / 40 ~= 32px. Standard sleeper spacing is ~0.6m.
        # So 32px ~= 0.6m => ~53 px/m.
        pixels_per_meter = 53.0

        for anomaly in self.anomalies:
            # Relative position to train
            rel_m = anomaly.position_m - current_pos
            
            # Screen X
            # If rel_m is positive (ahead), it should be to the right of the train?
            # Wait, the track moves LEFT. So objects ahead are to the RIGHT.
            screen_x = train_screen_x + rel_m * pixels_per_meter
            
            # Only draw if on screen
            if -50 < screen_x < WIDTH + 50:
                decay = max(0.0, 1.0 - anomaly.age() / 15)
                size = 10 + anomaly.severity * 20 * decay
                color = (
                    int(PALETTE["bad"][0]),
                    int(PALETTE["bad"][1] * decay + 20),
                    int(PALETTE["bad"][2] * decay + 20),
                )
                pygame.draw.circle(
                    self.screen,
                    color,
                    (int(screen_x), int(RAIL_Y - 8)),
                    int(size),
                )
                
                # Draw label if close
                if -100 < screen_x < WIDTH + 100:
                     lbl = self.font_small.render(f"{anomaly.label}", True, color)
                     self.screen.blit(lbl, (int(screen_x) - lbl.get_width()//2, int(RAIL_Y - 40)))

    def loop(self) -> None:
        running = True
        while running:
            frame_dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            self.accumulator += frame_dt
            simulated_dt = 0.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                
                # ========== MOUSE CLICK DETECTION FOR TRIP BUTTON ==========
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if hasattr(self, 'trip_button_rect') and self.trip_button_rect:
                        if self.trip_button_rect.collidepoint(event.pos):
                            self.toggle_trip()
                
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    if event.key == pygame.K_SPACE:
                        self.spawn_anomaly()
                    if event.key == pygame.K_F1:
                        webbrowser.open("help.html")
                    # Scanning control (S key)
                    if event.key == pygame.K_s:
                        self.scanning_enabled = not self.scanning_enabled
                        logger.info(f"Scanning {'ENABLED' if self.scanning_enabled else 'DISABLED'}")
                    # Recording control (R key)
                    if event.key == pygame.K_r:
                        self.recording_enabled = not self.recording_enabled
                        logger.info(f"Recording {'STARTED' if self.recording_enabled else 'STOPPED'} - {len(self.recorded_data['time'])} points")
                    # Pause simulation (P key)
                    if event.key == pygame.K_p:
                        self.simulation_paused = not self.simulation_paused
                        logger.info(f"Simulation {'PAUSED' if self.simulation_paused else 'RESUMED'}")
                    # Clear recorded data (C key)
                    if event.key == pygame.K_c:
                        for key in self.recorded_data:
                            self.recorded_data[key].clear()
                        logger.info("Recorded data CLEARED")
                    # Export chart (E key)
                    if event.key == pygame.K_e:
                        self.export_chart_html()
                        logger.info("Chart exported to recorded_data_chart.html")
                    
                    # ========== TRIP CONTROL (T key) ==========
                    if event.key == pygame.K_t:
                        self.toggle_trip()
                    
                    # ========== WEATHER TOGGLE (W key) ==========
                    if event.key == pygame.K_w:
                        self.is_raining = not self.is_raining
                        self.env_noise_multiplier = 1.5 if self.is_raining else 1.0
                        logger.info(f"Weather: {'RAIN' if self.is_raining else 'CLEAR'}")
                    
                    # ========== TEMPERATURE ADJUST (+/- keys) ==========
                    if event.key == pygame.K_EQUALS or event.key == pygame.K_PLUS:
                        self.temperature_c = min(50.0, self.temperature_c + 5.0)
                        logger.info(f"Temperature: {self.temperature_c}°C")
                    if event.key == pygame.K_MINUS:
                        self.temperature_c = max(-10.0, self.temperature_c - 5.0)
                        logger.info(f"Temperature: {self.temperature_c}°C")
                    
                    # ========== HUMIDITY ADJUST (H key + shift) ==========
                    if event.key == pygame.K_h:
                        mods = pygame.key.get_mods()
                        if mods & pygame.KMOD_SHIFT:
                            self.humidity_pct = max(10.0, self.humidity_pct - 10.0)
                        else:
                            self.humidity_pct = min(100.0, self.humidity_pct + 10.0)
                        logger.info(f"Humidity: {self.humidity_pct}%")
                    
                    # ========== ANOMALY TYPE INJECTION (1-6 keys) ==========
                    anomaly_keys = {
                        pygame.K_1: AnomalyType.MISSING_CLIP,
                        pygame.K_2: AnomalyType.BALLAST_ISSUE,
                        pygame.K_3: AnomalyType.TRACK_CRACK,
                        pygame.K_4: AnomalyType.GAUGE_DRIFT,
                        pygame.K_5: AnomalyType.VERTICAL_MISALIGNMENT,
                        pygame.K_6: AnomalyType.RAIL_WEAR,
                    }
                    if event.key in anomaly_keys:
                        self.spawn_anomaly(anomaly_keys[event.key])
                    
                    # ========== XML EXPORT (X key) ==========
                    if event.key == pygame.K_x:
                        self.export_trip_xml()

            # Only simulate if not paused
            if not self.simulation_paused:
                while self.accumulator >= self.fixed_dt:
                    self.handle_input(self.fixed_dt)
                    self.maybe_add_anomaly()
                    
                    # Physics update now handles grade/curvature internally via TrackSystem
                    self.physics_state = self.physics.update(self.fixed_dt, self.throttle, self.brake)
                    
                    self.speed = self.physics_state["velocity_mps"]
                    self.telemetry_state = self.telemetry.tick(self.fixed_dt, self.speed)
                    
                    # Track max speed if trip is active
                    if self.trip_active and self.speed > self.trip_max_speed:
                        self.trip_max_speed = self.speed
                    
                    # Collect trip time-series data
                    self.collect_trip_data_point()
                    
                    # ========== ADVANCED PHYSICS UPDATES ==========
                    ap = self.advanced_physics
                    ps = self.physics_state
                    
                    # Update adhesion based on weather and temperature
                    ap.update_adhesion(self.is_raining, self.temperature_c)
                    ap.ambient_temp_c = self.temperature_c
                    
                    # Update brake temperature
                    brake_force = ps.get('brake_force', 0)
                    ap.update_brake_temperature(self.fixed_dt, brake_force, self.speed)
                    
                    # Update motor temperature (simplified - heating with power, cooling with air)
                    power = ps.get('drive_force', 0) * self.speed
                    ap.motor_temp_c += power / 1e7 * self.fixed_dt  # Heat up
                    ap.motor_temp_c -= 0.01 * (ap.motor_temp_c - ap.ambient_temp_c) * self.fixed_dt  # Cool
                    ap.motor_temp_c = max(ap.ambient_temp_c, min(200, ap.motor_temp_c))
                    
                    # Update suspension from track excitation (vibration proxy)
                    vibration = self.telemetry_state.get('vibration_g', 0.1)
                    track_excitation = vibration * 0.01 * math.sin(self.sim_time * 50)
                    ap.update_suspension(self.fixed_dt, track_excitation)
                    
                    # Update wheel slip detection
                    tractive_force = ps.get('drive_force', 0)
                    ap.update_wheel_slip(tractive_force, 45000)
                    
                    # Update track degradation (very slow)
                    lateral_force = ps.get('lateral_accel', 0) * 45000
                    ap.update_track_degradation(self.fixed_dt, lateral_force, self.speed)
                    
                    # Regenerative energy tracking
                    if brake_force > 0 and self.speed > 5:
                        regen_power = brake_force * self.speed * ap.regen_efficiency
                        ap.energy_regenerated_kwh += regen_power * self.fixed_dt / 3.6e6
                    
                    # Generate advanced IMU reading - only when moving
                    if self.speed >= 0.5:
                        true_accel = [
                            self.physics_state.get("accel_mps2", 0),
                            self.physics_state.get("lateral_accel", 0),
                            GRAVITY  # Vertical includes gravity
                        ]
                        true_omega = [0.01, 0.0, self.physics_state.get("curvature", 0) * self.speed]
                        vibration = self.telemetry_state.get("vibration_g", 0.1)
                        self.last_imu_reading = self.advanced_imu.update(true_accel, true_omega, vibration)
                    else:
                        # Train stopped - IMU idle
                        self.last_imu_reading = {
                            "accel_meas": [0.0, 0.0, 0.0],
                            "omega_meas": [0.0, 0.0, 0.0],
                            "bias_accel": [0.0, 0.0, 0.0],
                            "bias_gyro": [0.0, 0.0, 0.0],
                            "status": "IDLE"
                        }
                    
                    self.sim_time += self.fixed_dt
                    self.accumulator -= self.fixed_dt
                    simulated_dt += self.fixed_dt
                    
                    # Record data at 10 Hz
                    if self.recording_enabled and int(self.sim_time * 10) > int((self.sim_time - self.fixed_dt) * 10):
                        self._record_data_point()
            else:
                # When paused, just drain accumulator
                self.accumulator = 0.0
            
            # Generate LiDAR scan at 12 Hz (every ~83ms) - only if scanning enabled AND train is moving
            if self.scanning_enabled and self.speed >= 0.5 and int(self.sim_time * 12) > int((self.sim_time - simulated_dt) * 12):
                # Generate base profile from track position
                current_pos = self.physics.position_m
                base_profile = []
                for k in range(self.lidar_dpcm.num_beams):
                    angle = k * self.lidar_dpcm.angular_res_rad
                    # Simulate track profile with sinusoidal variation
                    base_range = 1.5 + 0.3 * math.sin(current_pos * 0.5 + angle * 2)
                    base_range += 0.1 * math.sin(current_pos * 2.3 + angle * 5)
                    
                    # Add anomaly effects
                    for anomaly in self.anomalies:
                        dist = abs(current_pos - anomaly.position_m)
                        if dist < 3.0:
                            spike = math.exp(-dist * dist * 0.5) * anomaly.severity * 0.5
                            base_range += spike
                    
                    base_profile.append(base_range)
                
                vibration = self.telemetry_state.get("vibration_g", 0.1)
                self.last_lidar_scan = self.lidar_dpcm.generate_scan(base_profile, vibration)
            elif self.speed < 0.5:
                # Train stopped - clear LiDAR data
                self.last_lidar_scan = {
                    "sigma_r_mm": 0.0,
                    "dropout_rate": 0.0,
                    "compression_ratio": 0.0,
                    "ranges": [],
                    "status": "IDLE"
                }
                self.lidar_waveform = []  # Clear waveform when stopped
                
                # Store for DPCM history
                if "compression_ratio" in self.last_lidar_scan:
                    self.dpcm_history.append(self.last_lidar_scan["compression_ratio"])
                    if len(self.dpcm_history) > 100:
                        self.dpcm_history.pop(0)
                
                # Store subset of ranges for waveform display
                self.lidar_waveform = self.last_lidar_scan.get("ranges", [])[:120]

            # CSV Logging (10 Hz)
            if self.sim_time - self.last_csv_time >= 0.1:
                self.csv_writer.writerow([
                    f"{self.sim_time:.2f}",
                    f"{self.speed:.3f}",
                    f"{self.physics_state.get('accel_mps2', 0):.3f}",
                    f"{self.throttle:.2f}",
                    f"{self.brake:.2f}",
                    f"{self.physics_state.get('grade_pct', 0):.2f}",
                    f"{self.physics_state.get('curvature', 0):.5f}",
                    f"{self.telemetry_state.get('vibration_g', 0):.3f}",
                    f"{self.telemetry_state.get('lidar_noise_mm', 0):.2f}",
                    f"{self.telemetry_state.get('gps_error_m', 0):.3f}",
                    len(self.anomalies),
                    f"{self.physics_state.get('energy_kwh', 0):.4f}"
                ])
                self.last_csv_time = self.sim_time

            # Log snapshot once per second
            now = time.time()
            if now - self.last_log_time > 1.0:
                logger.info(
                    "v=%.2f m/s a=%.2f m/s^2 throttle=%.2f brake=%.2f anomalies=%d",
                    self.speed,
                    self.physics_state.get("accel_mps2", 0.0),
                    self.throttle,
                    self.brake,
                    len(self.anomalies),
                )
                self.last_log_time = now

            self.screen.fill(PALETTE["bg"])
            self.draw_grid()
            draw_dt = simulated_dt if simulated_dt > 0 else frame_dt
            self.draw_track(draw_dt)
            self.draw_anomalies_on_track()
            self.draw_coach(draw_dt)

            self.draw_header()
            self.draw_speed_banner()
            self.draw_environment_panel()  # Environmental conditions & trip status
            self.draw_physics_panel()  # Advanced physics monitor
            self.draw_telemetry_card()
            self.draw_physics_card()
            self.draw_system_health()
            self.draw_dpcm_graph()
            self.draw_alerts()
            self.draw_waveform()
            self.draw_controls_hint()

            pygame.display.flip()

        self.csv_file.close()
        pygame.quit()


def main() -> None:
    ui = DigitalTwinUI()
    ui.loop()


if __name__ == "__main__":
    main()
