"""Extraction de voiceprint via SpeechBrain ECAPA-TDNN."""

from __future__ import annotations

from pathlib import Path

import numpy as np


class VoiceEmbedder:
    """Wrapper ECAPA-TDNN pour extraire des embeddings de locuteur."""

    def __init__(self, model_dir: str = "models/speechbrain_ecapa", device: str = "cpu"):
        self.model = None
        self.model_dir = str(model_dir)
        self.device = str(device)

    def load_model(self) -> None:
        """Charge le modele pre-entraine SpeechBrain (cache local)."""
        if self.model is not None:
            return

        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy

        Path(self.model_dir).mkdir(parents=True, exist_ok=True)
        self.model = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=self.model_dir,
            local_strategy=LocalStrategy.COPY,
            run_opts={"device": self.device},
        )
        print("[VoiceEmbedder] Modele ECAPA-TDNN charge ✅")

    def is_loaded(self) -> bool:
        return self.model is not None

    def extract_embedding(self, audio: np.ndarray) -> np.ndarray:
        """Retourne un embedding L2-normalise representant l'identite vocale."""
        if self.model is None:
            raise RuntimeError("Modele vocal non charge. Appelez load_model().")

        data = np.asarray(audio, dtype=np.float32).flatten()
        if data.size < 16000:
            raise ValueError("Audio trop court: minimum 1 seconde requise.")

        data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)

        mean = float(np.mean(data))
        std = float(np.std(data))
        data = (data - mean) / (std + 1e-6)

        import torch

        wav = torch.tensor(data, dtype=torch.float32).unsqueeze(0)
        wav_lens = torch.tensor([1.0], dtype=torch.float32)

        with torch.no_grad():
            emb = self.model.encode_batch(wav, wav_lens)

        emb_np = emb.detach().cpu().numpy().reshape(-1).astype(np.float32)
        if emb_np.size == 0:
            raise ValueError("Embedding vide retourne par le modele.")

        norm = float(np.linalg.norm(emb_np))
        if norm > 1e-12:
            emb_np = emb_np / norm

        return emb_np.astype(np.float32)

    def compute_similarity(self, emb1: np.ndarray, emb2: np.ndarray) -> float:
        """Calcule la cosine similarity entre deux embeddings."""
        vec1 = np.asarray(emb1, dtype=np.float32).reshape(-1)
        vec2 = np.asarray(emb2, dtype=np.float32).reshape(-1)

        if vec1.size == 0 or vec2.size == 0:
            raise ValueError("Embedding vide.")
        if vec1.size != vec2.size:
            raise ValueError(
                f"Dimensions incompatibles: ref={vec1.size}, query={vec2.size}."
            )

        denom = float(np.linalg.norm(vec1) * np.linalg.norm(vec2))
        if denom < 1e-12:
            return 0.0

        score = float(np.dot(vec1, vec2) / denom)
        return max(-1.0, min(1.0, score))
