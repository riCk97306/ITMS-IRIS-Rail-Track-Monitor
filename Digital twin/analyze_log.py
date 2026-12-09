"""
IRIS Comprehensive Trip Report Generator v5.0
Generates detailed HTML reports with:
- RDSO specification compliance comparison
- Environment details during inspection
- Anomaly type distribution pie chart with frequency
- Chainage mapping with positions
- MMD (Moving Mean Deviation) and SOD (Standard Deviation) analysis
- DPCM compression curve with mathematical equations
- Model limitation ranges
- All graphs based on mathematical equations
"""

import json
import os
import webbrowser
import math
from datetime import datetime
from typing import Dict, List
import uuid
from collections import Counter
import socket
import threading
import http.server
import socketserver
import pandas as pd
import xlsxwriter

# Global server reference to prevent multiple starts
_REPORT_SERVER = None


# RDSO Specifications for LHB Coaches
RDSO_LIMITS = {
    "vertical_accel_preferable_g": 0.30,
    "vertical_accel_max_g": 0.35,
    "lateral_accel_preferable_g": 0.30,
    "lateral_accel_max_g": 0.35,
    "max_speed_kmh": 130,
    "gauge_tolerance_mm": 3.0,
    "twist_tolerance_mm_per_m": 2.0,
    "alignment_tolerance_mm": 5.0,
}

# IRIS Model Specifications and Limitations
MODEL_SPECIFICATIONS = {
    "lidar": {
        "name": "LiDAR Scanner",
        "range_min_m": 0.05,
        "range_max_m": 50.0,
        "accuracy_mm": 25,
        "scan_rate_hz": 12,
        "beams": 360,
        "formula": "σ_r = σ_base × (1 + α × V_g)",
        "formula_desc": "Noise increases with vibration",
    },
    "camera": {
        "name": "Industrial Camera",
        "resolution": "4096 × 3000",
        "fps": 120,
        "exposure_ms": 0.9,
        "formula": "blur = v × t_exp / pixel_size",
        "formula_desc": "Motion blur dependent on speed",
    },
    "imu": {
        "name": "IMU / Accelerometer",
        "rate_hz": 200,
        "accel_range_g": 16,
        "gyro_range_dps": 2000,
        "formula": "a_m = R_wb^T × (a_w - g) + b_a + n_a",
        "formula_desc": "Measurement with bias and noise",
    },
    "gps": {
        "name": "RTK-GPS",
        "accuracy_m": 0.02,
        "update_hz": 10,
        "formula": "p_m = p_true + n_gps",
        "formula_desc": "Position with Gaussian noise",
    },
    "dpcm": {
        "name": "DPCM Compression",
        "quantization_mm": 20,
        "formula": "r̂[k] = 2×r[k-1] - r[k-2]",
        "formula_desc": "2-tap linear predictor for compression",
    },
}


class TripReportGenerator:
    """
    Comprehensive Trip Report Generator v5.0 with mathematical models.
    
    Features:
    - RDSO specification comparison table
    - Environment conditions during inspection
    - Anomaly distribution pie chart
    - Chainage-based position mapping
    - MMD/SOD statistical analysis
    - DPCM compression curve with equations
    - Model limitation ranges
    """
    
    def __init__(self, output_dir: str = "."):
        self.output_dir = output_dir
        self.report_version = "5.0"
    
    def generate_report(self, trip_data: Dict, auto_open: bool = True) -> Dict[str, str]:
        """Generate comprehensive HTML report with PDF download."""
        trip_id = trip_data.get("trip_id", str(uuid.uuid4())[:8])
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"iris_report_{trip_id}_{timestamp}"
        
        generated_files = {}
        html_path = self._generate_html(trip_data, f"{base_name}.html")
        generated_files["html"] = html_path
        
        # Generate Excel Report
        excel_path = self.generate_excel_report(trip_data, f"{base_name}.xlsx")
        generated_files["excel"] = excel_path
        
        if auto_open and html_path:
            webbrowser.open('file://' + os.path.realpath(html_path))
            
            # Start local server if not already running
            self.start_report_server()
        
        return generated_files

    def get_local_ip(self):
        """Get the local IP address of the machine."""
        try:
            # Connect to an external server (doesn't actually send data) to get the interface IP
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def start_report_server(self, port=8000):
        """Start a simple HTTP server in the background to serve reports."""
        global _REPORT_SERVER
        if _REPORT_SERVER:
            return  # Server already running

        def run_server():
            global _REPORT_SERVER
            handler = http.server.SimpleHTTPRequestHandler
            # Change directory to output dir for serving
            os.chdir(self.output_dir)
            try:
                with socketserver.TCPServer(("", port), handler) as httpd:
                    _REPORT_SERVER = httpd
                    print(f"Serving reports at http://{self.get_local_ip()}:{port}")
                    httpd.serve_forever()
            except OSError as e:
                print(f"Could not start server on port {port}: {e}")

        thread = threading.Thread(target=run_server, daemon=True)
        thread.start()

    
    def _calculate_mmd_sod(self, data: List[float], window_size: int = 10) -> Dict:
        """Calculate Moving Mean Deviation and Standard Deviation."""
        if not data or len(data) < window_size:
            return {"mmd": [], "sod": [], "mean": 0, "std": 0}
        
        # Overall statistics
        mean_val = sum(data) / len(data)
        variance = sum((x - mean_val) ** 2 for x in data) / len(data)
        std_val = math.sqrt(variance)
        
        # Moving calculations
        mmd_values = []
        sod_values = []
        
        for i in range(len(data) - window_size + 1):
            window = data[i:i + window_size]
            window_mean = sum(window) / len(window)
            
            # MMD: Mean deviation from the mean
            mmd = sum(abs(x - window_mean) for x in window) / len(window)
            mmd_values.append(round(mmd, 4))
            
            # SOD: Standard deviation of window
            window_var = sum((x - window_mean) ** 2 for x in window) / len(window)
            sod = math.sqrt(window_var)
            sod_values.append(round(sod, 4))
        
        return {
            "mmd": mmd_values,
            "sod": sod_values,
            "mean": round(mean_val, 4),
            "std": round(std_val, 4),
        }
    
    def _generate_rail_profile_data(self) -> Dict:
        """
        Generate simulated rail profile data (Ideal vs Measured).
        Simulates a UIC 60 rail profile with some wear.
        """
        # Ideal Profile (Simplified UIC 60 approximation)
        # Head, Web, Foot coordinates (mm)
        ideal_x = [-36, -36, -18, -8, -8, -20, -75, -75, 75, 75, 20, 8, 8, 18, 36, 36, -36]
        ideal_y = [-10, -45, -55, -70, -120, -140, -150, -170, -170, -150, -140, -120, -70, -55, -45, -10, -10]
        
        # Adjust to match the visual style of Fig.6 (approximate coordinates based on image)
        # Top of head at (0,0) roughly
        ideal_x = [-35, -36, -37, -35, -20, -10, -8, -8, -15, -75, -75, 75, 75, 15, 8, 8, 10, 20, 35, 37, 36, 35, -35]
        ideal_y = [-10, -20, -30, -40, -50, -60, -80, -120, -140, -150, -172, -172, -150, -140, -120, -80, -60, -50, -40, -30, -20, -10, -10]
        
        # Create smoother ideal profile
        t = [i for i in range(len(ideal_x))]
        
        # Measured Profile (Simulated wear)
        # Apply some random noise and wear to the head
        measured_x = []
        measured_y = []
        
        import random
        random.seed(42) # For consistent results
        
        v_wear = 3.70
        l_wear = 0.74
        h_wear = 2.38
        
        for x, y in zip(ideal_x, ideal_y):
            # Apply wear mostly on the head (top part, y > -50)
            if y > -50:
                # Simulate wear on the gauge corner (left side for this example)
                if x < 0: 
                    nx = x + l_wear + random.uniform(-0.5, 0.5)
                    ny = y - v_wear + random.uniform(-0.5, 0.5)
                else:
                    nx = x + random.uniform(-0.2, 0.2)
                    ny = y - v_wear * 0.5 + random.uniform(-0.2, 0.2) # Less wear on field side
            else:
                # Just noise on the web and foot
                nx = x + random.uniform(-0.5, 0.5)
                ny = y + random.uniform(-0.5, 0.5)
            
            measured_x.append(nx)
            measured_y.append(ny)
            
        return {
            "ideal": {"x": ideal_x, "y": ideal_y},
            "measured": {"x": measured_x, "y": measured_y},
            "metrics": {
                "v_wear": v_wear,
                "l_wear": l_wear,
                "h_wear": h_wear,
                "a_wear": 4.57,
                "rail_inc": 3.97
            }
        }

    def generate_excel_report(self, trip_data: Dict, filename: str) -> str:
        """Generate a professional multi-sheet Excel report."""
        filepath = os.path.join(self.output_dir, filename)
        
        # Prepare data for different sheets
        
        # Sheet 1: Summary
        summary_data = {
            "Parameter": ["Trip ID", "Date", "Duration (min)", "Distance (km)", "Max Speed (km/h)", "Avg Speed (km/h)", "Anomalies Detected", "Max Vibration (g)", "Track Grade"],
            "Value": [
                trip_data.get("trip_id", "N/A"),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                f"{trip_data.get('duration_s', 0)/60:.1f}",
                trip_data.get("distance_km", 0),
                trip_data.get("max_speed_kmh", 0),
                trip_data.get("avg_speed_kmh", 0),
                trip_data.get("anomaly_count", 0),
                trip_data.get("max_vibration", 0),
                self._assess_track_condition(trip_data)["grade"]
            ]
        }
        df_summary = pd.DataFrame(summary_data)
        
        # Sheet 2: Anomalies
        anomalies = trip_data.get("anomalies", [])
        if anomalies:
            df_anomalies = pd.DataFrame(anomalies)
        else:
            df_anomalies = pd.DataFrame({"Message": ["No anomalies detected"]})
            
        # Sheet 3: Sensor Logs
        # Create a dataframe from time_data and other lists
        length = len(trip_data.get("time_data", []))
        logs_data = {
            "Time (s)": trip_data.get("time_data", []),
            "Speed (km/h)": trip_data.get("speed_data", [])[:length],
            "Vertical Accel (g)": trip_data.get("vertical_accel_data", [])[:length],
            "Lateral Accel (g)": trip_data.get("lateral_accel_data", [])[:length],
            "LiDAR Noise (mm)": trip_data.get("lidar_noise_data", [])[:length]
        }
        # Ensure all lists are same length
        min_len = min(len(v) for v in logs_data.values()) if logs_data else 0
        logs_data = {k: v[:min_len] for k, v in logs_data.items()}
        df_logs = pd.DataFrame(logs_data)
        
        # Sheet 4: Rail Profile
        profile_data = self._generate_rail_profile_data()
        # Make lists equal length for dataframe
        ideal_x = profile_data["ideal"]["x"]
        ideal_y = profile_data["ideal"]["y"]
        meas_x = profile_data["measured"]["x"]
        meas_y = profile_data["measured"]["y"]
        
        df_profile = pd.DataFrame({
            "Ideal X (mm)": ideal_x,
            "Ideal Y (mm)": ideal_y,
            "Measured X (mm)": meas_x,
            "Measured Y (mm)": meas_y
        })
        
        # Create Excel Writer
        writer = pd.ExcelWriter(filepath, engine='xlsxwriter')
        workbook = writer.book
        
        # Formats
        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#1a365d', 'font_color': 'white', 'border': 1})
        cell_fmt = workbook.add_format({'border': 1})
        title_fmt = workbook.add_format({'bold': True, 'font_size': 14, 'font_color': '#1a365d'})
        
        # Write Sheet 1
        df_summary.to_excel(writer, sheet_name='Summary', startrow=2, index=False)
        worksheet = writer.sheets['Summary']
        worksheet.write(0, 0, "IRIS Trip Summary Report", title_fmt)
        worksheet.set_column(0, 0, 25)
        worksheet.set_column(1, 1, 30)
        
        # Write Sheet 2
        df_anomalies.to_excel(writer, sheet_name='Anomalies', startrow=1, index=False)
        worksheet = writer.sheets['Anomalies']
        worksheet.write(0, 0, "Detected Anomalies", title_fmt)
        worksheet.set_column(0, 5, 20)
        
        # Write Sheet 3
        df_logs.to_excel(writer, sheet_name='Sensor Logs', startrow=1, index=False)
        worksheet = writer.sheets['Sensor Logs']
        worksheet.write(0, 0, "Detailed Sensor Logs", title_fmt)
        worksheet.set_column(0, 5, 15)
        
        # Write Sheet 4
        df_profile.to_excel(writer, sheet_name='Rail Profile', startrow=4, index=False)
        worksheet = writer.sheets['Rail Profile']
        worksheet.write(0, 0, "Rail Profile Measurement", title_fmt)
        
        # Add Metrics to Sheet 4
        metrics = profile_data["metrics"]
        worksheet.write(1, 0, "Metric", header_fmt)
        worksheet.write(1, 1, "Value", header_fmt)
        row = 2
        for k, v in metrics.items():
            worksheet.write(row, 0, k.upper(), cell_fmt)
            worksheet.write(row, 1, v, cell_fmt)
            row += 1
            
        worksheet.set_column(0, 3, 18)
        
        # Create a chart for Rail Profile in Excel
        chart = workbook.add_chart({'type': 'scatter', 'subtype': 'smooth'})
        
        # Ideal Series
        chart.add_series({
            'name': 'Ideal Profile',
            'categories': ['Rail Profile', 5, 0, 5 + len(ideal_x) - 1, 0],
            'values':     ['Rail Profile', 5, 1, 5 + len(ideal_y) - 1, 1],
            'line':       {'color': 'blue', 'width': 2},
            'marker':     {'type': 'none'},
        })
        
        # Measured Series
        chart.add_series({
            'name': 'Measured Profile',
            'categories': ['Rail Profile', 5, 2, 5 + len(meas_x) - 1, 2],
            'values':     ['Rail Profile', 5, 3, 5 + len(meas_y) - 1, 3],
            'line':       {'color': 'red', 'width': 2},
            'marker':     {'type': 'none'},
        })
        
        chart.set_title({'name': 'Rail Profile Comparison'})
        chart.set_x_axis({'name': 'Width (mm)', 'min': -80, 'max': 80})
        chart.set_y_axis({'name': 'Height (mm)', 'min': -180, 'max': 0})
        
        worksheet.insert_chart('F2', chart)
        
        writer.close()
        return filepath
    
    def _assess_track_condition(self, trip_data: Dict) -> Dict:
        """Assess overall track condition based on inspection data."""
        max_vib = trip_data.get("max_vibration", 0)
        vert_data = trip_data.get("vertical_accel_data", [0.1])
        lat_data = trip_data.get("lateral_accel_data", [0.05])
        max_vert_accel = max(vert_data) if vert_data else 0.1
        max_lat_accel = max(lat_data) if lat_data else 0.05
        anomaly_count = trip_data.get("anomaly_count", 0)
        
        # Calculate compliance scores
        vib_score = 100 - min(100, (max_vib / RDSO_LIMITS["vertical_accel_max_g"]) * 100)
        vert_score = 100 - min(100, (max_vert_accel / RDSO_LIMITS["vertical_accel_max_g"]) * 100)
        lat_score = 100 - min(100, (max_lat_accel / RDSO_LIMITS["lateral_accel_max_g"]) * 100)
        anomaly_penalty = min(50, anomaly_count * 10)
        
        overall_score = (vib_score * 0.3 + vert_score * 0.3 + lat_score * 0.2 + (100 - anomaly_penalty) * 0.2)
        
        if overall_score >= 90:
            grade, grade_text, color = "A", "Excellent", "#02ff78"
        elif overall_score >= 75:
            grade, grade_text, color = "B", "Good", "#00d4ff"
        elif overall_score >= 60:
            grade, grade_text, color = "C", "Fair", "#ffb300"
        else:
            grade, grade_text, color = "D", "Poor", "#ff4a4a"
        
        recommendations = []
        if max_vib > RDSO_LIMITS["vertical_accel_preferable_g"]:
            recommendations.append("Schedule track geometry correction")
        if max_vert_accel > RDSO_LIMITS["vertical_accel_preferable_g"]:
            recommendations.append("Inspect ballast condition and tamping")
        if max_lat_accel > RDSO_LIMITS["lateral_accel_preferable_g"]:
            recommendations.append("Check alignment and curve parameters")
        if anomaly_count > 3:
            recommendations.append("Priority inspection for detected anomalies")
        if not recommendations:
            recommendations.append("Continue regular maintenance schedule")
        
        if max_vib > RDSO_LIMITS["vertical_accel_max_g"] or max_vert_accel > RDSO_LIMITS["vertical_accel_max_g"]:
            safety = "SPEED RESTRICTION RECOMMENDED"
            safety_color = "#ff4a4a"
        elif anomaly_count > 5:
            safety = "REQUIRES IMMEDIATE ATTENTION"
            safety_color = "#ff4a4a"
        elif overall_score < 60:
            safety = "MAINTENANCE PRIORITY"
            safety_color = "#ffb300"
        else:
            safety = "SAFE FOR OPERATION"
            safety_color = "#02ff78"
        
        return {
            "grade": grade,
            "grade_text": grade_text,
            "grade_color": color,
            "score": overall_score,
            "safety": safety,
            "safety_color": safety_color,
            "recommendations": recommendations,
        }
    
    def _generate_html(self, trip_data: Dict, filename: str) -> str:
        """Generate comprehensive HTML report."""
        filepath = os.path.join(self.output_dir, filename)
        
        # Get local IP for QR code
        local_ip = self.get_local_ip()
        server_port = 8000
        report_url = f"http://{local_ip}:{server_port}/{filename}"

        
        # Extract basic data
        trip_id = trip_data.get("trip_id", "N/A")
        duration = trip_data.get("duration_s", 0)
        distance = trip_data.get("distance_km", 0)
        max_speed = trip_data.get("max_speed_kmh", 0)
        avg_speed = trip_data.get("avg_speed_kmh", 0)
        anomaly_count = trip_data.get("anomaly_count", 0)
        max_vib = trip_data.get("max_vibration", 0)
        max_noise = trip_data.get("max_lidar_noise", 0)
        energy = trip_data.get("total_energy", 0)
        
        # Environment data
        temperature = trip_data.get("temperature_c", 25.0)
        humidity = trip_data.get("humidity_pct", 50.0)
        weather = trip_data.get("weather", "Clear")
        
        # Accelerometer data
        vertical_accel = trip_data.get("vertical_accel_data", trip_data.get("vibration_data", []))
        lateral_accel = trip_data.get("lateral_accel_data", [0.05] * len(vertical_accel))
        max_vert = max(vertical_accel) if vertical_accel else 0
        max_lat = max(lateral_accel) if lateral_accel else 0
        avg_vert = sum(vertical_accel) / len(vertical_accel) if vertical_accel else 0
        avg_lat = sum(lateral_accel) / len(lateral_accel) if lateral_accel else 0
        
        # MMD/SOD Analysis for vertical acceleration
        mmd_sod_vert = self._calculate_mmd_sod(vertical_accel)
        mmd_sod_lat = self._calculate_mmd_sod(lateral_accel)
        
        # Track condition assessment
        track_condition = self._assess_track_condition(trip_data)
        
        # Anomaly type distribution for pie chart
        anomalies = trip_data.get("anomalies", [])
        anomaly_types = [a.get("type", "Unknown") for a in anomalies]
        anomaly_counts = dict(Counter(anomaly_types))
        anomaly_labels = json.dumps(list(anomaly_counts.keys()))
        anomaly_values = json.dumps(list(anomaly_counts.values()))
        
        # Chainage data (positions along track)
        gps_log = trip_data.get("gps_log", [])
        chainage_data = []
        for point in gps_log:
            chainage_data.append({
                "chainage_km": point.get("position_km", 0),
                "speed": point.get("speed_kmh", 0),
                "vibration": point.get("vibration_g", 0),
            })
        
        # JSON data for charts
        time_data = trip_data.get("time_data", list(range(len(vertical_accel))))
        time_json = json.dumps(time_data)
        speed_json = json.dumps([round(s, 2) for s in trip_data.get("speed_data", [])])
        accel_json = json.dumps([round(a, 3) for a in trip_data.get("accel_data", [])])
        vib_json = json.dumps([round(v, 4) for v in vertical_accel])
        lat_accel_json = json.dumps([round(l, 4) for l in lateral_accel])
        lidar_json = json.dumps([round(n, 1) for n in trip_data.get("lidar_noise_data", [])])
        dpcm_json = json.dumps([round(c, 2) for c in trip_data.get("compression_data", [])])
        
        # MMD/SOD JSON
        mmd_json = json.dumps(mmd_sod_vert["mmd"])
        sod_json = json.dumps(mmd_sod_vert["sod"])
        
        # Chainage positions
        chainage_km = json.dumps([round(c["chainage_km"], 3) for c in chainage_data[:50]])
        chainage_vib = json.dumps([round(c["vibration"], 4) for c in chainage_data[:50]])
        
        # Rail Profile Data
        rail_profile = self._generate_rail_profile_data()
        ideal_x_json = json.dumps(rail_profile["ideal"]["x"])
        ideal_y_json = json.dumps(rail_profile["ideal"]["y"])
        meas_x_json = json.dumps(rail_profile["measured"]["x"])
        meas_y_json = json.dumps(rail_profile["measured"]["y"])
        metrics = rail_profile["metrics"]
        
        # RDSO compliance status
        vert_status = "✓ PASS" if max_vert <= RDSO_LIMITS["vertical_accel_max_g"] else "✗ FAIL"
        vert_class = "success" if max_vert <= RDSO_LIMITS["vertical_accel_max_g"] else "danger"
        lat_status = "✓ PASS" if max_lat <= RDSO_LIMITS["lateral_accel_max_g"] else "✗ FAIL"
        lat_class = "success" if max_lat <= RDSO_LIMITS["lateral_accel_max_g"] else "danger"
        speed_status = "✓ PASS" if max_speed <= RDSO_LIMITS["max_speed_kmh"] else "✗ FAIL"
        speed_class = "success" if max_speed <= RDSO_LIMITS["max_speed_kmh"] else "danger"
        
        # Sensor health
        lidar_health = "OPERATIONAL" if max_noise < 35 else "DEGRADED"
        lidar_color = "#02ff78" if max_noise < 35 else "#ffb300"
        
        # Anomalies table
        anomaly_rows = ""
        for i, anom in enumerate(anomalies):
            severity = anom.get("severity", 0)
            sev_class = "danger" if severity > 0.7 else ("warning" if severity > 0.4 else "success")
            anomaly_rows += f'''
            <tr>
                <td>{i + 1}</td>
                <td>{anom.get("type", "Unknown")}</td>
                <td>{anom.get("position_km", 0):.3f} km</td>
                <td><span class="badge {sev_class}">{severity:.0%}</span></td>
                <td>{anom.get("detected_by", "Sensor")}</td>
                <td>{anom.get("time", "N/A")}</td>
            </tr>'''
        
        # GPS Log table
        gps_rows = ""
        for i, point in enumerate(gps_log[:20]):
            gps_rows += f'''
            <tr>
                <td>{point.get("timestamp", "N/A")}</td>
                <td>{point.get("position_km", 0):.3f}</td>
                <td>{point.get("lat", 0):.6f}</td>
                <td>{point.get("lon", 0):.6f}</td>
                <td>{point.get("speed_kmh", 0):.1f}</td>
                <td>{point.get("vibration_g", 0):.4f}</td>
            </tr>'''
        
        # Model specifications table
        model_rows = ""
        for key, spec in MODEL_SPECIFICATIONS.items():
            model_rows += f'''
            <tr>
                <td><strong>{spec["name"]}</strong></td>
                <td><code>{spec["formula"]}</code></td>
                <td>{spec["formula_desc"]}</td>
            </tr>'''
        
        # Recommendations list
        rec_html = "".join([f"<li>{r}</li>" for r in track_condition["recommendations"]])
        
        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>IRIS Detailed Inspection Report - {trip_id}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@2.0.0"></script>
    <script src="https://html2canvas.hertzen.com/dist/html2canvas.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>

    <style>
        :root {{
            --bg-primary: #0d1117;
            --bg-card: #21262d;
            --accent-cyan: #00d4ff;
            --accent-green: #02ff78;
            --accent-amber: #ffb300;
            --accent-red: #ff4a4a;
            --text-primary: #e6edf3;
            --text-secondary: #8b949e;
            --border: #30363d;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ font-family: 'Segoe UI', sans-serif; background: var(--bg-primary); color: var(--text-primary); padding: 20px; line-height: 1.6; }}
        .container {{ max-width: 1500px; margin: 0 auto; }}
        
        .header {{ background: linear-gradient(135deg, #1a365d 0%, #2d3748 100%); border-radius: 16px; padding: 30px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 20px; }}
        .header h1 {{ color: var(--accent-cyan); font-size: 26px; }}
        .header p {{ color: var(--text-secondary); }}
        .trip-id {{ font-size: 18px; color: var(--accent-green); font-weight: 600; }}
        
        .download-panel {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 20px; }}
        .btn {{ padding: 10px 20px; border-radius: 8px; font-weight: 600; text-decoration: none; display: inline-flex; align-items: center; gap: 8px; cursor: pointer; border: none; font-size: 14px; }}
        .btn-pdf {{ background: linear-gradient(135deg, #e53e3e 0%, #c53030 100%); color: white; }}
        .btn:hover {{ opacity: 0.9; }}
        
        .section {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; margin-bottom: 20px; }}
        .section h2 {{ color: var(--accent-cyan); margin-bottom: 14px; font-size: 18px; border-bottom: 1px solid var(--border); padding-bottom: 10px; }}
        .section h3 {{ color: var(--text-primary); margin: 14px 0 10px; font-size: 15px; }}
        
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; margin-bottom: 20px; }}
        .stat-card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 14px; text-align: center; }}
        .stat-card h4 {{ color: var(--text-secondary); font-size: 10px; text-transform: uppercase; margin-bottom: 4px; }}
        .stat-card .value {{ font-size: 22px; font-weight: 700; color: var(--accent-cyan); }}
        .stat-card .unit {{ font-size: 10px; color: var(--text-secondary); }}
        .stat-card.success .value {{ color: var(--accent-green); }}
        .stat-card.warning .value {{ color: var(--accent-amber); }}
        .stat-card.danger .value {{ color: var(--accent-red); }}
        
        .grade-card {{ display: flex; align-items: center; gap: 20px; padding: 16px; background: rgba(0,212,255,0.05); border-radius: 10px; margin-bottom: 16px; }}
        .grade-badge {{ width: 70px; height: 70px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 32px; font-weight: 700; }}
        .grade-info h3 {{ font-size: 16px; margin-bottom: 4px; }}
        .safety-badge {{ padding: 5px 10px; border-radius: 16px; font-size: 11px; font-weight: 600; }}
        
        .env-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
        .env-item {{ padding: 12px; background: rgba(0,0,0,0.2); border-radius: 8px; text-align: center; }}
        .env-item .icon {{ font-size: 20px; }}
        .env-item .label {{ font-size: 10px; color: var(--text-secondary); }}
        .env-item .value {{ font-size: 16px; font-weight: 600; }}
        
        table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        th, td {{ padding: 8px 10px; text-align: left; border-bottom: 1px solid var(--border); }}
        th {{ color: var(--text-secondary); font-size: 10px; text-transform: uppercase; background: rgba(0,0,0,0.2); }}
        code {{ background: rgba(0,212,255,0.1); padding: 2px 6px; border-radius: 4px; font-family: 'Consolas', monospace; color: var(--accent-cyan); }}
        
        .badge {{ padding: 3px 6px; border-radius: 4px; font-size: 10px; font-weight: 600; }}
        .badge.success {{ background: rgba(2, 255, 120, 0.2); color: var(--accent-green); }}
        .badge.warning {{ background: rgba(255, 179, 0, 0.2); color: var(--accent-amber); }}
        .badge.danger {{ background: rgba(255, 74, 74, 0.2); color: var(--accent-red); }}
        
        .chart-container {{ height: 260px; margin: 12px 0; }}
        .charts-row {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }}
        .charts-row-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }}
        
        .formula-box {{ background: rgba(0,0,0,0.3); border-left: 3px solid var(--accent-cyan); padding: 12px; margin: 10px 0; border-radius: 0 8px 8px 0; }}
        .formula-box .formula {{ font-family: 'Consolas', monospace; font-size: 14px; color: var(--accent-cyan); }}
        .formula-box .desc {{ font-size: 11px; color: var(--text-secondary); margin-top: 4px; }}
        
        ul {{ margin: 10px 0; padding-left: 18px; }}
        li {{ margin: 4px 0; color: var(--text-secondary); font-size: 13px; }}
        
        .footer {{ text-align: center; padding: 16px; color: var(--text-secondary); font-size: 11px; }}
        
        @media print {{
            body {{ background: white; color: black; }}
            .download-panel {{ display: none; }}
            .section, .stat-card, .header {{ background: white; border: 1px solid #ddd; }}
        }}
        @media (max-width: 900px) {{
            .charts-row, .charts-row-3, .env-grid {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>🚂 IRIS Comprehensive Inspection Report</h1>
                <p>Indian Railway Intelligent Scanner - v{self.report_version}</p>
            </div>
            <div style="text-align: right;">
                <div class="trip-id">Trip ID: {trip_id}</div>
                <div style="color: var(--text-secondary); font-size: 13px;">{datetime.now().strftime("%d %B %Y, %I:%M %p")}</div>
            </div>
        </div>
        
        <div class="download-panel">
            <button class="btn btn-pdf" onclick="window.print()">📄 Download as PDF</button>
            <button class="btn" style="background: #217346; color: white;" onclick="downloadExcel()">📊 Download Full Excel Report</button>
            <button class="btn" style="background: #d93f87; color: white;" onclick="downloadJPEG()">🖼️ Download Full Report as JPEG</button>
            <span style="margin-left: 12px; color: var(--text-secondary); font-size: 12px;">Report includes: RDSO compliance, MMD/SOD analysis, DPCM curves, chainage mapping, Rail Profile</span>
        </div>
        
        <!-- Mobile QR Code Section -->
        <div class="section" style="display: flex; align-items: center; gap: 20px; background: linear-gradient(135deg, #1a365d 0%, #0d1117 100%);">
            <div style="background: white; padding: 10px; border-radius: 8px;">
                <div id="qrcode"></div>
            </div>
            <div>
                <h2 style="border: none; margin-bottom: 5px;">📱 Instant Mobile Access</h2>
                <p style="color: var(--text-secondary); font-size: 14px; margin-bottom: 10px;">
                    Scan this QR code to view and download the report on your mobile device.<br>
                    <span style="color: var(--accent-green); font-size: 12px;">Ensure your mobile is connected to the same WiFi network.</span>
                </p>
                <a href="{report_url}" target="_blank" style="color: var(--accent-cyan); font-size: 12px; text-decoration: none;">{report_url}</a>
            </div>
        </div>

        
        <!-- Environment Conditions -->
        <div class="section">
            <h2>🌡️ Environment Conditions During Inspection</h2>
            <div class="env-grid">
                <div class="env-item"><div class="icon">🌡️</div><div class="label">Temperature</div><div class="value">{temperature:.1f}°C</div></div>
                <div class="env-item"><div class="icon">💧</div><div class="label">Humidity</div><div class="value">{humidity:.0f}%</div></div>
                <div class="env-item"><div class="icon">☁️</div><div class="label">Weather</div><div class="value">{weather}</div></div>
                <div class="env-item"><div class="icon">📊</div><div class="label">Noise Factor</div><div class="value">{"HIGH" if humidity > 70 else "NORMAL"}</div></div>
            </div>
            <p style="margin-top: 12px; font-size: 12px; color: var(--text-secondary);">
                Environmental conditions affect sensor accuracy. LiDAR noise model: <code>σ = σ_base × (1 + α × V + β × H)</code> where H is humidity factor.
            </p>
        </div>
        
        <!-- Overall Track Condition -->
        <div class="section">
            <h2>📊 Overall Track Condition Assessment</h2>
            <div class="grade-card">
                <div class="grade-badge" style="background: {track_condition['grade_color']}20; color: {track_condition['grade_color']}; border: 3px solid {track_condition['grade_color']};">
                    {track_condition['grade']}
                </div>
                <div class="grade-info">
                    <h3 style="color: {track_condition['grade_color']};">Track Grade: {track_condition['grade_text']}</h3>
                    <p style="font-size: 12px; color: var(--text-secondary);">Overall Score: {track_condition['score']:.0f}/100</p>
                    <span class="safety-badge" style="background: {track_condition['safety_color']}20; color: {track_condition['safety_color']};">
                        {track_condition['safety']}
                    </span>
                </div>
            </div>
            <h3>🔧 Maintenance Recommendations</h3>
            <ul>{rec_html}</ul>
        </div>
        
        <!-- Trip Summary Stats -->
        <div class="stats-grid">
            <div class="stat-card"><h4>Duration</h4><div class="value">{int(duration//60)}:{int(duration%60):02d}</div><div class="unit">min</div></div>
            <div class="stat-card success"><h4>Distance</h4><div class="value">{distance:.2f}</div><div class="unit">km</div></div>
            <div class="stat-card"><h4>Max Speed</h4><div class="value">{max_speed:.0f}</div><div class="unit">km/h</div></div>
            <div class="stat-card"><h4>Avg Speed</h4><div class="value">{avg_speed:.0f}</div><div class="unit">km/h</div></div>
            <div class="stat-card {"warning" if anomaly_count > 0 else "success"}"><h4>Anomalies</h4><div class="value">{anomaly_count}</div><div class="unit">detected</div></div>
            <div class="stat-card"><h4>Max Vibration</h4><div class="value">{max_vib:.3f}</div><div class="unit">g</div></div>
            <div class="stat-card"><h4>LiDAR Noise</h4><div class="value">{max_noise:.0f}</div><div class="unit">mm</div></div>
            <div class="stat-card success"><h4>Energy</h4><div class="value">{energy:.1f}</div><div class="unit">kWh</div></div>
        </div>
        
        <!-- Anomaly Type Distribution Pie Chart -->
        <div class="section">
            <h2>🥧 Anomaly Type Distribution & Frequency</h2>
            <div class="charts-row">
                <div>
                    <h3>Distribution by Type</h3>
                    <div class="chart-container" style="height: 300px;"><canvas id="anomalyPieChart"></canvas></div>
                </div>
                <div>
                    <h3>Frequency Analysis</h3>
                    <table>
                        <thead><tr><th>Anomaly Type</th><th>Count</th><th>Percentage</th></tr></thead>
                        <tbody>
                            {''.join(f'<tr><td>{k}</td><td>{v}</td><td>{v/anomaly_count*100:.0f}%</td></tr>' for k, v in anomaly_counts.items()) if anomaly_counts else '<tr><td colspan="3" style="text-align:center; color: var(--accent-green);">✓ No anomalies detected</td></tr>'}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
        
        <!-- RDSO Compliance Table -->
        <div class="section">
            <h2>📋 RDSO Specification Compliance</h2>
            <table>
                <thead><tr><th>Parameter</th><th>Preferable</th><th>Max Limit</th><th>Max Measured</th><th>Avg Measured</th><th>Status</th></tr></thead>
                <tbody>
                    <tr>
                        <td><strong>Vertical Acceleration</strong></td>
                        <td>{RDSO_LIMITS['vertical_accel_preferable_g']} g</td>
                        <td>{RDSO_LIMITS['vertical_accel_max_g']} g</td>
                        <td>{max_vert:.4f} g</td>
                        <td>{avg_vert:.4f} g</td>
                        <td><span class="badge {vert_class}">{vert_status}</span></td>
                    </tr>
                    <tr>
                        <td><strong>Lateral Acceleration</strong></td>
                        <td>{RDSO_LIMITS['lateral_accel_preferable_g']} g</td>
                        <td>{RDSO_LIMITS['lateral_accel_max_g']} g</td>
                        <td>{max_lat:.4f} g</td>
                        <td>{avg_lat:.4f} g</td>
                        <td><span class="badge {lat_class}">{lat_status}</span></td>
                    </tr>
                    <tr>
                        <td><strong>Maximum Speed</strong></td>
                        <td>-</td>
                        <td>{RDSO_LIMITS['max_speed_kmh']} km/h</td>
                        <td>{max_speed:.1f} km/h</td>
                        <td>{avg_speed:.1f} km/h</td>
                        <td><span class="badge {speed_class}">{speed_status}</span></td>
                    </tr>
                </tbody>
            </table>
        </div>
        
        <!-- MMD/SOD Analysis -->
        <div class="section">
            <h2>📈 MMD/SOD Statistical Analysis</h2>
            <div class="formula-box">
                <div class="formula">MMD = (1/n) × Σ|x_i - x̄|  |  SOD = √[(1/n) × Σ(x_i - x̄)²]</div>
                <div class="desc">Moving Mean Deviation and Standard Deviation over sliding window (n=10 samples)</div>
            </div>
            <div class="charts-row">
                <div><h3>Vertical Accel MMD/SOD</h3><div class="chart-container"><canvas id="mmdSodChart"></canvas></div></div>
                <div><h3>Statistics Summary</h3>
                    <table>
                        <tr><td>Mean Vertical Accel</td><td><strong>{mmd_sod_vert['mean']:.4f} g</strong></td></tr>
                        <tr><td>Std Dev Vertical</td><td><strong>{mmd_sod_vert['std']:.4f} g</strong></td></tr>
                        <tr><td>Mean Lateral Accel</td><td><strong>{mmd_sod_lat['mean']:.4f} g</strong></td></tr>
                        <tr><td>Std Dev Lateral</td><td><strong>{mmd_sod_lat['std']:.4f} g</strong></td></tr>
                    </table>
                </div>
            </div>
        </div>
        
        <!-- Vibration Analysis with Thresholds -->
        <div class="section">
            <h2>📈 Vibration & Acceleration Analysis (Mathematical Model)</h2>
            <div class="formula-box">
                <div class="formula">a_measured = a_track + a_vehicle + n(σ)  where  σ = f(speed, curvature)</div>
                <div class="desc">Acceleration combines track irregularity, vehicle dynamics, and speed-dependent noise</div>
            </div>
            <div class="chart-container" style="height: 320px;"><canvas id="vibrationChart"></canvas></div>
        </div>
        
        <!-- Chainage Mapping -->
        <div class="section">
            <h2>🗺️ Chainage Mapping (Position vs Parameters)</h2>
            <div class="formula-box">
                <div class="formula">Chainage = ∫ v(t) dt  from t₀ to t</div>
                <div class="desc">Track position calculated from integrated speed over time, mapped to GPS coordinates</div>
            </div>
            <div class="chart-container" style="height: 280px;"><canvas id="chainageChart"></canvas></div>
        </div>
        
        </div>
        
        <!-- Rail Profile Measurement System -->
        <div class="section">
            <h2>🛤️ Rail Profile Measurement System</h2>
            <div class="formula-box">
                <div class="formula">Wear_Index = ∫ |Ideal(x) - Measured(x)| dx  |  Rail_Inc = arctan(dy/dx)</div>
                <div class="desc">Laser-based profile extraction with wear analysis (V-WEAR, L-WEAR, H-WEAR)</div>
            </div>
            <div class="charts-row">
                <div style="flex: 2;">
                    <h3>Full Rail Profile (Ideal vs Measured)</h3>
                    <div class="chart-container" style="height: 400px; background: #fff5e6; border-radius: 8px; padding: 10px;">
                        <canvas id="railProfileChart"></canvas>
                    </div>
                </div>
                <div style="flex: 1;">
                    <h3>Wear Metrics</h3>
                    <div class="stat-card" style="margin-bottom: 10px; text-align: left; display: flex; justify-content: space-between; align-items: center;">
                        <div><div class="unit">V-WEAR</div><div class="value" style="font-size: 18px;">{metrics['v_wear']:.2f}</div></div>
                        <div class="badge warning">Moderate</div>
                    </div>
                    <div class="stat-card" style="margin-bottom: 10px; text-align: left; display: flex; justify-content: space-between; align-items: center;">
                        <div><div class="unit">L-WEAR</div><div class="value" style="font-size: 18px;">{metrics['l_wear']:.2f}</div></div>
                        <div class="badge success">Normal</div>
                    </div>
                    <div class="stat-card" style="margin-bottom: 10px; text-align: left; display: flex; justify-content: space-between; align-items: center;">
                        <div><div class="unit">H-WEAR</div><div class="value" style="font-size: 18px;">{metrics['h_wear']:.2f}</div></div>
                        <div class="badge warning">Check</div>
                    </div>
                    <div class="stat-card" style="margin-bottom: 10px; text-align: left; display: flex; justify-content: space-between; align-items: center;">
                        <div><div class="unit">A-WEAR</div><div class="value" style="font-size: 18px;">{metrics['a_wear']:.2f}</div></div>
                        <div class="badge danger">High</div>
                    </div>
                    <div class="stat-card" style="margin-bottom: 10px; text-align: left; display: flex; justify-content: space-between; align-items: center;">
                        <div><div class="unit">RAIL-INC</div><div class="value" style="font-size: 18px;">{metrics['rail_inc']:.2f}</div></div>
                        <div class="badge success">1:20</div>
                    </div>
                </div>
            </div>
        </div>

        <!-- DPCM Compression Curve -->
        <div class="section">
            <h2>📊 DPCM Compression Performance</h2>
            <div class="formula-box">
                <div class="formula">r̂[k] = 2×r[k-1] - r[k-2]  |  e[k] = r[k] - r̂[k]  |  CR = raw_bits / encoded_bits</div>
                <div class="desc">Differential Pulse Code Modulation with 2-tap linear predictor for LiDAR compression</div>
            </div>
            <div class="charts-row">
                <div><h3>Compression Ratio Over Time</h3><div class="chart-container"><canvas id="dpcmChart"></canvas></div></div>
                <div><h3>DPCM Specifications</h3>
                    <table>
                        <tr><td>Quantization Step</td><td><code>20 mm</code></td></tr>
                        <tr><td>Predictor</td><td><code>2-tap linear</code></td></tr>
                        <tr><td>Entropy Coding</td><td><code>Golomb-Rice</code></td></tr>
                        <tr><td>Target Compression</td><td><code>4:1 - 8:1</code></td></tr>
                    </table>
                </div>
            </div>
        </div>
        
        <!-- Model Limitations -->
        <div class="section">
            <h2>⚙️ IRIS Model Specifications & Limitations</h2>
            <table>
                <thead><tr><th>Subsystem</th><th>Mathematical Model</th><th>Description</th></tr></thead>
                <tbody>{model_rows}</tbody>
            </table>
            <h3 style="margin-top: 16px;">Operating Limits</h3>
            <div class="env-grid" style="grid-template-columns: repeat(5, 1fr);">
                <div class="env-item"><div class="label">Max Speed</div><div class="value">200 km/h</div></div>
                <div class="env-item"><div class="label">LiDAR Range</div><div class="value">0.05-50m</div></div>
                <div class="env-item"><div class="label">Accel Range</div><div class="value">±16g</div></div>
                <div class="env-item"><div class="label">Temp Range</div><div class="value">-10 to 60°C</div></div>
                <div class="env-item"><div class="label">Humidity</div><div class="value">0-95% RH</div></div>
            </div>
        </div>
        
        <!-- Detected Anomalies Table -->
        <div class="section">
            <h2>⚠️ Detected Anomalies ({anomaly_count})</h2>
            <table>
                <thead><tr><th>#</th><th>Type</th><th>Chainage</th><th>Severity</th><th>Sensor</th><th>Time</th></tr></thead>
                <tbody>
                    {anomaly_rows if anomaly_rows else '<tr><td colspan="6" style="text-align:center; color: var(--accent-green);">✓ No anomalies detected</td></tr>'}
                </tbody>
            </table>
        </div>
        
        <!-- GPS Data Log -->
        <div class="section">
            <h2>🛰️ GPS-Timestamped Chainage Log</h2>
            <table>
                <thead><tr><th>Time</th><th>Chainage (km)</th><th>Latitude</th><th>Longitude</th><th>Speed (km/h)</th><th>Vibration (g)</th></tr></thead>
                <tbody>
                    {gps_rows if gps_rows else '<tr><td colspan="6" style="text-align:center; color: var(--text-secondary);">GPS log available during trips</td></tr>'}
                </tbody>
            </table>
        </div>
        
        <div class="footer">
            <p>Generated by IRIS Digital Twin v{self.report_version} | Indian Railway Intelligent Scanner</p>
            <p style="margin-top: 4px;">Mathematical models based on RDSO Track Recording Car standards | EN 13848-5/6 compliance</p>
        </div>
    </div>
    
    <script>
        Chart.defaults.color = '#8b949e';
        Chart.defaults.borderColor = '#30363d';
        
        const time = {time_json};
        const pieColors = ['#FF6B6B', '#4DABF7', '#FFD43B', '#69DB7C', '#CC5DE8', '#FFA94D'];
        
        // Anomaly Pie Chart
        const anomalyLabels = {anomaly_labels};
        const anomalyValues = {anomaly_values};
        if (anomalyLabels.length > 0) {{
            new Chart(document.getElementById('anomalyPieChart'), {{
                type: 'doughnut',
                data: {{
                    labels: anomalyLabels,
                    datasets: [{{ data: anomalyValues, backgroundColor: pieColors, borderColor: '#21262d', borderWidth: 2 }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{ position: 'right', labels: {{ padding: 15 }} }}
                    }}
                }}
            }});
        }}
        
        // MMD/SOD Chart
        const mmdData = {mmd_json};
        const sodData = {sod_json};
        new Chart(document.getElementById('mmdSodChart'), {{
            type: 'line',
            data: {{
                labels: mmdData.map((_, i) => i),
                datasets: [
                    {{ label: 'MMD (Mean Deviation)', data: mmdData, borderColor: '#00D4FF', tension: 0.4, fill: false }},
                    {{ label: 'SOD (Std Deviation)', data: sodData, borderColor: '#FF6B6B', tension: 0.4, fill: false }}
                ]
            }},
            options: {{ responsive: true, maintainAspectRatio: false }}
        }});
        
        // Vibration Chart with RDSO thresholds
        new Chart(document.getElementById('vibrationChart'), {{
            type: 'line',
            data: {{
                labels: time,
                datasets: [
                    {{ label: 'Vertical (g)', data: {vib_json}, borderColor: '#FF6B6B', backgroundColor: 'rgba(255,107,107,0.1)', fill: true, tension: 0.4 }},
                    {{ label: 'Lateral (g)', data: {lat_accel_json}, borderColor: '#4DABF7', backgroundColor: 'rgba(77,171,247,0.1)', fill: true, tension: 0.4 }}
                ]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    annotation: {{
                        annotations: {{
                            pref: {{ type: 'line', yMin: 0.30, yMax: 0.30, borderColor: '#ffb300', borderWidth: 2, borderDash: [5,5], label: {{ content: 'Preferable 0.30g', display: true }} }},
                            max: {{ type: 'line', yMin: 0.35, yMax: 0.35, borderColor: '#ff4a4a', borderWidth: 2, label: {{ content: 'Max 0.35g', display: true }} }}
                        }}
                    }}
                }},
                scales: {{ y: {{ min: 0, max: 0.5, title: {{ display: true, text: 'Acceleration (g)' }} }} }}
            }}
        }});
        
        // Chainage Chart
        const chainageKm = {chainage_km};
        const chainageVib = {chainage_vib};
        new Chart(document.getElementById('chainageChart'), {{
            type: 'line',
            data: {{
                labels: chainageKm,
                datasets: [{{ label: 'Vibration vs Chainage', data: chainageVib, borderColor: '#02ff78', backgroundColor: 'rgba(2,255,120,0.1)', fill: true, tension: 0.3 }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{ x: {{ title: {{ display: true, text: 'Chainage (km)' }} }}, y: {{ title: {{ display: true, text: 'Vibration (g)' }} }} }}
            }}
        }});
        
        // DPCM Chart
        new Chart(document.getElementById('dpcmChart'), {{
            type: 'line',
            data: {{
                labels: time,
                datasets: [{{ label: 'Compression Ratio', data: {dpcm_json}, borderColor: '#CC5DE8', backgroundColor: 'rgba(204,93,232,0.1)', fill: true, tension: 0.4 }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{ y: {{ min: 0, max: 10, title: {{ display: true, text: 'Compression Ratio' }} }} }}
            }}
        }});
        
        // Rail Profile Chart
        const idealX = {ideal_x_json};
        const idealY = {ideal_y_json};
        const measX = {meas_x_json};
        const measY = {meas_y_json};
        
        const idealPoints = idealX.map((x, i) => ({{x: x, y: idealY[i]}}));
        const measPoints = measX.map((x, i) => ({{x: x, y: measY[i]}}));
        
        new Chart(document.getElementById('railProfileChart'), {{
            type: 'scatter',
            data: {{
                datasets: [
                    {{
                        label: 'Ideal Rail Profile',
                        data: idealPoints,
                        showLine: true,
                        borderColor: '#00d4ff',
                        backgroundColor: 'rgba(0, 212, 255, 0.2)',
                        borderWidth: 3,
                        pointRadius: 0,
                        fill: true
                    }},
                    {{
                        label: 'Measured Profile',
                        data: measPoints,
                        showLine: true,
                        borderColor: '#800080', // Purple like Fig.6
                        borderWidth: 3,
                        pointRadius: 0
                    }}
                ]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    x: {{
                        type: 'linear',
                        position: 'bottom',
                        title: {{ display: true, text: 'Width (mm)' }},
                        grid: {{ color: '#e0e0e0' }},
                        ticks: {{ color: '#333' }}
                    }},
                    y: {{
                        title: {{ display: true, text: 'Height (mm)' }},
                        grid: {{ color: '#e0e0e0' }},
                        ticks: {{ color: '#333' }}
                    }}
                }},
                plugins: {{
                    legend: {{ labels: {{ color: '#333' }} }},
                    title: {{ display: true, text: 'Fig.6 : Full rail Profile Measurement System', color: '#333', font: {{ size: 16 }} }}
                }}
            }}
        }});
        
        // Download Functions
        function downloadExcel() {{
            // The Excel file is generated alongside the HTML with .xlsx extension
            const filename = "{filename}".replace(".html", ".xlsx");
            // Create a temporary link to trigger download
            // Since we are opening file locally, we assume the file is in the same folder
            // For a real web app, this would be a server endpoint
            window.open(filename, '_blank');
        }}
        
        function downloadJPEG() {{
            const btn = event.target;
            const originalText = btn.innerText;
            btn.innerText = "Capturing...";
            
            html2canvas(document.body, {{
                background: '#0d1117', // Match body background
                scale: 2 // High resolution
            }}).then(canvas => {{
                const link = document.createElement('a');
                link.download = 'IRIS_Full_Report_{trip_id}.jpg';
                link.href = canvas.toDataURL('image/jpeg', 0.9);
                link.click();
                btn.innerText = originalText;
            }});
        }}
        
        // Generate QR Code
        new QRCode(document.getElementById("qrcode"), {{
            text: "{report_url}",
            width: 100,
            height: 100,
            colorDark : "#000000",
            colorLight : "#ffffff",
            correctLevel : QRCode.CorrectLevel.H
        }});

    </script>
</body>
</html>'''
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        
        print(f"Comprehensive HTML report: {filepath}")
        return filepath


if __name__ == "__main__":
    # Test with sample data
    sample_data = {
        "trip_id": "TEST002",
        "duration_s": 600,
        "distance_km": 8.5,
        "max_speed_kmh": 85,
        "avg_speed_kmh": 62,
        "anomaly_count": 4,
        "max_vibration": 0.28,
        "max_lidar_noise": 28,
        "total_energy": 18.5,
        "temperature_c": 32.5,
        "humidity_pct": 65.0,
        "weather": "Partly Cloudy",
        "time_data": list(range(30)),
        "speed_data": [0, 15, 30, 45, 60, 75, 85, 82, 78, 75, 72, 70, 68, 65, 62, 58, 55, 50, 45, 40, 35, 30, 25, 20, 15, 10, 8, 5, 2, 0],
        "accel_data": [2.0, 1.8, 1.5, 1.2, 0.8, 0.3, 0.0, -0.3, -0.5, -0.4, -0.3, -0.3, -0.3, -0.3, -0.4, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5, -0.5],
        "vibration_data": [0.12, 0.15, 0.18, 0.22, 0.25, 0.28, 0.27, 0.25, 0.23, 0.21, 0.20, 0.19, 0.18, 0.17, 0.16, 0.15, 0.14, 0.13, 0.12, 0.11, 0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.03, 0.02, 0.01],
        "vertical_accel_data": [0.12, 0.15, 0.18, 0.22, 0.25, 0.28, 0.27, 0.25, 0.23, 0.21, 0.20, 0.19, 0.18, 0.17, 0.16, 0.15, 0.14, 0.13, 0.12, 0.11, 0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.03, 0.02, 0.01],
        "lateral_accel_data": [0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.17, 0.15, 0.13, 0.11, 0.10, 0.09, 0.08, 0.07, 0.06, 0.06, 0.05, 0.05, 0.04, 0.04, 0.03, 0.03, 0.02, 0.02, 0.02, 0.01, 0.01, 0.01, 0.01, 0.01],
        "lidar_noise_data": [25, 26, 27, 28, 28, 27, 26, 25, 25, 26, 27, 28, 27, 26, 25, 24, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 10],
        "compression_data": [5.2, 5.5, 5.8, 6.2, 6.5, 6.8, 7.0, 6.8, 6.5, 6.2, 6.0, 5.8, 5.6, 5.4, 5.2, 5.0, 4.8, 4.6, 4.4, 4.2, 4.0, 3.8, 3.6, 3.4, 3.2, 3.0, 2.8, 2.6, 2.4, 2.2],
        "anomalies": [
            {"type": "Rail Wear", "position_km": 2.5, "severity": 0.55, "detected_by": "LiDAR", "time": "12:30:15 PM"},
            {"type": "Rail Wear", "position_km": 4.2, "severity": 0.48, "detected_by": "LiDAR", "time": "12:33:20 PM"},
            {"type": "Gauge Drift", "position_km": 5.8, "severity": 0.42, "detected_by": "Camera", "time": "12:35:45 PM"},
            {"type": "Missing Clip", "position_km": 7.1, "severity": 0.65, "detected_by": "Camera", "time": "12:38:10 PM"},
        ],
        "gps_log": [
            {"timestamp": "12:28:00", "lat": 28.6139, "lon": 77.2090, "speed_kmh": 0, "vibration_g": 0.05, "position_km": 0.0},
            {"timestamp": "12:29:00", "lat": 28.6152, "lon": 77.2102, "speed_kmh": 55, "vibration_g": 0.22, "position_km": 1.2},
            {"timestamp": "12:30:00", "lat": 28.6168, "lon": 77.2118, "speed_kmh": 80, "vibration_g": 0.28, "position_km": 2.8},
            {"timestamp": "12:31:00", "lat": 28.6185, "lon": 77.2135, "speed_kmh": 75, "vibration_g": 0.23, "position_km": 4.5},
            {"timestamp": "12:32:00", "lat": 28.6200, "lon": 77.2150, "speed_kmh": 65, "vibration_g": 0.18, "position_km": 6.0},
        ]
    }
    
    generator = TripReportGenerator()
    generator.generate_report(sample_data, auto_open=True)
    
    print("Report generated. Server running (if auto_open=True). Press Enter to exit.")
    try:
        input()
    except EOFError:
        pass
