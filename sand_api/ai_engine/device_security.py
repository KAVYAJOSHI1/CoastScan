# ai_engine/device_security.py

import math
from sand_api.models import SandSample

SAFE_RADIUS_M = 2000  # 2 km allowed radius


def haversine(lat1, lon1, lat2, lon2):
    R = 6371000  # meters
    from math import radians, sin, cos, atan2, sqrt

    phi1, phi2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlam = radians(lon2 - lon1)

    a = sin(dphi/2)**2 + cos(phi1)*cos(phi2)*sin(dlam/2)**2
    return 2 * R * atan2(sqrt(a), sqrt(1 - a))


def check_device_movement(device_id, curr_lat, curr_lng):
    """
    Returns alarm if device moved outside safe radius.
    """

    # Fetch latest stored GPS for this device
    latest = (
        SandSample.objects.filter(device_id=device_id)
        .exclude(location_lat=None)
        .exclude(location_lng=None)
        .order_by("-created_at")
        .first()
    )

    if not latest:
        return {
            "theft_alert": False,
            "alert_message": "No previous GPS found, cannot calculate movement."
        }

    prev_lat = latest.location_lat
    prev_lng = latest.location_lng

    # Calculate shift
    dist_m = haversine(prev_lat, prev_lng, curr_lat, curr_lng)

    if dist_m > SAFE_RADIUS_M:
        return {
            "theft_alert": True,
            "distance_moved_m": round(dist_m, 2),
            "alert_message": "Device moved outside safe 2 km radius!"
        }

    return {
        "theft_alert": False,
        "distance_moved_m": round(dist_m, 2),
        "alert_message": "Movement normal within safe range."
    }

