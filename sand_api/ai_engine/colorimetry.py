import cv2
import numpy as np

def estimate_minerals(image):
    """
    Simple color clustering → mineral composition
    """

    img = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    pixels = img.reshape(-1, 3)

    # KMeans → 4 clusters
    Z = pixels.astype(np.float32)
    K = 4
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(Z, K, None, criteria, 5, cv2.KMEANS_PP_CENTERS)

    counts = np.bincount(labels.flatten())
    total = counts.sum()

    return {
        "Quartz (Yellow)": round(counts[0]/total*100,2),
        "Carbonate (White)": round(counts[1]/total*100,2),
        "Heavy Minerals (Black)": round(counts[2]/total*100,2),
        "Other": round(counts[3]/total*100,2)
    }
