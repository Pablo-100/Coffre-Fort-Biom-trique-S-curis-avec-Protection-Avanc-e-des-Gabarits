"""Panel Paramètres: seuils, audio et maintenance DB."""

from __future__ import annotations

import json
import os
from pathlib import Path
import threading
import tkinter as tk
import webbrowser

from .widgets import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BG_HOVER,
    DANGER,
    FONT_LABEL,
    FONT_MONO,
    MUTED,
    TEXT,
    AppButton,
    Card,
    ask_confirmation,
)


class SettingsPanel(tk.Frame):
    """Configuration runtime de l'application biométrique."""

    def __init__(self, parent, db, config: dict, set_status, refresh_db_stats):
        super().__init__(parent, bg=BG_DARK)
        self.db = db
        self.config = config
        self.set_status = set_status
        self.refresh_db_stats = refresh_db_stats

        fp_cfg = self.config.get("fingerprint", {})
        snd_cfg = self.config.get("sound", {})
        db_cfg = self.config.get("db", {})
        v2_cfg = fp_cfg.get("v2_scanner", {})

        self.fp_threshold_var = tk.DoubleVar(value=float(fp_cfg.get("threshold", 0.7)))
        self.fp_threshold_lbl = tk.StringVar(value=f"{self.fp_threshold_var.get():.2f}")
        self.fp_distance_var = tk.IntVar(value=int(fp_cfg.get("max_distance_px", 20)))
        self.fp_angle_var = tk.IntVar(value=int(fp_cfg.get("max_angle_diff_deg", 15)))
        self.fp_v2_port_var = tk.StringVar(value=str(v2_cfg.get("port", "COM3")))
        try:
            v2_baudrate = int(v2_cfg.get("baudrate", 115200))
        except (TypeError, ValueError):
            v2_baudrate = 115200
        self.fp_v2_baud_var = tk.IntVar(value=v2_baudrate)
        self.fp_v2_auto_var = tk.BooleanVar(value=bool(v2_cfg.get("auto_detect", True)))

        self.snd_threshold_var = tk.DoubleVar(value=float(snd_cfg.get("verify_threshold", 0.68)))
        self.snd_threshold_lbl = tk.StringVar(value=f"{self.snd_threshold_var.get():.2f}")
        self.snd_enroll_duration_var = tk.IntVar(value=int(snd_cfg.get("enroll_duration", 5)))
        self.snd_verify_duration_var = tk.IntVar(value=int(snd_cfg.get("verify_duration", 3)))
        self.snd_sample_rate_var = tk.StringVar(value=f"{int(snd_cfg.get('sample_rate', 16000))} Hz")

        self.db_path = str(db_cfg.get("path", "data/biometric.db"))
        self.users_var = tk.StringVar(value="--")
        self.logs_var = tk.StringVar(value="--")

        self._build_ui()
        self._refresh_stats()

    def _build_ui(self) -> None:
        wrapper = tk.Frame(self, bg=BG_DARK)
        wrapper.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        top = tk.Frame(wrapper, bg=BG_DARK)
        top.pack(fill=tk.X)

        self._build_fingerprint_card(top)
        self._build_sound_card(top)
        self._build_db_card(wrapper)

        AppButton(
            wrapper,
            text="💾 Sauvegarder",
            command=self.save_config,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
            font=("Segoe UI", 11, "bold"),
            pady=10,
        ).pack(fill=tk.X, pady=(10, 0))

    def _build_fingerprint_card(self, parent) -> None:
        card = Card(parent, title="Empreinte")
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        row1 = tk.Frame(card.body, bg=BG_CARD)
        row1.pack(fill=tk.X, pady=(0, 4))
        tk.Label(row1, text="Seuil matching", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Label(row1, textvariable=self.fp_threshold_lbl, bg=BG_CARD, fg=TEXT, font=FONT_MONO).pack(
            side=tk.RIGHT
        )

        tk.Scale(
            card.body,
            from_=0.0,
            to=1.0,
            resolution=0.01,
            orient=tk.HORIZONTAL,
            variable=self.fp_threshold_var,
            command=self._on_fp_threshold_changed,
            bg=BG_CARD,
            fg=TEXT,
            troughcolor=BG_HOVER,
            activebackground=ACCENT,
            highlightthickness=0,
        ).pack(fill=tk.X, pady=(0, 10))

        row2 = tk.Frame(card.body, bg=BG_CARD)
        row2.pack(fill=tk.X, pady=(0, 8))
        tk.Label(row2, text="Distance max px", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Spinbox(
            row2,
            from_=5,
            to=50,
            textvariable=self.fp_distance_var,
            width=8,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row3 = tk.Frame(card.body, bg=BG_CARD)
        row3.pack(fill=tk.X)
        tk.Label(row3, text="Angle max degrés", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Spinbox(
            row3,
            from_=5,
            to=45,
            textvariable=self.fp_angle_var,
            width=8,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row4 = tk.Frame(card.body, bg=BG_CARD)
        row4.pack(fill=tk.X, pady=(8, 8))
        tk.Label(row4, text="Port scanner V2", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Entry(
            row4,
            textvariable=self.fp_v2_port_var,
            width=10,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row5 = tk.Frame(card.body, bg=BG_CARD)
        row5.pack(fill=tk.X, pady=(0, 8))
        tk.Label(row5, text="Baudrate V2", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Spinbox(
            row5,
            from_=9600,
            to=921600,
            increment=100,
            textvariable=self.fp_v2_baud_var,
            width=10,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row6 = tk.Frame(card.body, bg=BG_CARD)
        row6.pack(fill=tk.X)
        tk.Checkbutton(
            row6,
            text="Auto-détection du port V2",
            variable=self.fp_v2_auto_var,
            bg=BG_CARD,
            fg=TEXT,
            selectcolor=BG_HOVER,
            activebackground=BG_CARD,
            activeforeground=TEXT,
            font=FONT_LABEL,
            anchor="w",
        ).pack(side=tk.LEFT)

    def _build_sound_card(self, parent) -> None:
        card = Card(parent, title="Son")
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))

        row1 = tk.Frame(card.body, bg=BG_CARD)
        row1.pack(fill=tk.X, pady=(0, 4))
        tk.Label(row1, text="Seuil vérification", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Label(row1, textvariable=self.snd_threshold_lbl, bg=BG_CARD, fg=TEXT, font=FONT_MONO).pack(
            side=tk.RIGHT
        )

        tk.Scale(
            card.body,
            from_=0.0,
            to=1.0,
            resolution=0.01,
            orient=tk.HORIZONTAL,
            variable=self.snd_threshold_var,
            command=self._on_snd_threshold_changed,
            bg=BG_CARD,
            fg=TEXT,
            troughcolor=BG_HOVER,
            activebackground=ACCENT,
            highlightthickness=0,
        ).pack(fill=tk.X, pady=(0, 10))

        row2 = tk.Frame(card.body, bg=BG_CARD)
        row2.pack(fill=tk.X, pady=(0, 8))
        tk.Label(row2, text="Durée enrôlement (sec)", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(
            side=tk.LEFT
        )
        tk.Spinbox(
            row2,
            from_=1,
            to=15,
            textvariable=self.snd_enroll_duration_var,
            width=8,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row3 = tk.Frame(card.body, bg=BG_CARD)
        row3.pack(fill=tk.X, pady=(0, 8))
        tk.Label(row3, text="Durée vérification (sec)", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(
            side=tk.LEFT
        )
        tk.Spinbox(
            row3,
            from_=1,
            to=10,
            textvariable=self.snd_verify_duration_var,
            width=8,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
        ).pack(side=tk.RIGHT)

        row4 = tk.Frame(card.body, bg=BG_CARD)
        row4.pack(fill=tk.X)
        tk.Label(row4, text="Sample rate", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        tk.Label(row4, textvariable=self.snd_sample_rate_var, bg=BG_CARD, fg=MUTED, font=FONT_MONO).pack(
            side=tk.RIGHT
        )

    def _build_db_card(self, parent) -> None:
        card = Card(parent, title="Base de données")
        card.pack(fill=tk.X, pady=(10, 0))

        path_row = tk.Frame(card.body, bg=BG_CARD)
        path_row.pack(fill=tk.X, pady=(0, 8))

        tk.Label(path_row, text="Chemin DB", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)

        db_entry = tk.Entry(
            path_row,
            readonlybackground=BG_HOVER,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            font=FONT_MONO,
            width=48,
        )
        db_entry.insert(0, self.db_path)
        db_entry.configure(state="readonly")
        db_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))

        AppButton(
            path_row,
            text="📂 Ouvrir dossier",
            command=self.open_db_folder,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.RIGHT)

        stats = tk.Frame(card.body, bg=BG_CARD)
        stats.pack(fill=tk.X, pady=(0, 10))

        tk.Label(stats, text="Nb users", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).grid(
            row=0, column=0, sticky="w"
        )
        tk.Label(stats, textvariable=self.users_var, bg=BG_CARD, fg=MUTED, font=FONT_MONO).grid(
            row=0, column=1, sticky="w", padx=(8, 0)
        )

        tk.Label(stats, text="Nb logs", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).grid(
            row=1, column=0, sticky="w"
        )
        tk.Label(stats, textvariable=self.logs_var, bg=BG_CARD, fg=MUTED, font=FONT_MONO).grid(
            row=1, column=1, sticky="w", padx=(8, 0)
        )

        AppButton(
            card.body,
            text="🗑️ Réinitialiser DB",
            command=self.reset_db,
            bg_color=DANGER,
            fg_color="#ffffff",
            hover_color="#dc2626",
        ).pack(anchor="e")

    def on_show(self) -> None:
        """Hook appelé lors de l'affichage du panel."""
        self._refresh_stats()

    def _on_fp_threshold_changed(self, _value: str) -> None:
        self.fp_threshold_lbl.set(f"{self.fp_threshold_var.get():.2f}")

    def _on_snd_threshold_changed(self, _value: str) -> None:
        self.snd_threshold_lbl.set(f"{self.snd_threshold_var.get():.2f}")

    def _refresh_stats(self) -> None:
        """Recharge les statistiques de la base sans bloquer l'UI."""

        def _worker() -> None:
            try:
                users_rows = self.db.query("SELECT COUNT(*) AS total FROM users")
                auth_rows = self.db.query("SELECT COUNT(*) AS total FROM auth_log")
                snd_rows = self.db.query("SELECT COUNT(*) AS total FROM sound_log")

                users = int(users_rows[0]["total"]) if users_rows else 0
                logs = int(auth_rows[0]["total"]) + int(snd_rows[0]["total"])

                self.after(0, lambda: self.users_var.set(str(users)))
                self.after(0, lambda: self.logs_var.set(str(logs)))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    def open_db_folder(self) -> None:
        """Ouvre le dossier contenant la base SQLite."""
        target = Path(self.db_path).resolve().parent
        try:
            if os.name == "nt":
                os.startfile(str(target))
            else:
                webbrowser.open(target.as_uri())
        except Exception as exc:
            self.set_status(f"Erreur ouverture dossier: {exc}", level="error")

    def reset_db(self) -> None:
        """Réinitialise les tables métier après confirmation."""
        ok = ask_confirmation(
            self,
            "Cette action supprime utilisateurs, références et logs. Continuer ?",
            "Confirmation",
        )
        if not ok:
            return

        self.set_status("Réinitialisation DB en cours...", level="warning")

        def _worker() -> None:
            try:
                self.db.insert("DELETE FROM fingerprint_refs")
                self.db.insert("DELETE FROM sound_refs")
                self.db.insert("DELETE FROM auth_log")
                self.db.insert("DELETE FROM sound_log")
                self.db.insert("DELETE FROM users")

                self.after(0, self._refresh_stats)
                self.after(0, self.refresh_db_stats)
                self.after(0, lambda: self.set_status("DB réinitialisée.", level="success"))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    def save_config(self) -> None:
        """Sauvegarde les paramètres dans config.json."""
        try:
            self.config.setdefault("fingerprint", {})
            self.config.setdefault("sound", {})
            self.config.setdefault("db", {})

            self.config["fingerprint"]["threshold"] = round(float(self.fp_threshold_var.get()), 2)
            self.config["fingerprint"]["max_distance_px"] = int(self.fp_distance_var.get())
            self.config["fingerprint"]["max_angle_diff_deg"] = int(self.fp_angle_var.get())
            self.config["fingerprint"].setdefault("minutiae_border", 10)
            self.config["fingerprint"]["v2_scanner"] = {
                "port": self.fp_v2_port_var.get().strip() or "COM3",
                "baudrate": int(self.fp_v2_baud_var.get()),
                "auto_detect": bool(self.fp_v2_auto_var.get()),
            }

            self.config["sound"]["sample_rate"] = 16000
            self.config["sound"]["chunk_size"] = int(self.chunk_size_default())
            self.config["sound"]["enroll_duration"] = int(self.snd_enroll_duration_var.get())
            self.config["sound"]["verify_duration"] = int(self.snd_verify_duration_var.get())
            self.config["sound"]["verify_threshold"] = round(float(self.snd_threshold_var.get()), 2)
            self.config["sound"].setdefault("model_dir", "models/speechbrain_ecapa")
            self.config["sound"].setdefault("pre_emphasis", 0.97)

            self.config["db"]["path"] = self.db_path

            Path("config.json").write_text(
                json.dumps(self.config, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self.set_status("Paramètres sauvegardés.", level="success")
        except Exception as exc:
            self.set_status(f"Erreur sauvegarde config: {exc}", level="error")

    def chunk_size_default(self) -> int:
        """Valeur par défaut chunk_size si absente."""
        value = int(self.config.get("sound", {}).get("chunk_size", 1024))
        return value if value > 0 else 1024
