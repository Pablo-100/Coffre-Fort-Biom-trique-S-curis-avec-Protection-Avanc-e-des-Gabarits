"""Simulation d'attaque: vol/altération de gabarit et tentative de déchiffrement."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
import tempfile
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.database import Database
from models.watermarking.watermark import BiometricWatermark
from modules.vault.biometric_vault import BiometricFileVault
from scripts.generate_demo_data import generate_demo_data


def _normalize_demo_template(template_payload: str, user_id: int, watermarker: BiometricWatermark) -> tuple[str, list[dict], str]:
    data = json.loads(template_payload)

    if isinstance(data, dict) and "minutiae" in data:
        minutiae = data["minutiae"]
        if not isinstance(minutiae, list):
            raise SystemExit("Le gabarit tatoué est invalide.")
        if watermarker.verify_minutiae_watermark(template_payload, user_id, secret_key="biometric_system_2025"):
            return template_payload, minutiae, "tatoué"

        normalized = watermarker.watermark_minutiae_json(minutiae, user_id, secret_key="biometric_system_2025")
        return normalized, minutiae, "normalisé"

    if isinstance(data, list):
        normalized = watermarker.watermark_minutiae_json(data, user_id, secret_key="biometric_system_2025")
        return normalized, data, "brut"

    raise SystemExit("Le gabarit de demo n'est ni brut ni tatoué.")


def main() -> None:
    config_path = PROJECT_ROOT / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    db_path = config.get("db", {}).get("path", "data/biometric.db")

    db = Database(db_path=db_path)
    db.connect()
    db.create_tables()
    generate_demo_data(db=db, config=config)

    users = db.get_all_users()
    if not users:
        raise SystemExit("Aucun utilisateur de demo disponible.")

    target_user = users[0]
    user_id = int(target_user["id"])

    ref = db.get_fingerprint_ref(user_id)
    if not ref:
        raise SystemExit("Aucun gabarit de demo disponible.")

    watermarker = BiometricWatermark()
    vault = BiometricFileVault()
    template_payload = ref["minutiae_json"]
    template_json, ref_minutiae, template_state = _normalize_demo_template(template_payload, user_id, watermarker)

    print("=== Simulation attaque template ===")
    tampered_payload = json.loads(template_json)
    if isinstance(tampered_payload, dict) and "signature" in tampered_payload:
        tampered_payload["signature"] = "0" * 64
    else:
        raise SystemExit("Le gabarit attendu n'est pas tatoué.")

    tamper_detected = not watermarker.verify_minutiae_watermark(
        json.dumps(tampered_payload, ensure_ascii=False),
        user_id,
        secret_key="biometric_system_2025",
    )

    print(json.dumps({"tamper_detected": tamper_detected}, ensure_ascii=False, indent=2))

    print("\n=== Simulation coffre-fort ===")
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        sample_plain = tmp_path / "secret_payload.txt"
        sample_plain.write_bytes(b"secret payload")

        sample_vault = tmp_path / "secret_payload.vault.json"
        wrong_restore = tmp_path / "restore_failed.bin"

        if not watermarker.verify_minutiae_watermark(template_json, user_id, secret_key="biometric_system_2025"):
            raise SystemExit("Le template de demo n'est pas valide pour le chiffrement.")

        package_path = vault.encrypt_file(sample_plain, sample_vault, ref_minutiae)

        decrypt_success = True
        decrypt_error = None
        try:
            fake_minutiae = [{"x": 999, "y": 999, "type": "T", "angle": 0.0}]
            vault.decrypt_file(sample_vault, wrong_restore, fake_minutiae)
        except Exception as exc:
            decrypt_success = False
            decrypt_error = str(exc)

        report = {
            "generated_at": datetime.utcnow().isoformat(),
            "user_id": user_id,
            "user_name": target_user["name"],
            "template_state": template_state,
            "tamper_detected": tamper_detected,
            "vault_package": str(package_path),
            "decrypt_with_wrong_template": "success" if decrypt_success else "refused",
            "decrypt_error": decrypt_error,
        }

        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()