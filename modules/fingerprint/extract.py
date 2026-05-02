"""Extraction des minuties (terminaisons et bifurcations)."""

from __future__ import annotations

import numpy as np


def _to_binary(image: np.ndarray) -> np.ndarray:
    arr = np.asarray(image)
    if arr.ndim != 2:
        raise ValueError("Le squelette doit être une image 2D.")
    if arr.size == 0:
        raise ValueError("Le squelette fourni est vide.")
    return (arr > 0).astype(np.uint8)


def _neighbor_count(binary: np.ndarray, x: int, y: int) -> int:
    """Compte les voisins blancs autour du pixel central dans un kernel 3x3."""
    patch = binary[y - 1 : y + 2, x - 1 : x + 2]
    return int(np.sum(patch) - int(binary[y, x]))


def _local_angle(binary: np.ndarray, x: int, y: int) -> float:
    y_min = y - 2
    y_max = y + 3
    x_min = x - 2
    x_max = x + 3
    patch = binary[y_min:y_max, x_min:x_max]

    if patch.shape != (5, 5):
        return 0.0

    ys, xs = np.where(patch > 0)
    if ys.size == 0:
        return 0.0

    rel_y = ys.astype(np.float32) - 2.0
    rel_x = xs.astype(np.float32) - 2.0

    # On exclut le centre pour orienter la direction locale de crête.
    mask = ~((rel_y == 0.0) & (rel_x == 0.0))
    rel_y = rel_y[mask]
    rel_x = rel_x[mask]

    if rel_y.size == 0:
        return 0.0

    mean_gy = float(np.mean(rel_y))
    mean_gx = float(np.mean(rel_x))
    angle_deg = float(np.degrees(np.arctan2(mean_gy, mean_gx)))
    return angle_deg


def extract_minutiae(skeleton: np.ndarray) -> list[dict]:
    """Extrait les minuties sous forme de dictionnaires {x, y, type, angle}."""
    binary = _to_binary(skeleton)
    height, width = binary.shape
    border = 10

    if height <= border * 2 or width <= border * 2:
        return []

    minutiae: list[dict] = []

    for y in range(border, height - border):
        for x in range(border, width - border):
            if binary[y, x] == 0:
                continue

            cn = _neighbor_count(binary, x, y)
            if cn == 1:
                m_type = "T"
            elif cn >= 3:
                m_type = "B"
            else:
                continue

            angle = _local_angle(binary, x, y)
            minutiae.append(
                {
                    "x": int(x),
                    "y": int(y),
                    "type": m_type,
                    "angle": float(angle),
                }
            )

    return minutiae
