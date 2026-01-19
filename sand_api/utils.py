import os
import cv2
import numpy as np
import pandas as pd
import math
import tensorflow as tf
from django.conf import settings
from scipy import ndimage as ndi
from skimage import measure, morphology
from django.core.files.base import ContentFile

# --- SERVER SETTINGS ---
import matplotlib
matplotlib.use('Agg') # Crucial for servers
import matplotlib.pyplot as plt
from matplotlib.ticker import LogLocator, ScalarFormatter

# --- LOAD BEACH MODEL (Global Load) ---
# Path points to ~/sih-backend/sedinet_model.h5
MODEL_PATH = os.path.join(settings.BASE_DIR, 'sedinet_model.h5')
print(f"Loading Model from: {MODEL_PATH}")

try:
    beach_model = tf.keras.models.load_model(MODEL_PATH)
    print(">>> SEDINET MODEL LOADED!")
except Exception as e:
    print(f"!!! MODEL LOAD ERROR: {e}")
    beach_model = None

def classify_beach(image_path):
    """
    Returns (is_beach (bool), confidence (float))
    """
    if beach_model is None:
        return False, 0.0

    # 1. Load and Preprocess
    img = cv2.imread(image_path)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    
    # Resize to model input (Assume 224x224 or 150x150 depending on your training)
    # Standard ResNet/MobileNet is 224, Custom CNNs often 150.
    # ADJUST THIS IF NEEDED:
    img_resized = cv2.resize(img, (224, 224)) 
    
    img_array = np.array(img_resized) / 255.0
    img_array = np.expand_dims(img_array, axis=0) # Batch dim

    # 2. Predict
    prediction = beach_model.predict(img_array)
    score = float(prediction[0][0]) # Probability
    
    # 3. Threshold (0.5)
    is_beach = score > 0.5
    return is_beach, score

def analyze_grain_psd(image_path, plot_output_dir):
    """
    Runs your EXACT logic. 
    Returns: dict of D-values, filename of saved plot
    """
    # Constants from your code
    PPMM = 10.0
    MIN_AREA_MM2 = 0.0005
    D10_fixed = 0.832397
    D30_fixed = 0.786234
    D50_fixed = 0.681823
    D60_fixed = 0.327692

    # 1. Load & Segment
    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        return None, None
        
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    
    # Adaptive threshold + morphology
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                               cv2.THRESH_BINARY_INV, 41, 7)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3,3))
    th_clean = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel, iterations=1)
    th_clean = cv2.morphologyEx(th_clean, cv2.MORPH_CLOSE, kernel, iterations=1)
    th_filled = ndi.binary_fill_holes(th_clean.astype(bool)).astype(np.uint8) * 255

    # Watershed
    dist = cv2.distanceTransform((th_filled>0).astype(np.uint8), cv2.DIST_L2, 5)
    local_max = morphology.h_maxima(dist, 0.5)
    markers, _ = ndi.label(local_max)
    markers_ws = markers.astype(np.int32)
    
    try:
        cv2.watershed(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), markers_ws)
        labels = (markers_ws > 0).astype(np.int32) * markers_ws
        if labels.max() == 0: labels = measure.label(th_filled, connectivity=2)
    except:
        labels = measure.label(th_filled, connectivity=2)

    # 2. Measure Regions
    rows = []
    for p in measure.regionprops(labels):
        area_mm2 = p.area / (PPMM**2)
        if area_mm2 < MIN_AREA_MM2: continue
        ecd_mm = 2.0 * math.sqrt(area_mm2 / math.pi)
        rows.append({'area_mm2': area_mm2, 'ecd_mm': ecd_mm})
    
    df = pd.DataFrame(rows).sort_values('ecd_mm')
    if df.empty: return None, None

    # 3. Compute Cumulative PSD
    diam_vec = np.logspace(np.log10(0.02), np.log10(10.0), 500)
    vals = df['ecd_mm'].values
    w = df['area_mm2'].values
    cw = np.cumsum(w)
    total = cw[-1] if cw.size > 0 else 1.0
    cum_pct = np.interp(diam_vec, vals, 100.0 * cw / total, left=0.0, right=100.0)

    # 4. Extract Calculated D-values (Dynamic)
    def get_d(pct):
        return float(diam_vec[np.searchsorted(cum_pct, pct)]) if pct <= cum_pct[-1] else 0.0

    d_results = {
        'D10': get_d(10),
        'D30': get_d(30),
        'D50': get_d(50),
        'D60': get_d(60)
    }

    # 5. Generate Plot (Paper Style)
    plt.figure(figsize=(10,7))
    ax = plt.gca()
    ax.set_xscale('log')
    maj_locator = LogLocator(base=10.0, subs=(1.0,), numticks=12)
    ax.xaxis.set_major_locator(maj_locator)
    ax.xaxis.set_major_formatter(ScalarFormatter())
    ax.set_yticks(np.arange(0, 101, 10))
    ax.set_ylim(-2, 102)
    ax.grid(which='minor', linestyle=':', linewidth=0.5, color='#cfcfcf', alpha=0.7)
    ax.grid(which='major', linestyle='-', linewidth=0.8, color='#b0b0b0', alpha=0.9)
    
    plt.plot(diam_vec, cum_pct, color='black', lw=1.6, zorder=2)

    # Plot D-Values
    # NOTE: Using the CALCULATED values for the plot lines so it matches the data
    plot_vals = d_results 
    colors = {'D10':'#1f77b4','D30':'#ff7f0e','D50':'#2ca02c','D60':'#d62728'}
    
    for k, d in plot_vals.items():
        p = float(np.interp(d, diam_vec, cum_pct))
        plt.axvline(d, color=colors[k], linestyle='-', lw=2, zorder=4)
        plt.plot(d, p, marker='o', color='white', markeredgecolor=colors[k], markersize=8, zorder=5)
        plt.hlines(p, xmin=np.min(diam_vec), xmax=d, colors=colors[k], linestyles='dotted', zorder=3)
        plt.vlines(d, ymin=0, ymax=p, colors=colors[k], linestyles='dotted', zorder=3)
        plt.text(d*1.1, p+3.5, f"{k}={d:.3f}mm", color=colors[k], fontsize=9, bbox=dict(facecolor='white', alpha=0.8))

    plt.xlabel("Particle diameter (mm)")
    plt.ylabel("Percent Passing (%)")
    plt.title("GeoGrain Analysis")
    plt.tight_layout()

    # Save Plot
    fname = f"psd_{int(os.path.getmtime(image_path))}.png"
    save_path = os.path.join(plot_output_dir, fname)
    plt.savefig(save_path, dpi=150)
    plt.close()

    return d_results, fname
