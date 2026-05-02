"""Point d entree du systeme biometrique local."""

from __future__ import annotations

import json
from pathlib import Path
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from data.database import Database
from gui.main_window import MainWindow
from gui.widgets import BG_DARK, MUTED, TEXT, center_window
from modules.sound.embedder import VoiceEmbedder
from scripts.generate_demo_data import generate_demo_data


def load_config(path: str = "config.json") -> dict:
    """Charge la configuration JSON locale."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Fichier config introuvable: {config_path}")

    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"config.json invalide: {exc}") from exc


def _create_splash(root: tk.Tk) -> tuple[tk.Toplevel, ttk.Progressbar]:
    splash = tk.Toplevel(root)
    splash.title("Chargement")
    splash.configure(bg=BG_DARK)
    splash.resizable(False, False)
    center_window(splash, 400, 200)

    content = tk.Frame(splash, bg=BG_DARK)
    content.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

    tk.Label(
        content,
        text="🔬",
        bg=BG_DARK,
        fg=TEXT,
        font=("Segoe UI", 28, "bold"),
    ).pack(pady=(0, 6))

    tk.Label(
        content,
        text="Systeme Biometrique",
        bg=BG_DARK,
        fg=TEXT,
        font=("Segoe UI", 16, "bold"),
    ).pack()

    tk.Label(
        content,
        text="Chargement du modele vocal...",
        bg=BG_DARK,
        fg=MUTED,
        font=("Segoe UI", 10, "normal"),
    ).pack(pady=(8, 14))

    progress = ttk.Progressbar(content, mode="indeterminate", length=280)
    progress.pack()
    progress.start(12)

    splash.transient(root)
    splash.grab_set()
    return splash, progress


def _prepare_database(config: dict) -> Database:
    db_path = config.get("db", {}).get("path", "data/biometric.db")
    db = Database(db_path=db_path)
    db.connect()
    db.create_tables()
    Path("data/sound_refs").mkdir(parents=True, exist_ok=True)
    return db


def main() -> None:
    """Initialise DB, charge ECAPA-TDNN, puis lance l interface."""
    config = load_config("config.json")

    try:
        db = _prepare_database(config)
    except Exception as exc:
        raise SystemExit(f"Erreur initialisation DB: {exc}") from exc

    sound_cfg = config.get("sound", {})
    embedder = VoiceEmbedder(
        model_dir=str(sound_cfg.get("model_dir", "models/speechbrain_ecapa")),
        device="cpu",
    )

    root = tk.Tk()
    root.withdraw()

    splash, progress = _create_splash(root)
    state = {"done": False, "error": None}

    def _load_model_worker() -> None:
        try:
            embedder.load_model()
        except Exception as exc:  # pragma: no cover
            state["error"] = exc
        finally:
            state["done"] = True

    threading.Thread(target=_load_model_worker, daemon=True).start()

    def _abort(message: str) -> None:
        try:
            progress.stop()
        except Exception:
            pass

        try:
            splash.destroy()
        except Exception:
            pass

        messagebox.showerror("Erreur", message)
        db.close()
        root.destroy()

    def _poll_model() -> None:
        if not state["done"]:
            root.after(120, _poll_model)
            return

        progress.stop()

        if state["error"] is not None:
            _abort(f"Impossible de charger le modele vocal:\n{state['error']}")
            return

        try:
            if not db.get_all_users():
                print("[INFO] Base vide: generation automatique des donnees de demo...")
                generate_demo_data(db=db, config=config, embedder=embedder)
        except Exception as exc:
            _abort(f"Erreur lors de la generation des donnees demo:\n{exc}")
            return

        splash.destroy()
        root.deiconify()
        MainWindow(root=root, db=db, config=config, voice_embedder=embedder)

    root.after(120, _poll_model)
    root.mainloop()


if __name__ == "__main__":
    main()
