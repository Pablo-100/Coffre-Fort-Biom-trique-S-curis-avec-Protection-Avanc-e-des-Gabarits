"""Genere des donnees de demo locales (idempotent)."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
from PIL import Image, ImageDraw

from data.database import Database
from models.watermarking.watermark import BiometricWatermark
from modules.sound.embedder import VoiceEmbedder
from modules.sound.verifier import SpeakerVerifier

DEMO_USERS = ["Alice", "Bob", "Charlie"]
WATERMARK_SECRET = "biometric_system_2025"


def _load_config(path: str = "config.json") -> dict:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config introuvable: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def _ensure_users(db: Database) -> tuple[list[dict], int]:
    existing = {row["name"]: int(row["id"]) for row in db.get_all_users()}
    now = datetime.utcnow().isoformat()
    created_count = 0

    for name in DEMO_USERS:
        if name not in existing:
            user_id = db.insert(
                "INSERT INTO users (name, created_at) VALUES (?, ?)",
                (name, now),
            )
            existing[name] = int(user_id)
            created_count += 1

    ordered = []
    for name in DEMO_USERS:
        ordered.append({"id": existing[name], "name": name})
    return ordered, created_count


def _build_demo_minutiae(seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    result: list[dict] = []

    for index in range(24):
        x_pos = int(rng.integers(20, 236))
        y_pos = int(rng.integers(20, 236))
        m_type = "T" if index % 3 else "B"
        angle = float(rng.uniform(-180.0, 180.0))
        result.append({"x": x_pos, "y": y_pos, "type": m_type, "angle": angle})

    return result


def _draw_fingerprint_like(seed: int, size: int = 256) -> np.ndarray:
    rng = np.random.default_rng(seed)
    image = Image.new("L", (size, size), color=230)
    draw = ImageDraw.Draw(image)

    center_x = size // 2 + int(rng.integers(-10, 11))
    center_y = size // 2 + int(rng.integers(-10, 11))

    for idx in range(18):
        radius = 22 + idx * 6
        if radius >= size // 2:
            break

        jitter = int(rng.integers(-6, 7))
        left = center_x - radius
        top = center_y - radius + jitter
        right = center_x + radius
        bottom = center_y + radius + jitter

        start = 180 + int(rng.integers(-15, 16))
        end = 360 + int(rng.integers(-15, 16))
        draw.arc((left, top, right, bottom), start=start, end=end, fill=40, width=2)

    noise = rng.normal(0, 6, (size, size)).astype(np.int16)
    arr = np.asarray(image, dtype=np.int16) + noise
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return arr


def _build_demo_audio(seed: int, duration: int, sample_rate: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    total = max(1, int(duration * sample_rate))
    t = np.linspace(0, duration, total, endpoint=False, dtype=np.float32)

    f1 = 150.0 + float(seed * 11)
    f2 = f1 * 1.65
    audio = 0.34 * np.sin(2.0 * np.pi * f1 * t)
    audio += 0.18 * np.sin(2.0 * np.pi * f2 * t)
    audio += rng.normal(0.0, 0.015, total).astype(np.float32)

    envelope = np.linspace(0.25, 1.0, total, dtype=np.float32)
    audio = audio * envelope

    peak = float(np.max(np.abs(audio)))
    if peak > 1e-6:
        audio = audio / peak

    return np.clip(audio, -1.0, 1.0).astype(np.float32)


def _ensure_fingerprint_ref(db: Database, user_id: int, seed: int) -> bool:
    if db.get_fingerprint_ref(user_id) is not None:
        return False

    image = _draw_fingerprint_like(seed=seed)
    minutiae = _build_demo_minutiae(seed=seed)

    out_dir = Path("data/fingerprints")
    out_dir.mkdir(parents=True, exist_ok=True)
    image_path = out_dir / f"user_{user_id}_demo.png"
    Image.fromarray(image).save(image_path)

    watermarker = BiometricWatermark()
    minutiae_json = watermarker.watermark_minutiae_json(
        minutiae,
        int(user_id),
        secret_key=WATERMARK_SECRET,
    )

    db.insert(
        """
        INSERT INTO fingerprint_refs (user_id, image_path, minutiae_json, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (
            int(user_id),
            str(image_path),
            minutiae_json,
            datetime.utcnow().isoformat(),
        ),
    )
    return True


def _ensure_sound_ref(
    db: Database,
    user_id: int,
    config: dict,
    seed: int,
    verifier: SpeakerVerifier,
) -> bool:
    if db.get_sound_ref(user_id) is not None:
        return False

    snd_cfg = config.get("sound", {})
    sample_rate = int(snd_cfg.get("sample_rate", 16000))
    duration = int(snd_cfg.get("enroll_duration", 5))

    audio = _build_demo_audio(seed=seed, duration=duration, sample_rate=sample_rate)
    verifier.enroll(user_id=int(user_id), audio=audio, db=db)
    return True


def generate_demo_data(
    db: Database | None = None,
    config: dict | None = None,
    embedder: VoiceEmbedder | None = None,
) -> dict:
    """Cree des donnees de demo si absentes, sans dupliquer l'existant."""
    cfg = config if config is not None else _load_config("config.json")

    own_db = db is None
    db_conn = db
    if own_db:
        db_path = cfg.get("db", {}).get("path", "data/biometric.db")
        db_conn = Database(db_path=db_path)
        db_conn.connect()
        db_conn.create_tables()

    assert db_conn is not None

    model_dir = str(cfg.get("sound", {}).get("model_dir", "models/speechbrain_ecapa"))
    emb = embedder if embedder is not None else VoiceEmbedder(model_dir=model_dir)
    if not emb.is_loaded():
        emb.load_model()

    verifier = SpeakerVerifier(config=cfg, embedder=emb)

    users_created = 0
    fp_created = 0
    snd_created = 0

    try:
        users, users_created = _ensure_users(db_conn)

        for index, user in enumerate(users):
            user_id = int(user["id"])
            seed = 100 + index * 17

            if _ensure_fingerprint_ref(db_conn, user_id=user_id, seed=seed):
                fp_created += 1

            if _ensure_sound_ref(
                db_conn,
                user_id=user_id,
                config=cfg,
                seed=seed,
                verifier=verifier,
            ):
                snd_created += 1

        return {
            "users": len(users),
            "users_created": users_created,
            "fingerprint_refs_created": fp_created,
            "sound_refs_created": snd_created,
        }
    finally:
        if own_db:
            db_conn.close()


if __name__ == "__main__":
    result = generate_demo_data()
    print("[OK] Donnees de demo pretes:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
