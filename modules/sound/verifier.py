"""Verification de locuteur avec SpeechBrain ECAPA-TDNN."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

import numpy as np

from .embedder import VoiceEmbedder
from .recorder import SoundRecorder


class SpeakerVerifier:
    """Enrolement + verification biometrie vocale (qui parle)."""

    def __init__(self, config: dict, embedder: VoiceEmbedder | None = None):
        snd_cfg = config.get("sound", {})

        self.sample_rate = int(snd_cfg.get("sample_rate", 16000))
        self.threshold = float(snd_cfg.get("verify_threshold", 0.75))

        model_dir = str(snd_cfg.get("model_dir", "models/speechbrain_ecapa"))
        self.embedder = embedder if embedder is not None else VoiceEmbedder(model_dir=model_dir)

        if not self.embedder.is_loaded():
            self.embedder.load_model()

        self.recorder = SoundRecorder(
            sample_rate=self.sample_rate,
            chunk=int(snd_cfg.get("chunk_size", 1024)),
            pre_emphasis=float(snd_cfg.get("pre_emphasis", 0.97)),
        )

    def enroll(self, user_id: int, audio: np.ndarray, db) -> dict:
        """Capture de reference vocale (voiceprint) d'un utilisateur."""
        data = np.asarray(audio, dtype=np.float32).flatten()
        min_len = 3 * self.sample_rate
        if data.size < min_len:
            raise ValueError("Audio trop court pour enrolement (minimum 3 secondes).")

        embedding = self.embedder.extract_embedding(data)

        out_dir = Path("data/sound_refs")
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / f"user_{int(user_id)}_ref.wav"

        self.recorder.save_wav(data, str(wav_path))
        db.save_sound_ref(
            int(user_id),
            json.dumps(embedding.tolist()),
            str(wav_path),
        )

        return {
            "success": True,
            "user_id": int(user_id),
            "embedding_dim": int(embedding.size),
        }

    def verify(self, user_id: int, audio: np.ndarray, db) -> dict:
        """Compare un nouvel enregistrement au voiceprint en base."""
        if db.count_recent_auth_failures(int(user_id), "son") >= 3:
            db.log_auth(int(user_id), "son", "BLOCKED", 0.0)
            return {
                "blocked": True,
                "enrolled": True,
                "error": "Accès temporairement bloqué après plusieurs échecs récents",
            }

        ref = db.get_sound_ref(int(user_id))
        if ref is None:
            return {
                "error": "Aucun voiceprint enregistré",
                "enrolled": False,
            }

        try:
            ref_embedding = np.array(json.loads(ref["features_json"]), dtype=np.float32).reshape(-1)
        except Exception:
            return {
                "error": "Voiceprint de référence corrompu",
                "enrolled": True,
            }

        try:
            query_embedding = self.embedder.extract_embedding(audio)
            score = self.embedder.compute_similarity(ref_embedding, query_embedding)
        except ValueError as exc:
            return {
                "error": str(exc),
                "enrolled": True,
            }

        is_match = bool(score >= self.threshold)
        result_str = "MATCH" if is_match else "NO MATCH"
        detected_at = datetime.utcnow().isoformat()

        db.log_auth(int(user_id), "son", result_str, float(score))
        db.insert(
            "sound_log",
            {
                "user_id": int(user_id),
                "label": "speaker_verification",
                "score": float(score),
                "result": result_str,
                "detected_at": detected_at,
                "entry_signature": db.build_log_signature(
                    user_id=int(user_id),
                    module="son",
                    result=result_str,
                    score=float(score),
                    timestamp=detected_at,
                ),
            },
        )

        score_pct = int(round(max(0.0, min(1.0, float(score))) * 100.0))

        return {
            "score": float(score),
            "score_pct": score_pct,
            "is_match": is_match,
            "threshold": float(self.threshold),
            "enrolled": True,
        }
