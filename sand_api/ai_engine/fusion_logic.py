def fuse_sensor_data(packet, d_range):
    gps = packet.get("gps", {})
    env = packet.get("environment", {})
    soil = packet.get("soil", {})
    lidar = packet.get("lidar", {})

    d50 = d_range.get("D50", 0)

    # Simple calibration
    if lidar.get("distance_mm"):
        d50_corrected = d50 * (1 + (lidar["distance_mm"] - 250) * 0.0005)
    else:
        d50_corrected = d50

    # Sand type rule
    if d50 < 0.25:
        sand_type = "Very Fine Sand"
    elif d50 < 0.5:
        sand_type = "Fine Sand"
    elif d50 < 1.0:
        sand_type = "Medium Sand"
    else:
        sand_type = "Coarse Sand"

    return {
        "d50_corrected": d50_corrected,
        "sand_type": sand_type,
        "environment_temp_C": env.get("temperature_C"),
        "moisture_pct": soil.get("moisture_pct"),
        "lidar_distance_mm": lidar.get("distance_mm"),
        "gps_lat": gps.get("latitude"),
        "gps_lng": gps.get("longitude"),
        "quality_flags": []
    }
