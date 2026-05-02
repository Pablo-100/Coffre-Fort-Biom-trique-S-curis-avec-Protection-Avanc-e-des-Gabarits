"""Smoke test local des modules biométriques avec données de démo."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
from scipy.io import wavfile

from data.database import Database
from modules.fingerprint.matcher import match
from modules.sound.verifier import SpeakerVerifier
from scripts.generate_demo_data import generate_demo_data


def _load_config(path: str = "config.json") -> dict:
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config introuvable: {cfg_path}")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def run_demo_test() -> None:
    config = _load_config("config.json")
    db_path = config.get("db", {}).get("path", "data/biometric.db")

    db = Database(db_path=db_path)
    db.connect()
    db.create_tables()

    try:
        generate_demo_data(db=db, config=config)

        users = db.get_all_users()
        if not users:
            raise RuntimeError("Aucun utilisateur disponible après génération démo.")

        user_id = None
        user_name = ""
        fp_ref = None
        sound_ref = None

        for user in users:
            candidate_id = int(user["id"])
            candidate_fp = db.get_fingerprint_ref(candidate_id)
            candidate_sound = db.get_sound_ref(candidate_id)
            if candidate_fp is not None and candidate_sound is not None:
                user_id = candidate_id
                user_name = str(user["name"])
                fp_ref = candidate_fp
                sound_ref = candidate_sound
                break

        if user_id is None or fp_ref is None or sound_ref is None:
            raise RuntimeError("Aucune référence complète (empreinte + son) disponible.")

        minutiae_data = json.loads(fp_ref["minutiae_json"])
        minutiae = minutiae_data.get("minutiae", []) if isinstance(minutiae_data, dict) else minutiae_data
        fp_result = match(minutiae, minutiae, threshold=0.7)
        if not fp_result["is_match"]:
            raise RuntimeError("Échec test matching empreinte sur même référence.")

        wav_path = Path(sound_ref["wav_path"])
        if not wav_path.exists():
            raise RuntimeError(f"WAV de démo absent: {wav_path}")

        sample_rate, data = wavfile.read(str(wav_path))
        if data.ndim > 1:
            data = data[:, 0]
        audio = np.asarray(data, dtype=np.float32)
        if np.issubdtype(data.dtype, np.integer):
            audio = audio / 32768.0

        verifier = SpeakerVerifier(config=config)

        # Aligne la référence sonore avec le pipeline courant (important après refactor).
        db.insert("DELETE FROM sound_refs WHERE user_id = ?", (int(user_id),))
        verifier.enroll(user_id=user_id, audio=audio, db=db)

        snd_result = verifier.verify(user_id=user_id, audio=audio, db=db)

        if not snd_result.get("is_match", False):
            raise RuntimeError("Échec test vérification sonore sur référence identique.")

        print("[OK] Demo test réussi")
        print(f"Utilisateur: {user_name} (id={user_id})")
        print(f"Empreinte score: {fp_result['score']:.3f}")
        print(f"Son score: {float(snd_result['score']):.3f}")

    finally:
        db.close()


if __name__ == "__main__":
    run_demo_test()
