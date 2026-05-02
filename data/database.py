"""Accès SQLite centralisé pour le système biométrique."""

from __future__ import annotations

from datetime import datetime
import hashlib
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any


class Database:
    """Wrapper SQLite thread-safe avec helpers métier."""

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.conn: sqlite3.Connection | None = None
        self._lock = RLock()

    def connect(self) -> sqlite3.Connection:
        """Connecte SQLite et active les clés étrangères."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        return self.conn

    def create_tables(self) -> None:
        """Crée les tables demandées et applique une migration légère si nécessaire."""
        with self._lock:
            cursor = self._cursor()

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at TEXT
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS fingerprint_refs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    image_path TEXT,
                    minutiae_json TEXT NOT NULL,
                    created_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS sound_refs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    features_json TEXT NOT NULL,
                    wav_path TEXT,
                    mode TEXT NOT NULL DEFAULT 'enroll',
                    enrolled_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS sound_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    label TEXT,
                    score REAL,
                    result TEXT,
                    detected_at TEXT,
                    entry_signature TEXT
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    module TEXT,
                    result TEXT,
                    score REAL,
                    attempted_at TEXT,
                    entry_signature TEXT
                )
                """
            )

            self.conn.commit()

            # Migration douce: certaines anciennes versions utilisaient confidence au lieu de score.
            self._ensure_columns(
                "sound_refs",
                {
                    "mode": "TEXT NOT NULL DEFAULT 'enroll'",
                },
            )

            self._ensure_columns(
                "sound_log",
                {
                    "user_id": "INTEGER",
                    "score": "REAL",
                    "result": "TEXT",
                    "detected_at": "TEXT",
                    "entry_signature": "TEXT",
                },
            )

            self._ensure_columns(
                "auth_log",
                {
                    "user_id": "INTEGER",
                    "module": "TEXT",
                    "result": "TEXT",
                    "score": "REAL",
                    "attempted_at": "TEXT",
                    "entry_signature": "TEXT",
                },
            )

            self.conn.commit()

    def insert(self, table: str, data_dict: dict | Any = None) -> int:
        """Insert générique par table, avec compatibilité legacy SQL brut."""
        with self._lock:
            cursor = self._cursor()
            try:
                if isinstance(data_dict, dict):
                    if not data_dict:
                        raise ValueError("data_dict ne peut pas être vide.")
                    cols = list(data_dict.keys())
                    placeholders = ", ".join(["?"] * len(cols))
                    col_sql = ", ".join(cols)
                    sql = f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})"
                    params = tuple(data_dict[col] for col in cols)
                    cursor.execute(sql, params)
                else:
                    # Compatibilité avec l'ancien code: insert("SQL", params_tuple)
                    params = () if data_dict is None else data_dict
                    cursor.execute(table, params)

                self.conn.commit()
                return int(cursor.lastrowid)
            except sqlite3.Error as exc:
                self.conn.rollback()
                raise RuntimeError(f"Erreur SQL insert: {exc}") from exc

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        """Exécute un SELECT et retourne une liste de dictionnaires."""
        with self._lock:
            cursor = self._cursor()
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
            except sqlite3.Error as exc:
                raise RuntimeError(f"Erreur SQL query: {exc}") from exc

    def get_fingerprint_ref(self, user_id: int) -> dict | None:
        """Retourne la dernière référence empreinte de l'utilisateur."""
        rows = self.query(
            """
            SELECT id, user_id, image_path, minutiae_json, created_at
            FROM fingerprint_refs
            WHERE user_id = ?
            ORDER BY datetime(created_at) DESC, id DESC
            LIMIT 1
            """,
            (int(user_id),),
        )
        return rows[0] if rows else None

    def get_sound_ref(self, user_id: int) -> dict | None:
        """Retourne la dernière référence sonore de l'utilisateur."""
        rows = self.query(
            """
            SELECT id, user_id, features_json, wav_path, mode, enrolled_at
            FROM sound_refs
            WHERE user_id = ?
            ORDER BY datetime(enrolled_at) DESC, id DESC
            LIMIT 1
            """,
            (int(user_id),),
        )
        return rows[0] if rows else None

    def get_sound_refs(self, user_id: int, limit: int = 5) -> list[dict]:
        """Retourne les dernières références sonores de l'utilisateur."""
        safe_limit = max(1, int(limit))
        return self.query(
            """
            SELECT id, user_id, features_json, wav_path, mode, enrolled_at
            FROM sound_refs
            WHERE user_id = ?
            ORDER BY datetime(enrolled_at) DESC, id DESC
            LIMIT ?
            """,
            (int(user_id), safe_limit),
        )

    def save_sound_ref(self, user_id: int, features_json: str, wav_path: str, mode: str = "enroll") -> int:
        """Sauvegarde une nouvelle référence sonore pour l'utilisateur."""
        return self.insert(
            "sound_refs",
            {
                "user_id": int(user_id),
                "features_json": str(features_json),
                "wav_path": str(wav_path),
                "mode": str(mode),
                "enrolled_at": datetime.utcnow().isoformat(),
            },
        )

    def log_auth(self, user_id: int | None, module: str, result: str, score: float) -> None:
        """Écrit une tentative d'authentification dans auth_log."""
        attempted_at = datetime.utcnow().isoformat()
        self.insert(
            "auth_log",
            {
                "user_id": int(user_id) if user_id is not None else None,
                "module": str(module),
                "result": str(result),
                "score": float(score),
                "attempted_at": attempted_at,
                "entry_signature": self.build_log_signature(
                    user_id=user_id,
                    module=module,
                    result=result,
                    score=score,
                    timestamp=attempted_at,
                ),
            },
        )

    def count_recent_auth_failures(
        self,
        user_id: int,
        module: str,
        window_minutes: int = 5,
    ) -> int:
        """Compte les échecs récents pour déclencher un lockout simple."""
        cutoff = datetime.utcnow().timestamp() - (max(1, window_minutes) * 60)
        rows = self.query(
            """
            SELECT COUNT(*) AS total
            FROM auth_log
            WHERE user_id = ?
              AND module = ?
              AND result IN ('NO MATCH', 'TEMPLATE_TAMPERED')
              AND strftime('%s', attempted_at) >= ?
            """,
            (int(user_id), str(module), str(int(cutoff))),
        )
        return int(rows[0]["total"]) if rows else 0

    def build_log_signature(
        self,
        *,
        user_id: int | None,
        module: str,
        result: str,
        score: float,
        timestamp: str,
    ) -> str:
        """Construit une signature d'intégrité pour les logs d'audit."""
        payload = f"{user_id}:{module}:{result}:{float(score):.6f}:{timestamp}:biometric_system_2025"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get_all_users(self) -> list[dict]:
        """Retourne tous les utilisateurs triés par id."""
        return self.query("SELECT id, name, created_at FROM users ORDER BY id")

    def close(self) -> None:
        """Ferme la connexion SQLite."""
        with self._lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None

    def _ensure_columns(self, table: str, required: dict[str, str]) -> None:
        """Ajoute les colonnes manquantes sans casser les anciennes bases."""
        existing_cols = {
            row["name"]
            for row in self.query(f"PRAGMA table_info({table})")
        }
        cursor = self._cursor()
        for col_name, col_type in required.items():
            if col_name not in existing_cols:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")

    def _cursor(self) -> sqlite3.Cursor:
        if self.conn is None:
            raise RuntimeError("Base non connectée. Appelez connect() avant utilisation.")
        return self.conn.cursor()
