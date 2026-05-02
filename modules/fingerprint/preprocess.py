"""Prétraitement d'empreinte digitale pour extraction de minuties."""

from __future__ import annotations

import cv2
import numpy as np
from skimage.morphology import skeletonize


def preprocess(img: np.ndarray) -> np.ndarray:
    """Applique la chaîne de prétraitement et renvoie une image squelettisée uint8."""
    if img is None:
        raise ValueError("Image d'entrée absente.")

    image = np.asarray(img)
    if image.size == 0:
        raise ValueError("Image d'entrée vide.")

    if image.ndim == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif image.ndim == 2:
        gray = image
    else:
        raise ValueError("Format image invalide. Image 2D ou 3 canaux attendue.")

    if gray.dtype != np.uint8:
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)

    equalized = cv2.equalizeHist(gray)
    blurred = cv2.GaussianBlur(equalized, (3, 3), sigmaX=0)
    _, binary = cv2.threshold(
        blurred,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )

    kernel = np.ones((3, 3), dtype=np.uint8)
    eroded = cv2.erode(binary, kernel, iterations=1)
    dilated = cv2.dilate(eroded, kernel, iterations=1)

    skeleton_bool = skeletonize(dilated > 0)
    skeleton_uint8 = (skeleton_bool.astype(np.uint8)) * 255
    return skeleton_uint8
