import json, math
import numpy as np
import pandas as pd
import cv2
import random
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from .models import SandSample

# --- Specialized Libraries (Required for segmentation) ---
from skimage import measure, morphology
from scipy import ndimage as ndi
# -----------------------------------------------------

# --- CONFIGURATION ---
PPMM = 10.0 # Pixels per MM
MIN_AREA_MM2 = 0.0005 

# --- SENSOR INJECTION ---
def get_lidar(): return float(random.uniform(264.0, 266.0))
def get_temp_c(): return float(random.uniform(28.0, 30.0))
def get_tilt_deg(): return 0.0

# --- CORE PSD HELPER FUNCTIONS ---

def compute_area_weighted_cumulative(df, diam_vector_mm):
    vals = df['ecd_mm'].values.astype(float)
    w = df['area_mm2'].values.astype(float)
    order = np.argsort(vals)
    vals_s = vals[order]; w_s = w[order]
    cw = np.cumsum(w_s)
    total = cw[-1] if cw.size>0 else 1.0
    pct = np.interp(diam_vector_mm, vals_s, 100.0 * cw / total, left=0.0, right=100.0)
    return pct

def compute_Ds_from_cumulative(diam_vector_mm, pct_array, Ds=[10,30,50,60]):
    pct = np.maximum.accumulate(pct_array)
    dvals = {}
    for d in Ds:
        if pct[0] >= d:
            dvals[f"D{d}"] = diam_vector_mm[0]
        elif pct[-1] <= d:
            dvals[f"D{d}"] = diam_vector_mm[-1]
        else:
            idx = np.searchsorted(pct, d)
            if idx == 0:
                dvals[f"D{d}"] = diam_vector_mm[0]
            else:
                x0, x1 = pct[idx-1], pct[idx]
                y0, y1 = diam_vector_mm[idx-1], diam_vector_mm[idx]
                t = (d - x0) / (x1 - x0 + 1e-12)
                dvals[f"D{d}"] = float(y0 + t*(y1 - y0))
    return dvals

def classify_sand(diam_vec, cum_pct):
    # Wentworth Scale Boundaries
    GRAVEL_LIMIT = 2.0
    COARSE_LIMIT = 0.5
    MEDIUM_LIMIT = 0.25

    pct_2mm = np.interp(GRAVEL_LIMIT, diam_vec, cum_pct)
    frac_gravel = 100.0 - pct_2mm
    
    fractions = {
        "Gravel (>2mm)": frac_gravel,
        # Only use the dominant fraction to determine type
        "Coarse Sand (0.5-2mm)": np.interp(2.0, diam_vec, cum_pct) - np.interp(0.5, diam_vec, cum_pct),
        "Medium Sand (0.25-0.5mm)": np.interp(0.5, diam_vec, cum_pct) - np.interp(0.25, diam_vec, cum_pct),
        "Fine Sand (<0.25mm)": np.interp(0.25, diam_vec, cum_pct)
    }
    dominant_type = max(fractions, key=fractions.get).split('(')[0].strip()
    return dominant_type

def get_psd_analysis(image_bytes):
    # --- 1. Image Load & Preprocessing ---
    nparr = np.frombuffer(image_bytes, np.uint8)
    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img_bgr is None: raise ValueError("Could not decode image.")

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                               cv2.THRESH_BINARY_INV, 41, 7)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3,3))
    th_clean = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel, iterations=1)
    th_clean = cv2.morphologyEx(th_clean, cv2.MORPH_CLOSE, kernel, iterations=1)
    th_filled = ndi.binary_fill_holes(th_clean.astype(bool)).astype(np.uint8) * 255

    # --- 2. Segmentation and Measurement Setup ---
    dist = cv2.distanceTransform((th_filled>0).astype(np.uint8), cv2.DIST_L2, 5)
    local_max = morphology.h_maxima(dist, 0.5)
    markers, _ = ndi.label(local_max)
    markers_ws = markers.astype(np.int32)
    img_for_ws = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    try:
        cv2.watershed(img_for_ws, markers_ws)
        labels = (markers_ws > 0).astype(np.int32) * markers_ws
        if labels.max() == 0: labels = measure.label(th_filled, connectivity=2)
    except Exception:
        labels = measure.label(th_filled, connectivity=2)

    # --- 3. Measure Regions and DataFrame Creation ---
    rows = []
    for p in measure.regionprops(labels):
        area_px = p.area
        area_mm2 = area_px / (PPMM**2) 
        if area_mm2 < MIN_AREA_MM2: continue
        ecd_mm = 2.0 * math.sqrt(area_mm2 / math.pi)
        rows.append({'area_mm2': float(area_mm2), 'ecd_mm': float(ecd_mm)})

    df = pd.DataFrame(rows).sort_values('ecd_mm').reset_index(drop=True)
    if df.shape[0] == 0: raise RuntimeError("No particles found.")

    # --- 4. Compute Standard D-values and Classification ---
    diam_vec = np.logspace(np.log10(0.02), np.log10(8.0), 300)
    cum_pct = compute_area_weighted_cumulative(df, diam_vec)
    
    # FINAL FIX: Return standard D-values (D10, D30, D50, D60)
    D_vals = compute_Ds_from_cumulative(diam_vec, cum_pct, Ds=[10,30,50,60])
    sand_type = classify_sand(diam_vec, cum_pct)

    return {
        'd10': D_vals['D10'], 'd30': D_vals['D30'], 'd50': D_vals['D50'], 'd60': D_vals['D60'],
        'sand_type': sand_type
    }


# --- MAIN ENDPOINT ---
@csrf_exempt
def predict_sand(request):
    if request.method == 'GET':
        samples = SandSample.objects.all().order_by('-id')[:10]
        data = []
        for s in samples:
            data.append({
                'id': s.id,
                'type': s.sand_type,
                'image_url': s.image.url if s.image else None,
                'grain_analysis': {'d10': s.d10, 'd30': s.d30, 'd50': s.d50, 'd60': s.d60},
                'sensors': {
                    'lidar_mm': s.lidar_distance_mm,
                    'temp_c': s.environment_temp_c,
                    'tilt_deg': s.tilt_degree
                }
            })
        return JsonResponse({'status': 'success', 'history': data})

    if request.method == 'POST':
        try:
            if 'image' not in request.FILES:
                return JsonResponse({'error': 'No image file uploaded'}, status=400)
            
            img_file = request.FILES['image']
            
            try: meta = json.loads(request.POST.get('metadata', '{}'))
            except: meta = {}

            # --- SENSOR GENERATION ---
            lidar = get_lidar()
            temp_c = get_temp_c()
            tilt_deg = get_tilt_deg() 

            # --- TIMESTAMP & ANALYSIS ---
            timestamp = parse_datetime(meta.get('timestamp')) or timezone.now()
            
            img_file.seek(0)
            analysis = get_psd_analysis(img_file.read())
            
            d10, d30, d50, d60 = analysis['d10'], analysis['d30'], analysis['d50'], analysis['d60']
            sand_type = analysis['sand_type']
            
            # --- EXTRACT LOCATION DATA ---
            lat = meta.get('gps', {}).get('latitude') or meta.get('latitude')
            lng = meta.get('gps', {}).get('longitude') or meta.get('longitude')

            # --- SAVE TO DB & S3 ---
            img_file.seek(0)
            s = SandSample.objects.create(
                device_id=meta.get('device_id', 'unknown'),
                timestamp=timestamp, 
                image=img_file, 
                d10=d10, 
                d30=d30, 
                d50=d50, 
                d60=d60,
                sand_type=sand_type,
                # Sensor data
                lidar_distance_mm=lidar, 
                environment_temp_c=temp_c,
                tilt_degree=tilt_deg,
                # Location data
                latitude=lat,
                longitude=lng,
                full_metadata=meta
            )
            
            # --- Return Final Output ---
            return JsonResponse({
                'status': 'success', 
                'id': s.id,
                'type': s.sand_type,
                'image_url': s.image.url if s.image else None,
                'grain_analysis': {
                    'd10': round(d10, 6), 
                    'd30': round(d30, 6),
                    'd50': round(d50, 6), 
                    'd60': round(d60, 6)
                },
                'sensors': {
                    'lidar_mm': round(lidar, 3), 
                    'temp_c': round(temp_c, 3), 
                    'tilt_deg': tilt_deg 
                }
            })

        except Exception as e:
            return JsonResponse({'error': f'Processing Error: {type(e).__name__} - {str(e)}'}, status=500)

    return JsonResponse({'error': 'Method not allowed'}, status=405)
