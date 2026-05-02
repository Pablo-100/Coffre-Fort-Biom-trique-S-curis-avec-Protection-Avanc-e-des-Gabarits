"""Matching de minuties pour authentification d'empreinte."""

from __future__ import annotations

import json
import math
from typing import Any

from models.watermarking.watermark import BiometricWatermark

MAX_DISTANCE_PX = 20.0
MAX_ANGLE_DIFF_DEG = 15.0

_WATERMARK = BiometricWatermark()


def _angle_diff_deg(a: float, b: float) -> float:
    diff = abs(float(a) - float(b)) % 360.0
    return min(diff, 360.0 - diff)


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _decode_minutiae_payload(raw_payload: str | list | dict | None, user_id: int | None = None) -> tuple[list[dict], bool]:
    """Accepte les minuties brutes ou un JSON tatoué et renvoie (liste, validité)."""
    if raw_payload is None:
        return [], True

    parsed = raw_payload
    if isinstance(raw_payload, str):
        try:
            parsed = json.loads(raw_payload)
        except json.JSONDecodeError:
            return [], False

    if isinstance(parsed, dict) and "minutiae" in parsed:
        expected_user_id = int(user_id) if user_id is not None else int(parsed.get("user_id", 0) or 0)
        if expected_user_id <= 0:
            return [], False

        valid = _WATERMARK.verify_minutiae_watermark(
            json.dumps(parsed, ensure_ascii=False),
            expected_user_id,
        )
        minutiae = parsed.get("minutiae")
        return (minutiae if isinstance(minutiae, list) else [], valid)

    if isinstance(parsed, list):
        return parsed, True

    return [], False


def match(
    ref: list,
    query: list,
    threshold: float = 0.7,
    max_distance_px: float = MAX_DISTANCE_PX,
    max_angle_diff_deg: float = MAX_ANGLE_DIFF_DEG,
) -> dict:
    """Compare deux listes de minuties et renvoie score + décision MATCH/NO MATCH."""
    if not ref or not query:
        return {
            "score": 0.0,
            "matched": 0,
            "total_ref": len(ref) if ref else 0,
            "total_query": len(query) if query else 0,
            "is_match": False,
        }

    matched = 0
    used_ref_indexes: set[int] = set()

    for q in query:
        qx = _to_float(q.get("x"))
        qy = _to_float(q.get("y"))
        qa = _to_float(q.get("angle"))
        qt = str(q.get("type", ""))

        best_idx = None
        best_dist = float("inf")

        for idx, r in enumerate(ref):
            if idx in used_ref_indexes:
                continue

            rx = _to_float(r.get("x"))
            ry = _to_float(r.get("y"))
            dist = math.hypot(qx - rx, qy - ry)
            if dist < best_dist:
                best_dist = dist
                best_idx = idx

        if best_idx is None:
            continue

        candidate = ref[best_idx]
        same_type = str(candidate.get("type", "")) == qt
        angle_diff = _angle_diff_deg(_to_float(candidate.get("angle")), qa)

        if (
            best_dist <= max_distance_px
            and angle_diff <= max_angle_diff_deg
            and same_type
        ):
            matched += 1
            used_ref_indexes.add(best_idx)

    denom = max(len(ref), len(query))
    score = matched / denom if denom > 0 else 0.0

    return {
        "score": float(score),
        "matched": int(matched),
        "total_ref": len(ref),
        "total_query": len(query),
        "is_match": bool(score >= threshold),
    }


def authenticate(
    user_id,
    query_minutiae,
    db,
    threshold: float = 0.7,
    max_distance_px: float = MAX_DISTANCE_PX,
    max_angle_diff_deg: float = MAX_ANGLE_DIFF_DEG,
) -> dict:
    """Charge la référence utilisateur en DB, compare, log et renvoie le résultat."""
    if db.count_recent_auth_failures(int(user_id), "fingerprint") >= 3:
        db.log_auth(
            user_id=user_id,
            module="fingerprint",
            result="BLOCKED",
            score=0.0,
        )
        return {
            "score": 0.0,
            "matched": 0,
            "total_ref": 0,
            "total_query": len(query_minutiae) if query_minutiae else 0,
            "is_match": False,
            "blocked": True,
        }

    ref_row = db.get_fingerprint_ref(user_id)
    ref_minutiae: list[dict] = []
    template_valid = True

    if ref_row and ref_row.get("minutiae_json"):
        ref_minutiae, template_valid = _decode_minutiae_payload(ref_row["minutiae_json"], user_id)

    if not template_valid:
        db.log_auth(
            user_id=user_id,
            module="fingerprint",
            result="TEMPLATE_TAMPERED",
            score=0.0,
        )
        return {
            "score": 0.0,
            "matched": 0,
            "total_ref": len(ref_minutiae),
            "total_query": len(query_minutiae) if query_minutiae else 0,
            "is_match": False,
            "tampered": True,
        }

    result = match(
        ref_minutiae,
        query_minutiae,
        threshold=threshold,
        max_distance_px=max_distance_px,
        max_angle_diff_deg=max_angle_diff_deg,
    )
    db.log_auth(
        user_id=user_id,
        module="fingerprint",
        result="MATCH" if result["is_match"] else "NO MATCH",
        score=result["score"],
    )
    return result


if __name__ == "__main__":
    reference = [
        {"x": 100, "y": 120, "type": "T", "angle": 10.0},
        {"x": 150, "y": 180, "type": "B", "angle": 55.0},
    ]
    query = [
        {"x": 102, "y": 118, "type": "T", "angle": 12.0},
        {"x": 170, "y": 150, "type": "B", "angle": 90.0},
    ]

    print("Test local matcher:")
    print(match(reference, query))
