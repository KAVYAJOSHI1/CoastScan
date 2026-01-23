# CoastScan 🌊
### Coastal Sediment Analysis & Telemetry System

**CoastScan** is an end-to-end IoT and AI-driven platform designed for the automated analysis of beach sediment. By combining computer vision with environmental telemetry, it provides real-time insights into grain size distribution (PSD) and coastal conditions.



[Image of grain size distribution curve]


---

## ## Core Features

* **Automated Granulometry:** Uses OpenCV and Watershed segmentation to isolate grains and calculate $D_{10}$, $D_{30}$, $D_{50}$, and $D_{60}$ metrics.
* **Wentworth Classification:** Automatically classifies sediment into Gravel, Coarse Sand, Medium Sand, or Fine Sand.
* **Multi-Sensor Fusion:** Integrates Lidar (depth), Temperature, and Tilt telemetry for environmental context.
* **Geospatial Mapping:** Real-time plotting of samples on a satellite-view dashboard with interactive clustering.
* **Cloud Architecture:** Scalable backend using **Django**, **AWS RDS (PostgreSQL)**, and **AWS S3** for image storage.

---

## ## Technical Architecture

### Backend (Django & OpenCV)
The backend processes raw image data through a sophisticated computer vision pipeline:
1.  **Preprocessing:** Grayscale conversion and Adaptive Gaussian Thresholding.
2.  **Segmentation:** Distance Transform combined with Watershed algorithm to separate touching grains.
3.  **Measurement:** Calculating Equivalent Circular Diameter (ECD) for every detected particle.
4.  **Distribution:** Computing the area-weighted cumulative distribution to find percentile diameters.



### Frontend (HTML5/Chart.js/Leaflet)
* **Interactive Mapping:** Leaflet.js with Esri Satellite imagery.
* **Data Visualization:** Semi-logarithmic Chart.js plots for the Grain Size Distribution curve.
* **Real-time Sync:** Auto-polling mechanism to fetch latest scans via AJAX.

---

## ## Project Structure

```text
CoastScan/
├── config/                 # Django settings & S3/RDS configuration
├── sand_api/               
│   ├── models.py           # Database schema (SandSample)
│   ├── views.py            # Core logic (OpenCV + PSD Analysis)
│   └── urls.py             # API Endpoint definitions
├── manage.py               # Django CLI
└── dashboard/              # Central Command Web UI
