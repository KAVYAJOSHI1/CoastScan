# sand_api/ai_engine/metadata_proc.py

import math
from sand_api.models import ShorelineReading

# Thresholds for shoreline detection
MOISTURE_THRESHOLD = 15.0          # Moisture must exceed this
MIN_MOVEMENT_METERS = 3.0          # Must move at least 3 meters
MIN_MOISTURE_INCREASE = 2.0        # Moisture must increase by at least 2%


# ----------------------------------------------------------
# Haversine Distance Calculator (meters)
# ----------------------------------------------------------
def haversine(lat1, lon1, lat2, lon2):
    R = 6371000  # Earth radius in meters

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ----------------------------------------------------------
# Main Sensor Metadata Processor (with shoreline detection)
# ----------------------------------------------------------
def process_sensor_metadata(sensor_packet):
    """
    Advanced shoreline detection:
    - Moisture must be > threshold
    - Moisture must be rising
    - Device must be moving (GPS change > 3m)
    Prevents false positives like mud, puddles, rain, etc.
    """

    moisture = sensor_packet.get("soil", {}).get("moisture_pct", 0.0)
    gps = sensor_packet.get("gps", {})
    lat = gps.get("latitude")
    lon = gps.get("longitude")

    log_status = "NoLog_Default"

    # ---------------------------------------------------------------------
    # 1. Fetch last shoreline reading (if any)
    # ---------------------------------------------------------------------
    prev = ShorelineReading.objects.order_by("-created_at").first()

    # ---------------------------------------------------------------------
    # FIRST EVER SHORELINE POINT (no previous record)
    # ---------------------------------------------------------------------
    if prev is None:
        if moisture > MOISTURE_THRESHOLD:
            ShorelineReading.objects.create(
                device_id=sensor_packet.get("device_id", "unknown"),
                latitude=lat,
                longitude=lon,
                moisture_pct=moisture
            )
            log_status = "ShorelineLogged_FirstPoint"
        else:
            log_status = "NoLog_FirstPointLowMoisture"

        return {
            "lidar_distance_mm": sensor_packet.get("lidar", {}).get("distance_mm", 265.0),
            "environment_temp_C": sensor_packet.get("environment", {}).get("temperature_C", 25.0),
            "moisture_pct": moisture,
            "gps_latitude": lat,
            "gps_longitude": lon,
            "shoreline_log_status": log_status
        }

    # ---------------------------------------------------------------------
    # 2. RULE 1: Moisture must exceed threshold
    # ---------------------------------------------------------------------
    if moisture <= MOISTURE_THRESHOLD:
        return {
            "lidar_distance_mm": sensor_packet.get("lidar", {}).get("distance_mm", 265.0),
            "environment_temp_C": sensor_packet.get("environment", {}).get("temperature_C", 25.0),
            "moisture_pct": moisture,
            "gps_latitude": lat,
            "gps_longitude": lon,
            "shoreline_log_status": "NoLog_LowMoisture"
        }

    # ---------------------------------------------------------------------
    # 3. RULE 2: Moisture must be increasing meaningfully
    # ---------------------------------------------------------------------
    if moisture <= prev.moisture_pct + MIN_MOISTURE_INCREASE:
        return {
            "lidar_distance_mm": sensor_packet.get("lidar", {}).get("distance_mm", 265.0),
            "environment_temp_C": sensor_packet.get("environment", {}).get("temperature_C", 25.0),
            "moisture_pct": moisture,
            "gps_latitude": lat,
            "gps_longitude": lon,
            "shoreline_log_status": "NoLog_MoistureNotIncreasing"
        }

    # ---------------------------------------------------------------------
    # 4. RULE 3: Device must move > 3 meters since last shoreline point
    # ---------------------------------------------------------------------
    if lat is not None and lon is not None:
        dist = haversine(prev.latitude, prev.longitude, lat, lon)

        if dist < MIN_MOVEMENT_METERS:
            return {
                "lidar_distance_mm": sensor_packet.get("lidar", {}).get("distance_mm", 265.0),
                "environment_temp_C": sensor_packet.get("environment", {}).get("temperature_C", 25.0),
                "moisture_pct": moisture,
                "gps_latitude": lat,
                "gps_longitude": lon,
                "shoreline_log_status": f"NoLog_NotEnoughMovement ({dist:.2f}m)"
            }

    # ---------------------------------------------------------------------
    # 5. ALL RULES PASSED → LOG SHORELINE POINT
    # ---------------------------------------------------------------------
    ShorelineReading.objects.create(
        device_id=sensor_packet.get("device_id", "unknown"),
        latitude=lat,
        longitude=lon,
        moisture_pct=moisture
    )

    log_status = "ShorelineLogged"

    # ---------------------------------------------------------------------
    # 6. Return structured sensor metadata
    # ---------------------------------------------------------------------
    return {
        "lidar_distance_mm": sensor_packet.get("lidar", {}).get("distance_mm", 265.0),
        "environment_temp_C": sensor_packet.get("environment", {}).get("temperature_C", 25.0),
        "moisture_pct": moisture,
        "gps_latitude": lat,
        "gps_longitude": lon,
        "shoreline_log_status": log_status
    }
