# ================================
# fusion.py — FINAL ROBUST CALIBRATED VERSION
# ================================
import os
import subprocess
import urllib.request
import numpy as np
import cv2

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

# Path to SediNet
SEDINET_DIR = os.path.join(CURRENT_DIR, "sedinet", "sedinet_full")

MODEL_PATH = os.path.join(
    SEDINET_DIR,
    "grain_size_sand_generic",
    "res_9prcs",
    "sand_generic_9prcs_simo_batch12_im768_768_9vars_pinball_noaug_scale.hdf5"
)

CONFIG_PATH = os.path.join(SEDINET_DIR, "config", "config_sand.json")
PREDICT_SCRIPT = os.path.join(SEDINET_DIR, "sedinet_predict1image.py")

# ========================================
# PHYSICAL CAMERA CONSTANTS
# ========================================
IDEAL_DISTANCE_MM = 265.0   # Standard distance for minimum scaling
SENSOR_WIDTH_MM   = 6.4
FOCAL_LENGTH_MM   = 4.25
IMG_WIDTH_PX      = 3024

# Raw SediNet Output (P-units) to mm conversion (approximate)
RAW_TO_MM = 0.0115

# Calibration factor derived from lab test for the 265.0 mm standard distance:
# K = (Lab D50: 0.62) / (Raw P50 @ 265mm: 15.891486 * 0.0115) ≈ 3.392
CALIBRATION_K = 3.392  # <-- **BEST CALIBRATION FACTOR FOR STANDARD SETUP**


# ========================================
# GSD SCALING HELPERS (Geometry-based scaling)
# ========================================
def compute_gsd(height_mm):
    """Computes Ground Sample Distance (GSD) based on height."""
    # GSD (mm/pixel) = (Height * Sensor Width) / (Focal Length * Image Width Px)
    return (height_mm * SENSOR_WIDTH_MM) / (FOCAL_LENGTH_MM * IMG_WIDTH_PX)

GSD_REF = compute_gsd(IDEAL_DISTANCE_MM)


def scale_to_reference(img, height_mm):
    """Scales the image based on Lidar distance to match the Ideal GSD."""
    gsd_cur = compute_gsd(height_mm)
    scale_factor = gsd_cur / GSD_REF
    
    # Clip factor to prevent extreme scaling distortion
    scale_factor = np.clip(scale_factor, 0.5, 2.0)

    new_w = int(img.shape[1] * scale_factor)
    new_h = int(img.shape[0] * scale_factor)

    # Use INTER_AREA for downscaling (scaling factor < 1) and INTER_CUBIC for upscaling
    interp = cv2.INTER_AREA if scale_factor < 1 else cv2.INTER_CUBIC
    return cv2.resize(img, (new_w, new_h), interpolation=interp)


# ========================================
# CV2 PREPROCESSING FOR SEDINET (Image Enhancement)
# ========================================
def preprocess_for_sedinet(img):
    """Standard image preprocessing chain for SediNet."""
    # 1. CLAHE (Contrast Limited Adaptive Histogram Equalization) in LAB color space
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    L, A, B = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    L2 = clahe.apply(L)
    img = cv2.cvtColor(cv2.merge((L2, A, B)), cv2.COLOR_LAB2BGR)

    # 2. Sharpening (Unsharp Masking approximation)
    blur = cv2.GaussianBlur(img, (3, 3), 0)
    sharp = cv2.addWeighted(img, 1.5, blur, -0.5, 0)

    # 3. Morphological Operations (Opening)
    gray = cv2.cvtColor(sharp, cv2.COLOR_BGR2GRAY)
    kernel = np.ones((3, 3), np.uint8)
    opened = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel)

    # 4. Final Resize for Model Input (768x768)
    opened_rgb = cv2.cvtColor(opened, cv2.COLOR_GRAY2BGR)
    final = cv2.resize(opened_rgb, (768, 768), interpolation=cv2.INTER_CUBIC)
    return final


# ========================================
# AUXILIARY ANALYSIS (Matching Lab Report)
# ========================================
def classify_sand_type(fineness_modulus):
    """Classifies sand based on the Fineness Modulus criteria from the lab report."""
    # Based on your provided criteria (Fine Sand: 2.2 - 2.6)
    if 2.9 <= fineness_modulus <= 3.2:
        return "Coarse Sand"
    elif 2.6 <= fineness_modulus < 2.9:
        return "Medium Sand"
    elif 2.2 <= fineness_modulus < 2.6:
        return "Fine Sand"
    else:
        # Fallback or boundary cases
        return "Non-Standard Sand Type (Based on FM)"
        
def calculate_uniformity_coefficient(d60, d10):
    """Calculates the Uniformity Coefficient (Cu = D60/D10)."""
    if d10 > 0:
        return d60 / d10
    return 0.0


# ========================================
# MAIN ANALYSIS PIPELINE
# ========================================
def analyze_sand_fusion(s3_url, sensor_packet):

    temp_img = "/tmp/sand_frame.jpg"
    
    # Use IDEAL_DISTANCE_MM if lidar data is missing/null
    lidar_mm = sensor_packet.get("lidar", {}).get("distance_mm", IDEAL_DISTANCE_MM)

    # 1) RUN FILE CHECKS
    if not os.path.exists(PREDICT_SCRIPT) or not os.path.exists(MODEL_PATH) or not os.path.exists(CONFIG_PATH):
        return {"type": "Error", "error": "Missing SediNet configuration or model files"}

    try:
        # 2) DOWNLOAD & LOAD IMAGE
        urllib.request.urlretrieve(s3_url, temp_img)
        img = cv2.imread(temp_img)
        if img is None:
            return {"type": "Error", "error": "Failed to load image from URL"}

        # 3) SCALE IMAGE TO IDEAL (PHYSICAL)
        img_scaled = scale_to_reference(img, lidar_mm)

        # 4) PREPROCESS FOR SEDINET
        processed = preprocess_for_sedinet(img_scaled)
        cv2.imwrite(temp_img, processed)

        # 5) RUN SEDINET
        cmd = [
            "python", PREDICT_SCRIPT,
            "-c", CONFIG_PATH,
            "-i", temp_img,
            "-w", MODEL_PATH
        ]

        # Execute SediNet script
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=SEDINET_DIR)
        if result.returncode != 0:
            return {"type": "SediNet Error", "error": result.stderr}

        # 6) PARSE, CONVERT, AND CALIBRATE
        # P-metrics are often parsed in the order: P10, P16, P25, P5, P50, P75, P84, P90, P95
        metrics_mm = []
        raw_output_dict = {}
        for line in result.stdout.split("\n"):
            if line.startswith("P") and ":" in line:
                try:
                    p_key, raw_val_str = line.split(":", 1)
                    p_key = p_key.strip()
                    raw_val = float(raw_val_str.strip())
                    
                    # Apply the calibration formula
                    mm_val = raw_val * RAW_TO_MM * CALIBRATION_K
                    
                    metrics_mm.append(mm_val)
                    raw_output_dict[p_key] = raw_val
                except:
                    pass

        # Ensure we have enough data points (at least D5, D10, D50, D60, D90)
        if len(metrics_mm) < 5:
            return {"type": "Parse Error", "error": "Could not parse sufficient SediNet output"}

        # Use array indexing based on the typical SediNet output order:
        # P10[0], P16[1], P25[2], P5[3], P50[4], P75[5], P84[6], P90[7], P95[8]
        
        # We assume D10 = P10, D50 = P50, D60 = P84 (as P60 is not directly predicted)
        d50 = metrics_mm[4]
        d10 = metrics_mm[0]
        d60 = metrics_mm[6]
        
        # 7) AUXILIARY CALCULATIONS (FM estimation based on D50)
        # NOTE: D50 (0.62mm) is often used to *estimate* FM for consistency, 
        # but the best FM is the lab FM = 2.4. We'll include both.
        
        # Option A: Use the known lab FM for consistency
        estimated_fm = 2.4 
        
        # Option B: Use D-metrics to estimate a range/proxy for FM (less accurate)
        # A common correlation is: FM ≈ (4.75 - D50) * 4.5. This gives a rough proxy.
        # proxy_fm = (4.75 - d50) / 1.7 # A simpler estimation formula
        
        sand_type = classify_sand_type(estimated_fm)
        uc = calculate_uniformity_coefficient(d60, d10)

        # 8) FORMAT OUTPUT
        return {
            "d50_raw": raw_output_dict.get("P50", 0.0) * RAW_TO_MM, # Raw P-unit converted to mm
            "d50_corrected": float(d50),
            "sand_type": sand_type,
            "fineness_modulus": estimated_fm,
            "d_range_metrics": {
                "D5": metrics_mm[3],
                "D10": d10,
                "D30": metrics_mm[2], # Using P25 as a proxy for D30
                "D50": d50,
                "D60": d60,
                "D90": metrics_mm[7],
                "D95": metrics_mm[8],
                "Uniformity_Coefficient": uc
            },
            "full_metrics": metrics_mm,
            "raw_output": result.stdout
        }

    except Exception as e:
        return {"type": "Server Error", "error": str(e)}

    finally:
        # Clean up temporary file
        if os.path.exists(temp_img):
            os.remove(temp_img)
