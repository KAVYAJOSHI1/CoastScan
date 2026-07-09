# CoastScan

An automated coastal sediment analysis backend that computes grain-size distribution from a photo of a beach sample using computer vision.

![Django](https://img.shields.io/badge/Django-backend-092E20?logo=django)
![OpenCV](https://img.shields.io/badge/OpenCV-image%20processing-5C3EE8?logo=opencv&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-AWS%20RDS-336791?logo=postgresql&logoColor=white)
![AWS S3](https://img.shields.io/badge/AWS%20S3-image%20storage-569A31?logo=amazonaws&logoColor=white)

## Table of Contents

- [Overview](#overview)
- [Problem Statement](#problem-statement)
- [Solution](#solution)
- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [System Workflow](#system-workflow)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running Locally](#running-locally)
- [API Documentation](#api-documentation)
- [Author](#author)

## Overview

CoastScan is a Django backend that takes a photo of sand or sediment, segments individual grains with OpenCV, and computes standard particle-size distribution metrics (D10/D30/D50/D60) plus a Wentworth sediment classification. This repository is backend-only: there is no bundled frontend or dashboard.

## Problem Statement

Grain-size distribution is normally measured with sieve analysis or lab equipment, which is slow and impractical for frequent field sampling. A field worker needs a way to get a sediment classification and particle-size breakdown from nothing more than a photo taken on-site.

## Solution

An uploaded image is thresholded, cleaned up morphologically, and segmented with a distance-transform + watershed pipeline so touching grains are separated into individual regions. Each region's area is converted to an equivalent circular diameter, and the area-weighted cumulative distribution across all grains gives the D10/D30/D50/D60 percentiles and the dominant Wentworth size class. Every sample is stored with its image (on S3), computed metrics, GPS coordinates, and telemetry fields, and the last 10 samples can be fetched back as JSON.

## Features

| Area | Capability |
|---|---|
| Grain Segmentation | Adaptive thresholding + distance-transform/watershed segmentation to isolate individual grains from a photo |
| Particle-Size Distribution | Area-weighted cumulative distribution to compute D10, D30, D50, D60 |
| Wentworth Classification | Classifies the dominant fraction as Gravel, Coarse/Medium/Fine Sand based on the D-value curve |
| Geotagging | Stores latitude/longitude and arbitrary capture metadata alongside each sample |
| Sample History | Returns the 10 most recent samples with their metrics and sensor fields |
| Cloud Storage | Sample images are uploaded to AWS S3; records live in an AWS RDS PostgreSQL database |

Telemetry fields (`lidar_distance_mm`, `environment_temp_c`, `tilt_degree`) are stored on every sample, but in the current build these come from placeholder generators (`get_lidar`/`get_temp_c`/`get_tilt_deg` in `sand_api/views.py`) rather than a connected sensor, pending real hardware integration.

## Architecture

```mermaid
flowchart LR
    Client["Image capture client\n(not included in this repo)"]

    subgraph Django["Django backend"]
        URLS["config/urls.py\n/sand/analyze/"]
        VIEW["sand_api/views.py\npredict_sand()"]
        CV["get_psd_analysis()\nOpenCV + scikit-image + scipy"]
        MODEL["SandSample model"]
    end

    S3[("AWS S3\nsample images")]
    RDS[("AWS RDS\nPostgreSQL")]

    Client -- "POST image + metadata" --> URLS
    URLS --> VIEW
    VIEW --> CV
    CV --> VIEW
    VIEW --> MODEL
    MODEL --> S3
    MODEL --> RDS
    Client -- "GET" --> URLS
```

An unused `sand_api/ai_engine/` package (fusion, colorimetry, shoreline-change modules) exists in the repo but is not imported by `views.py` or `urls.py`.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend framework | Django, Django REST Framework, django-cors-headers |
| Computer vision | OpenCV, scikit-image (watershed/morphology), SciPy (`ndimage`) |
| Data processing | NumPy, pandas |
| Database | PostgreSQL (AWS RDS) |
| File storage | AWS S3 via `django-storages` |

## Project Structure

```
CoastScan/
├── config/                 # Django settings & S3/RDS configuration
├── sand_api/
│   ├── models.py            # SandSample: metrics, sensor fields, GPS, metadata
│   ├── views.py             # predict_sand(): CV pipeline + GET/POST /sand/analyze/
│   ├── urls.py               # Maps /sand/analyze/ to predict_sand
│   ├── admin.py
│   └── ai_engine/             # Unused: fusion/colorimetry/shoreline-change modules
└── manage.py
```

## System Workflow

```mermaid
sequenceDiagram
    participant C as Client
    participant V as views.predict_sand
    participant CV as get_psd_analysis
    participant DB as PostgreSQL / S3

    C->>V: POST /sand/analyze/ (image, metadata)
    V->>CV: Run threshold + watershed segmentation
    CV-->>V: d10, d30, d50, d60, sand_type
    V->>DB: Save SandSample (image to S3, metrics + sensors to RDS)
    V-->>C: JSON result (grain_analysis, sensors)

    C->>V: GET /sand/analyze/
    V->>DB: Fetch last 10 samples
    V-->>C: JSON history
```

## Installation

```bash
git clone https://github.com/KAVYAJOSHI1/CoastScan.git
cd CoastScan
pip install django djangorestframework django-cors-headers django-storages boto3 \
    opencv-python numpy pandas scikit-image scipy
```

There is no `requirements.txt` in this repo yet; the packages above are inferred from the actual imports in `sand_api/views.py` and `config/settings.py`.

## Configuration

`config/settings.py` currently hardcodes the AWS RDS database credentials and AWS S3 access keys directly in source rather than reading them from the environment. Move `SECRET_KEY`, `DATABASES['default']['PASSWORD']`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` to environment variables before treating this as production-ready, and rotate any keys that have already been committed.

## Running Locally

```bash
python manage.py migrate
python manage.py runserver
```

## API Documentation

Defined in `sand_api/urls.py`, mounted at `/sand/` in `config/urls.py`.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/sand/analyze/` | Upload an image (+ optional `metadata` JSON with `device_id`, `timestamp`, GPS) and get back grain-size metrics and sensor readings |
| GET | `/sand/analyze/` | Return the 10 most recent samples with their metrics and sensor readings |

## Author

Built by Kavya Joshi.
