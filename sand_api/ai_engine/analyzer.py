import cv2
import numpy as np
import traceback
import requests

from .core_gsd import compute_grain_metrics
from .fusion_logic import fuse_sensor_data
from .colorimetry import estimate_minerals


def run_analysis_pipeline(image_url, sensor_packet):
    try:
        # ----------------------------------------------------
        # 1. Load image
        # ----------------------------------------------------
        try:
            resp = requests.get(image_url)
            with open("/tmp/sand.jpg", "wb") as f:
                f.write(resp.content)
            image = cv2.imread("/tmp/sand.jpg")
        except Exception:
            return {"error": "Could not load image"}

        if image is None:
            return {"error": "Image load failed"}

        # ----------------------------------------------------
        # 2. Grain size metrics (GSD)
        # ----------------------------------------------------
        gsd = compute_grain_metrics(image)
        d_range = gsd.get("d_range_metrics", {})
        full_metrics = gsd.get("full_metrics", [])

        # ----------------------------------------------------
        # 3. Sensor Fusion
        # ----------------------------------------------------
        fusion = fuse_sensor_data(sensor_packet, d_range)

        # ----------------------------------------------------
        # 4. Mineral composition
        # ----------------------------------------------------
        minerals = estimate_minerals(image)

        # ----------------------------------------------------
        # 5. Erosion Risk (simple rule-based logic)
        # ----------------------------------------------------
        d50 = d_range.get("D50", 0)

        if d50 < 0.2:
            erosion = "Severe"
        elif d50 < 0.5:
            erosion = "High"
        elif d50 < 1.0:
            erosion = "Moderate"
        else:
            erosion = "Low"

        # ----------------------------------------------------
        # 6. Final Output
        # ----------------------------------------------------
        return {
            "d50_corrected": fusion.get("d50_corrected"),
            "d_range_metrics": d_range,
            "full_metrics": full_metrics,

            "sand_type": fusion.get("sand_type", "Unknown"),
            "erosion_risk": erosion,
            "fineness_modulus": gsd.get("fineness_modulus"),
            "confidence_score": fusion.get("confidence", 1.0),

            # Sensor Outputs
            "lidar_distance_mm": fusion.get("lidar_distance_mm"),
            "environment_temp_C": fusion.get("environment_temp_C"),
            "moisture_pct": fusion.get("moisture_pct"),
            "gps_latitude": fusion.get("gps_lat"),
            "gps_longitude": fusion.get("gps_lng"),

            # Minerals
            "mineral_composition": minerals,

            # Alerts
            "quality_flags": fusion.get("quality_flags", [])
        }

    except Exception as e:
        return {"error": str(e), "trace": traceback.format_exc()}
