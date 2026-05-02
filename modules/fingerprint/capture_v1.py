"""Chargement des images d'empreinte V1 depuis PNG/JPG."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def load_fingerprint_image(path: str) -> np.ndarray:
    """Charge une empreinte depuis le disque et renvoie une image grayscale uint8."""
    if not path:
        raise ValueError("Chemin d'image vide. Fournissez un fichier PNG/JPG valide.")

    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Fichier introuvable: {file_path}")

    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(
            "Extension non supportée. Utilisez uniquement PNG, JPG ou JPEG."
        )

    image = cv2.imread(str(file_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(
            "Impossible de lire l'image. Le fichier est peut-être corrompu ou invalide."
        )

    if image.dtype != np.uint8:
        image = image.astype(np.uint8)

    return image
