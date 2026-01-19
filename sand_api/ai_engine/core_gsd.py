import cv2
import numpy as np

# ============================================================
# Compute Grain Metrics (GSD) - FINAL VERSION
# ============================================================
def compute_grain_metrics(image):
    """
    Extract grain diameters using:
    - OTSU thresholding
    - Contour extraction
    - Min enclosing circle for diameter estimation
    """

    # Convert to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # ---------- OTSU segmentation ----------
    _, binary = cv2.threshold(
        gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )

    # ---------- Extract particle contours ----------
    contours, _ = cv2.findContours(
        binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    diameters = []

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 12:  # ignore tiny noise
            continue

        (_, _), radius = cv2.minEnclosingCircle(cnt)

        # Calibration → convert pixels to mm
        diameter_mm = radius * 0.05  # adjust when real calibration known
        diameters.append(diameter_mm)

    if len(diameters) == 0:
        return {
            "d_range_metrics": {},
            "full_metrics": [],
            "fineness_modulus": None
        }

    diameters = np.array(sorted(diameters))

    # Percentiles
    D5 = float(np.percentile(diameters, 5))
    D10 = float(np.percentile(diameters, 10))
    D50 = float(np.percentile(diameters, 50))
    D60 = float(np.percentile(diameters, 60))
    D90 = float(np.percentile(diameters, 90))
    D95 = float(np.percentile(diameters, 95))

    Cu = (D60 / D10) if D10 > 0 else None

    # Full metrics list
    full_metrics = [
        float(D10),
        float(np.percentile(diameters, 25)),
        float(D50),
        float(np.percentile(diameters, 75)),
        float(D90),
    ]

    return {
        "d_range_metrics": {
            "D5": D5,
            "D10": D10,
            "D50": D50,
            "D60": D60,
            "D90": D90,
            "D95": D95,
            "Uniformity_Coefficient": Cu
        },
        "full_metrics": full_metrics,
        "fineness_modulus": round((D10 + D50 + D90) / 3, 2)
    }
