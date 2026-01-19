# sand_api/ai_engine/shoreline_change.py

import math
from sand_api.models import ShorelineReading


# -----------------------------------------------------
# Haversine Distance (meters)
# -----------------------------------------------------
def haversine(lat1, lon1, lat2, lon2):
    R = 6371000  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# -----------------------------------------------------
# MAIN SHORELINE CHANGE FUNCTION
# -----------------------------------------------------
def compute_shoreline_change(device_id="pi-001"):
    """
    Compares the last two shoreline points for the same device.
    Returns:
        - distance shifted
        - time difference
        - direction of shoreline movement
        - erosion/accretion prediction
    """

    # Fetch latest 2 shoreline readings
    readings = (
        ShorelineReading.objects
        .filter(device_id=device_id)
        .order_by("-created_at")[:2]
    )

    if len(readings) < 2:
        return {"error": "Not enough shoreline data for prediction"}

    latest = readings[0]
    previous = readings[1]

    # ----------------------------------------------
    # TIME DIFFERENCE
    # ----------------------------------------------
    time_diff_sec = (latest.created_at - previous.created_at).total_seconds()
    time_diff_min = time_diff_sec / 60.0

    if time_diff_min > 180:  # 3 hours = too far apart
        return {"error": "Shoreline readings too far apart in time"}

    # ----------------------------------------------
    # DISTANCE SHIFT (meters)
    # ----------------------------------------------
    dist_m = haversine(previous.latitude, previous.longitude,
                       latest.latitude, latest.longitude)

    # ----------------------------------------------
    # DIRECTION & PREDICTION
    # Using latitude change as a simple shoreline movement indicator
    # ----------------------------------------------
    if dist_m < 1.0:
        direction = "stable"
        prediction = "Shoreline stable"
    else:
        if latest.latitude < previous.latitude:
            direction = "inland"
            prediction = "Erosion likely"
        else:
            direction = "seaward"
            prediction = "Accretion (sand build-up)"

    # ----------------------------------------------
    # BUILD RESPONSE
    # ----------------------------------------------
    return {
        "status": "success",
        "device_id": device_id,

        "previous_point": {
            "lat": previous.latitude,
            "lng": previous.longitude,
            "moisture": previous.moisture_pct,
            "time": previous.created_at.isoformat()
        },

        "current_point": {
            "lat": latest.latitude,
            "lng": latest.longitude,
            "moisture": latest.moisture_pct,
            "time": latest.created_at.isoformat()
        },

        "time_difference_minutes": round(time_diff_min, 2),
        "distance_shift_m": round(dist_m, 3),
        "shift_direction": direction,
        "shoreline_prediction": prediction
    }
