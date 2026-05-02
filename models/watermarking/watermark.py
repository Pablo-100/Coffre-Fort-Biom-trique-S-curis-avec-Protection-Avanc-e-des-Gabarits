"""Tatouage numérique LSB pour protection des templates biométriques."""

from __future__ import annotations

import hashlib
import json
import numpy as np
from pathlib import Path
from PIL import Image


class BiometricWatermark:
    """Tatouage LSB des empreintes digitales pour protection anti-vol."""
    
    def __init__(self, watermark_bits: int = 64):
        """
        Args:
            watermark_bits: Nombre de bits du watermark (user_id + hash)
        """
        self.watermark_bits = watermark_bits
    
    def embed_watermark(
        self, 
        image: np.ndarray, 
        user_id: int,
        secret_key: str = "biometric_system_2025"
    ) -> np.ndarray:
        """
        Tatouage LSB: Insert user_id + hash dans les pixels.
        
        Protection:
        - Si l'image est volée, le watermark invalide le template
        - Hash SHA-256 pour vérifier l'intégrité
        
        Args:
            image: Image d'empreinte (grayscale uint8)
            user_id: ID utilisateur à tatouer
            secret_key: Clé secrète pour le hash
            
        Returns:
            Image tatouée (visuellement identique)
        """
        if image is None or image.size == 0:
            raise ValueError("Image vide fournie.")
        
        img = np.asarray(image, dtype=np.uint8).copy()
        
        if img.ndim != 2:
            raise ValueError("Image doit être en niveaux de gris (2D).")
        
        height, width = img.shape
        total_pixels = height * width
        
        if total_pixels < self.watermark_bits:
            raise ValueError(
                f"Image trop petite: {total_pixels} pixels < {self.watermark_bits} bits requis."
            )
        
        # 1. Créer le watermark: user_id (32 bits) + hash (32 bits)
        watermark_data = self._create_watermark(user_id, secret_key)
        
        # 2. Convertir en bits binaires
        watermark_bits_str = ''.join(format(byte, '08b') for byte in watermark_data)
        
        # Tronquer à watermark_bits
        watermark_bits_str = watermark_bits_str[:self.watermark_bits]
        
        # 3. Insérer dans les LSB des premiers pixels
        flat_img = img.flatten()
        
        for i, bit in enumerate(watermark_bits_str):
            if i >= len(flat_img):
                break
            # Remplacer le bit de poids faible
            flat_img[i] = (flat_img[i] & 0xFE) | int(bit)
        
        # 4. Reshape
        watermarked = flat_img.reshape(height, width)
        
        return watermarked.astype(np.uint8)
    
    def extract_watermark(
        self, 
        image: np.ndarray,
        secret_key: str = "biometric_system_2025"
    ) -> dict:
        """
        Extrait et vérifie le watermark.
        
        Returns:
            {
                'user_id': int,
                'valid': bool,
                'hash': str
            }
        """
        if image is None or image.size == 0:
            raise ValueError("Image vide fournie.")
        
        img = np.asarray(image, dtype=np.uint8)
        
        if img.ndim != 2:
            raise ValueError("Image doit être en niveaux de gris (2D).")
        
        flat_img = img.flatten()
        
        # 1. Extraire les bits LSB
        extracted_bits = ''
        for i in range(min(self.watermark_bits, len(flat_img))):
            extracted_bits += str(flat_img[i] & 1)
        
        # 2. Convertir en bytes
        extracted_bytes = bytearray()
        for i in range(0, len(extracted_bits), 8):
            byte_str = extracted_bits[i:i+8]
            if len(byte_str) == 8:
                extracted_bytes.append(int(byte_str, 2))
        
        # 3. Parser: user_id (4 bytes) + hash (4 bytes)
        if len(extracted_bytes) < 8:
            return {'user_id': None, 'valid': False, 'hash': None}
        
        user_id_bytes = extracted_bytes[:4]
        stored_hash = extracted_bytes[4:8]
        
        # Reconstruire user_id (big-endian)
        user_id = int.from_bytes(user_id_bytes, byteorder='big')
        
        # 4. Vérifier hash
        expected_hash = self._compute_hash(user_id, secret_key)
        stored_hash_bytes = bytes(stored_hash)
        
        valid = (stored_hash_bytes == expected_hash)
        
        return {
            'user_id': user_id,
            'valid': valid,
            'hash': stored_hash_bytes.hex()
        }
    
    def _create_watermark(self, user_id: int, secret_key: str) -> bytes:
        """
        Crée watermark = user_id (4 bytes) + hash(user_id + secret) (4 bytes).
        """
        # User ID en 4 bytes (big-endian)
        user_id_bytes = user_id.to_bytes(4, byteorder='big')
        
        # Hash tronqué à 4 bytes
        hash_bytes = self._compute_hash(user_id, secret_key)
        
        return user_id_bytes + hash_bytes
    
    def _compute_hash(self, user_id: int, secret_key: str) -> bytes:
        """Hash SHA-256 tronqué à 4 bytes."""
        data = f"{user_id}:{secret_key}".encode('utf-8')
        full_hash = hashlib.sha256(data).digest()
        return full_hash[:4]  # 32 bits
    
    def watermark_minutiae_json(
        self,
        minutiae: list[dict],
        user_id: int,
        secret_key: str = "biometric_system_2025"
    ) -> str:
        """
        Tatouage des minuties JSON (méthode alternative).
        
        Ajoute un hash de vérification dans le JSON.
        """
        # 1. Créer signature
        minutiae_str = json.dumps(minutiae, sort_keys=True)
        signature_data = f"{user_id}:{minutiae_str}:{secret_key}".encode('utf-8')
        signature = hashlib.sha256(signature_data).hexdigest()
        
        # 2. Wrapper avec metadata
        watermarked = {
            'user_id': user_id,
            'signature': signature,
            'minutiae': minutiae
        }
        
        return json.dumps(watermarked)
    
    def verify_minutiae_watermark(
        self,
        watermarked_json: str,
        expected_user_id: int,
        secret_key: str = "biometric_system_2025"
    ) -> bool:
        """Vérifie l'intégrité du JSON tatoué."""
        try:
            data = json.loads(watermarked_json)
            
            if 'user_id' not in data or 'signature' not in data or 'minutiae' not in data:
                return False
            
            stored_user_id = data['user_id']
            stored_signature = data['signature']
            minutiae = data['minutiae']
            
            # Vérifier user_id
            if stored_user_id != expected_user_id:
                return False
            
            # Recalculer signature
            minutiae_str = json.dumps(minutiae, sort_keys=True)
            signature_data = f"{stored_user_id}:{minutiae_str}:{secret_key}".encode('utf-8')
            expected_signature = hashlib.sha256(signature_data).hexdigest()
            
            return stored_signature == expected_signature
            
        except json.JSONDecodeError:
            return False


# ============================================================================
# TESTS UNITAIRES
# ============================================================================

def test_watermark():
    """Test du tatouage LSB."""
    print("=== Test Tatouage LSB ===\n")
    
    # 1. Créer image test
    image = np.random.randint(0, 256, (256, 256), dtype=np.uint8)
    user_id = 42
    
    wm = BiometricWatermark(watermark_bits=64)
    
    # 2. Tatouer
    watermarked = wm.embed_watermark(image, user_id)
    
    # 3. Vérifier invisibilité
    diff = np.abs(image.astype(int) - watermarked.astype(int))
    max_diff = np.max(diff)
    print(f"Différence max pixel: {max_diff} (doit être ≤1)")
    assert max_diff <= 1, "Tatouage visible!"
    
    # 4. Extraire
    extracted = wm.extract_watermark(watermarked)
    print(f"User ID extrait: {extracted['user_id']}")
    print(f"Watermark valide: {extracted['valid']}")
    print(f"Hash: {extracted['hash']}\n")
    
    assert extracted['user_id'] == user_id, "User ID incorrect!"
    assert extracted['valid'], "Hash invalide!"
    
    print("✅ Test LSB réussi\n")
    
    # 5. Test minuties JSON
    print("=== Test Tatouage JSON ===\n")
    
    minutiae = [
        {"x": 100, "y": 120, "type": "T", "angle": 45.0},
        {"x": 150, "y": 200, "type": "B", "angle": 90.0}
    ]
    
    watermarked_json = wm.watermark_minutiae_json(minutiae, user_id)
    print(f"JSON tatoué (extrait):\n{watermarked_json[:150]}...\n")
    
    # Vérifier
    is_valid = wm.verify_minutiae_watermark(watermarked_json, user_id)
    print(f"Signature valide: {is_valid}")
    assert is_valid, "Signature JSON invalide!"
    
    # Test attaque (modification)
    tampered = watermarked_json.replace('"x": 100', '"x": 101')
    is_valid_tampered = wm.verify_minutiae_watermark(tampered, user_id)
    print(f"Signature après modification: {is_valid_tampered}")
    assert not is_valid_tampered, "Attaque non détectée!"
    
    print("\n✅ Test JSON réussi\n")


if __name__ == "__main__":
    test_watermark()