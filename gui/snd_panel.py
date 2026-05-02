"""Panel Son: speaker verification SpeechBrain (ECAPA-TDNN)."""

from __future__ import annotations

from datetime import datetime
import math
import threading
import tkinter as tk
from tkinter import ttk

import numpy as np

from modules.sound.recorder import SoundRecorder
from modules.sound.verifier import SpeakerVerifier
from .widgets import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BG_HOVER,
    BORDER,
    DANGER,
    FONT_LABEL,
    FONT_MONO,
    MUTED,
    SUCCESS,
    TEXT,
    WARNING,
    AnimatedBar,
    AppButton,
    Card,
    ask_confirmation,
)


class SoundPanel(tk.Frame):
    """Enrolement + verification de locuteur avec quality meter live."""

    def __init__(
        self,
        parent,
        db,
        config: dict,
        set_status,
        refresh_db_stats,
        voice_embedder=None,
    ):
        super().__init__(parent, bg=BG_DARK)
        self.db = db
        self.config = config
        self.set_status = set_status
        self.refresh_db_stats = refresh_db_stats

        snd_cfg = self.config.get("sound", {})
        self.sample_rate = int(snd_cfg.get("sample_rate", 16000))
        self.chunk_size = int(snd_cfg.get("chunk_size", 1024))
        self.enroll_duration = int(snd_cfg.get("enroll_duration", 5))
        self.verify_duration = int(snd_cfg.get("verify_duration", 3))
        self.verify_threshold = float(snd_cfg.get("verify_threshold", 0.75))
        self.pre_emphasis = float(snd_cfg.get("pre_emphasis", 0.97))

        self.recorder = SoundRecorder(
            sample_rate=self.sample_rate,
            channels=1,
            chunk=self.chunk_size,
            pre_emphasis=self.pre_emphasis,
        )
        self.verifier = SpeakerVerifier(config=self.config, embedder=voice_embedder)

        self.user_map: dict[str, int] = {}
        self.device_map: dict[str, int] = {}

        self._busy = False
        self._replace_existing_ref = False
        self._active_capture_mode: str | None = None

        self._noise_floor: float | None = None
        self._rms_smoothed = 0.0

        self.blink_jobs: dict[str, str | None] = {"enroll": None, "verify": None}
        self.spinner_job: str | None = None
        self._spinner_step = 0

        self.countdown_ctx: dict[str, dict] = {}

        self.enroll_status_var = tk.StringVar(value="Statut: En attente...")
        self.verify_hint_var = tk.StringVar(value="")
        self.verify_score_var = tk.StringVar(value="Score de similarite: --")
        self.quality_var = tk.StringVar(value="Qualite : --")
        self.warning_var = tk.StringVar(value="")

        self._build_ui()
        self._load_users()
        self._refresh_devices_async()
        self._set_result_waiting()

    def _build_ui(self) -> None:
        wrapper = tk.Frame(self, bg=BG_DARK)
        wrapper.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        top = Card(wrapper, title="Selection")
        top.pack(fill=tk.X, pady=(0, 10))

        user_row = tk.Frame(top.body, bg=BG_CARD)
        user_row.pack(fill=tk.X, pady=(0, 8))

        tk.Label(user_row, text="👤 Utilisateur :", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(
            side=tk.LEFT
        )
        self.user_combo = ttk.Combobox(user_row, state="readonly")
        self.user_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))
        self.user_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_action_state())

        AppButton(
            user_row,
            text="🔄",
            command=self._load_users,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.RIGHT)

        mic_row = tk.Frame(top.body, bg=BG_CARD)
        mic_row.pack(fill=tk.X)

        tk.Label(mic_row, text="🎧 Micro :", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        self.mic_combo = ttk.Combobox(mic_row, state="readonly")
        self.mic_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))
        self.mic_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_action_state())

        AppButton(
            mic_row,
            text="🔄 Rafraichir",
            command=self._refresh_devices_async,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.RIGHT)

        middle = tk.Frame(wrapper, bg=BG_DARK)
        middle.pack(fill=tk.BOTH, expand=True)

        self._build_enroll_block(middle)
        self._build_verify_block(middle)

        bottom = tk.Frame(wrapper, bg=BG_DARK)
        bottom.pack(fill=tk.X, pady=(10, 0))

        self._build_quality_block(bottom)
        self._build_history_block(bottom)

    def _build_enroll_block(self, parent) -> None:
        card = Card(parent, title="🔴 ENROLEMENT")
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        tk.Label(
            card.body,
            text=f"Duree : {self.enroll_duration} sec",
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(anchor="w")

        self.enroll_btn = AppButton(
            card.body,
            text="🔴 Enregistrer ma voix",
            command=self._start_enroll,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
            font=("Segoe UI", 11, "bold"),
            pady=10,
        )
        self.enroll_btn.pack(fill=tk.X, pady=(8, 8))

        self.enroll_count_canvas = tk.Canvas(
            card.body,
            width=90,
            height=90,
            bg=BG_CARD,
            highlightthickness=0,
            bd=0,
        )
        self.enroll_count_canvas.pack(anchor="center", pady=(2, 8))
        self._init_countdown_canvas(self.enroll_count_canvas, "enroll", self.enroll_duration)

        tk.Label(card.body, text="Waveform", bg=BG_CARD, fg=MUTED, font=FONT_LABEL).pack(anchor="w")
        self.wave_canvas = tk.Canvas(
            card.body,
            height=70,
            bg="#0a0e17",
            highlightbackground=BORDER,
            highlightthickness=1,
            bd=0,
        )
        self.wave_canvas.pack(fill=tk.X, pady=(6, 8))

        tk.Label(
            card.body,
            textvariable=self.enroll_status_var,
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(anchor="w")

    def _build_verify_block(self, parent) -> None:
        card = Card(parent, title="🎤 VERIFICATION")
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))

        tk.Label(
            card.body,
            text=f"Duree : {self.verify_duration} sec",
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(anchor="w")

        self.verify_btn = AppButton(
            card.body,
            text="🎤 Verifier mon identite",
            command=self._start_verify,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
            font=("Segoe UI", 11, "bold"),
            pady=10,
        )
        self.verify_btn.pack(fill=tk.X, pady=(8, 4))

        tk.Label(
            card.body,
            textvariable=self.verify_hint_var,
            bg=BG_CARD,
            fg=WARNING,
            font=FONT_LABEL,
        ).pack(anchor="w", pady=(0, 6))

        self.verify_count_canvas = tk.Canvas(
            card.body,
            width=90,
            height=90,
            bg=BG_CARD,
            highlightthickness=0,
            bd=0,
        )
        self.verify_count_canvas.pack(anchor="center", pady=(2, 8))
        self._init_countdown_canvas(self.verify_count_canvas, "verify", self.verify_duration)

        self.result_zone = tk.Frame(
            card.body,
            bg=BG_HOVER,
            height=145,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.result_zone.pack(fill=tk.X, pady=(2, 8))
        self.result_zone.pack_propagate(False)

        self.result_main = tk.Label(
            self.result_zone,
            text="En attente...",
            bg=BG_HOVER,
            fg=MUTED,
            font=("Segoe UI", 22, "bold"),
        )
        self.result_main.pack(pady=(14, 2))

        self.result_score = tk.Label(
            self.result_zone,
            text="",
            bg=BG_HOVER,
            fg=MUTED,
            font=("Segoe UI", 11, "bold"),
        )
        self.result_score.pack()

        self.result_message = tk.Label(
            self.result_zone,
            text="",
            bg=BG_HOVER,
            fg=TEXT,
            font=("Segoe UI", 10, "italic"),
        )
        self.result_message.pack(pady=(4, 0))

        self.score_bar = AnimatedBar(card.body, width=420, height=10, bg_color=BORDER)
        self.score_bar.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            card.body,
            textvariable=self.verify_score_var,
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_MONO,
        ).pack(anchor="w")

    def _build_quality_block(self, parent) -> None:
        card = Card(parent, title="📊 Indicateur qualite audio", width=420)
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        tk.Label(card.body, text="Niveau RMS", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(anchor="w")
        self.vu_bar = AnimatedBar(card.body, width=360, height=12, bg_color=BORDER)
        self.vu_bar.pack(fill=tk.X, pady=(6, 8))

        tk.Label(
            card.body,
            textvariable=self.quality_var,
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(anchor="w")

        tk.Label(
            card.body,
            textvariable=self.warning_var,
            bg=BG_CARD,
            fg=WARNING,
            font=FONT_LABEL,
        ).pack(anchor="w", pady=(6, 0))

    def _build_history_block(self, parent) -> None:
        card = Card(parent, title="📋 Historique", width=420)
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))

        row = tk.Frame(card.body, bg=BG_CARD)
        row.pack(fill=tk.X)

        self.history_list = tk.Listbox(
            row,
            height=4,
            bg=BG_HOVER,
            fg=TEXT,
            relief=tk.FLAT,
            highlightthickness=0,
            bd=0,
            font=FONT_MONO,
            selectbackground=BG_HOVER,
            activestyle="none",
        )
        self.history_list.pack(side=tk.LEFT, fill=tk.X, expand=True)

        AppButton(
            row,
            text="🗑️ Vider",
            command=self._clear_history,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.RIGHT, padx=(8, 0))

    def _init_countdown_canvas(self, canvas: tk.Canvas, key: str, total: int) -> None:
        circle = canvas.create_oval(7, 7, 83, 83, outline=BORDER, width=2, fill=BG_HOVER)
        arc = canvas.create_arc(
            9,
            9,
            81,
            81,
            start=90,
            extent=0,
            style=tk.ARC,
            outline=ACCENT,
            width=6,
        )
        text = canvas.create_text(
            45,
            45,
            text="--",
            fill=MUTED,
            font=("Consolas", 24, "bold"),
        )
        self.countdown_ctx[key] = {
            "canvas": canvas,
            "circle": circle,
            "arc": arc,
            "text": text,
            "total": max(1, int(total)),
        }

    def on_show(self) -> None:
        """Hook appele quand le panel devient visible."""
        self._load_users()
        self._refresh_devices_async()

    def _load_users(self) -> None:
        rows = self.db.get_all_users()
        values: list[str] = []
        self.user_map.clear()

        for row in rows:
            label = f"{row['id']} - {row['name']}"
            values.append(label)
            self.user_map[label] = int(row["id"])

        self.user_combo.configure(values=values)
        if values:
            self.user_combo.current(0)
        else:
            self.user_combo.set("")

        self._update_action_state()

    def _refresh_devices_async(self) -> None:
        self.set_status("Recherche des microphones...", level="info")

        def _worker() -> None:
            try:
                devices = self.recorder.list_devices()
                self.after(0, lambda d=devices: self._apply_devices(d))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_devices(self, devices: list[dict]) -> None:
        self.device_map.clear()
        values: list[str] = []

        for item in devices:
            label = f"{item['index']} - {item['name']}"
            values.append(label)
            self.device_map[label] = int(item["index"])

        self.mic_combo.configure(values=values)
        if values:
            self.mic_combo.current(0)
            self.set_status(f"{len(values)} micro(s) detecte(s).", level="success")
        else:
            self.mic_combo.set("")
            self.set_status("Aucun microphone detecte.", level="warning")

        self._update_action_state()

    def _selected_user(self) -> tuple[int | None, str]:
        label = self.user_combo.get().strip()
        user_id = self.user_map.get(label)
        user_name = label.split(" - ", 1)[1] if " - " in label else ""
        return user_id, user_name

    def _selected_mic_index(self) -> int | None:
        label = self.mic_combo.get().strip()
        return self.device_map.get(label)

    def _update_action_state(self) -> None:
        user_id, _ = self._selected_user()
        has_user = user_id is not None
        has_mic = self._selected_mic_index() is not None
        has_ref = bool(has_user and self.db.get_sound_ref(int(user_id)) is not None)

        self.enroll_btn.configure(state=tk.NORMAL if has_user and has_mic and not self._busy else tk.DISABLED)
        self.verify_btn.configure(
            state=tk.NORMAL if has_user and has_mic and has_ref and not self._busy else tk.DISABLED
        )

        if has_user and not has_ref:
            self.verify_hint_var.set("⚠️ Aucun voiceprint enregistre")
        else:
            self.verify_hint_var.set("")

    def _start_enroll(self) -> None:
        user_id, user_name = self._selected_user()
        mic_index = self._selected_mic_index()

        if user_id is None or mic_index is None:
            self.set_status("Selectionnez un utilisateur et un micro.", level="warning")
            return

        self._replace_existing_ref = False
        if self.db.get_sound_ref(int(user_id)) is not None:
            ok = ask_confirmation(self, "Un voiceprint existe deja. Remplacer ?", "Confirmation")
            if not ok:
                return
            self._replace_existing_ref = True

        self._busy = True
        self._active_capture_mode = "enroll"
        self._reset_quality_metrics()
        self._update_action_state()

        self.enroll_status_var.set("Statut: Capture en cours...")
        self.warning_var.set("")
        self.set_status(f"Enrolement vocal pour {user_name}...", level="info")

        self.recorder.record_with_countdown(
            mic_index=int(mic_index),
            duration=self.enroll_duration,
            countdown_cb=lambda v: self.after(0, lambda x=v: self._update_countdown("enroll", x)),
            done_cb=lambda audio: self.after(
                0,
                lambda a=audio: self._on_enroll_done(a, int(user_id), user_name, self._replace_existing_ref),
            ),
            frame_cb=lambda frame: self.after(
                0,
                lambda f=frame: self._on_live_frame("enroll", f),
            ),
        )

    def _on_enroll_done(
        self,
        audio: np.ndarray | None,
        user_id: int,
        user_name: str,
        replace_existing: bool,
    ) -> None:
        self._update_countdown("enroll", "--")

        if audio is None:
            self._busy = False
            self._active_capture_mode = None
            self._update_action_state()
            self.enroll_status_var.set("Statut: Echec capture")
            self.set_status(f"Erreur capture: {self.recorder.last_error}", level="error")
            return

        self.enroll_status_var.set("Statut: Extraction du voiceprint...")

        def _worker() -> None:
            try:
                if replace_existing:
                    self.db.insert("DELETE FROM sound_refs WHERE user_id = ?", (int(user_id),))

                result = self.verifier.enroll(user_id=int(user_id), audio=audio, db=self.db)
                self.after(0, lambda r=result: self._finish_enroll(r, user_name))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self._enroll_failed(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_enroll(self, result: dict, user_name: str) -> None:
        self._busy = False
        self._active_capture_mode = None
        self._update_action_state()

        if result.get("success"):
            dim = int(result.get("embedding_dim", 0))
            self.enroll_status_var.set(f"Statut: ✅ Voiceprint enregistre ({dim}D)")
            self.set_status(f"Voiceprint enregistre pour {user_name}.", level="success")
            self.refresh_db_stats()
        else:
            self.enroll_status_var.set("Statut: Echec enrolement")
            self.set_status("Echec enrolement vocal.", level="error")

    def _enroll_failed(self, message: str) -> None:
        self._busy = False
        self._active_capture_mode = None
        self._update_action_state()
        self.enroll_status_var.set("Statut: Echec enrolement")
        self.set_status(message, level="error")

    def _start_verify(self) -> None:
        user_id, user_name = self._selected_user()
        mic_index = self._selected_mic_index()

        if user_id is None or mic_index is None:
            self.set_status("Selectionnez un utilisateur et un micro.", level="warning")
            return

        if self.db.get_sound_ref(int(user_id)) is None:
            self.verify_hint_var.set("⚠️ Enregistrez d abord un voiceprint")
            self.set_status("Aucun voiceprint enregistre.", level="warning")
            return

        self._busy = True
        self._active_capture_mode = "verify"
        self._reset_quality_metrics()
        self._update_action_state()

        self.set_status(f"Verification de locuteur pour {user_name}...", level="info")
        self._set_result_analyzing()

        self.recorder.record_with_countdown(
            mic_index=int(mic_index),
            duration=self.verify_duration,
            countdown_cb=lambda v: self.after(0, lambda x=v: self._update_countdown("verify", x)),
            done_cb=lambda audio: self.after(
                0,
                lambda a=audio: self._on_verify_done(a, int(user_id), user_name),
            ),
            frame_cb=lambda frame: self.after(
                0,
                lambda f=frame: self._on_live_frame("verify", f),
            ),
        )

    def _on_verify_done(self, audio: np.ndarray | None, user_id: int, user_name: str) -> None:
        self._update_countdown("verify", "--")

        if audio is None:
            self._busy = False
            self._active_capture_mode = None
            self._update_action_state()
            self._set_result_waiting()
            self.set_status(f"Erreur capture: {self.recorder.last_error}", level="error")
            return

        def _worker() -> None:
            try:
                result = self.verifier.verify(user_id=int(user_id), audio=audio, db=self.db)
                self.after(0, lambda r=result: self._finish_verify(r, user_name))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self._verify_failed(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_verify(self, result: dict, user_name: str) -> None:
        self._busy = False
        self._active_capture_mode = None
        self._update_action_state()
        self._stop_spinner()

        if "error" in result:
            self.verify_hint_var.set(f"⚠️ {result['error']}")
            self._set_result_waiting()
            self.set_status(str(result["error"]), level="warning")
            return

        if result.get("blocked"):
            self.result_zone.configure(bg="#3b2f0b")
            self.result_main.configure(text="⛔ BLOCAGE", bg="#3b2f0b", fg=WARNING)
            self.result_score.configure(text="Score de similarite : 0%", bg="#3b2f0b", fg=WARNING)
            self.result_message.configure(text="Acces temporairement bloque", bg="#3b2f0b", fg=TEXT)
            self.score_bar.animate_to(0.0, color=WARNING, duration_ms=250)
            self.verify_score_var.set("Score de similarite: 0%")
            self.set_status("Accès temporairement bloqué.", level="warning")
            return

        score = float(result.get("score", 0.0))
        score_pct = int(result.get("score_pct", 0))
        ratio = max(0.0, min(1.0, score))
        is_match = bool(result.get("is_match", False))

        if is_match:
            bg = "#0d2b1a"
            fg = SUCCESS
            self.result_main.configure(text="✅ VOIX RECONNUE", bg=bg, fg=fg)
            self.result_score.configure(text=f"Score de similarite : {score_pct}%", bg=bg, fg=fg)
            self.result_message.configure(text=f"Bienvenue, {user_name} !", bg=bg, fg=TEXT)
            self.score_bar.animate_to(ratio, color=SUCCESS, duration_ms=500)
            status_level = "success"
            icon = "✅"
        else:
            bg = "#2b0d0d"
            fg = DANGER
            self.result_main.configure(text="❌ VOIX NON RECONNUE", bg=bg, fg=fg)
            self.result_score.configure(text=f"Score de similarite : {score_pct}%", bg=bg, fg=fg)
            self.result_message.configure(text="Acces refuse", bg=bg, fg=TEXT)
            self.score_bar.animate_to(ratio, color=DANGER, duration_ms=500)
            status_level = "error"
            icon = "❌"

        self.result_zone.configure(bg=bg)
        self.verify_score_var.set(f"Score de similarite: {score_pct}%")

        now = datetime.now().strftime("%H:%M:%S")
        self.history_list.insert(0, f"{now}  {user_name:<14} {icon}  {score_pct}%")
        while self.history_list.size() > 4:
            self.history_list.delete(tk.END)

        self.refresh_db_stats()
        self.set_status(f"Verification terminee ({score_pct}%).", level=status_level)

    def _verify_failed(self, message: str) -> None:
        self._busy = False
        self._active_capture_mode = None
        self._update_action_state()
        self._stop_spinner()
        self._set_result_waiting()
        self.set_status(message, level="error")

    def _on_live_frame(self, mode: str, frame: np.ndarray) -> None:
        self._update_quality(frame, mode)
        if mode == "enroll":
            self._draw_waveform(frame)

    def _update_quality(self, frame: np.ndarray, mode: str) -> None:
        data = np.asarray(frame, dtype=np.float32).flatten()
        if data.size == 0:
            return

        rms = float(np.sqrt(np.mean(np.square(data))))
        self._rms_smoothed = 0.85 * self._rms_smoothed + 0.15 * rms

        if self._noise_floor is None:
            self._noise_floor = max(1e-5, rms)
        else:
            self._noise_floor = min(self._noise_floor, rms * 0.98 + self._noise_floor * 0.02)
            self._noise_floor = max(1e-5, self._noise_floor)

        snr = 20.0 * math.log10((self._rms_smoothed + 1e-6) / (self._noise_floor + 1e-6))
        vu_ratio = max(0.0, min(1.0, self._rms_smoothed / 0.08))

        if vu_ratio < 0.2:
            color = WARNING
        elif vu_ratio < 0.45:
            color = ACCENT
        else:
            color = SUCCESS

        self.vu_bar.set_value(vu_ratio, color=color)

        if self._rms_smoothed >= 0.012 and snr >= 9.0:
            self.quality_var.set("Qualite : Bonne")
        else:
            self.quality_var.set("Qualite : Faible")

        if mode == "enroll" and self._rms_smoothed < 0.010:
            self.warning_var.set("⚠️ Parlez plus fort !")
        else:
            self.warning_var.set("")

    def _draw_waveform(self, frame: np.ndarray) -> None:
        self.wave_canvas.delete("all")

        width = max(10, int(self.wave_canvas.winfo_width()))
        height = max(10, int(self.wave_canvas.winfo_height()))
        center = height // 2

        self.wave_canvas.create_line(0, center, width, center, fill=BORDER, dash=(4, 3))

        data = np.asarray(frame, dtype=np.float32).flatten()
        if data.size < 2:
            return

        idx = np.linspace(0, data.size - 1, width, dtype=int)
        amp = max(1, center - 3)

        points: list[int] = []
        for x_pos, sample_idx in enumerate(idx):
            value = float(np.clip(data[sample_idx], -1.0, 1.0))
            y_pos = center - int(value * amp)
            points.extend([x_pos, y_pos])

        if len(points) >= 4:
            self.wave_canvas.create_line(points, fill=ACCENT, width=1)

    def _reset_quality_metrics(self) -> None:
        self._noise_floor = None
        self._rms_smoothed = 0.0
        self.quality_var.set("Qualite : --")
        self.warning_var.set("")
        self.vu_bar.set_value(0.0, color=ACCENT)

    def _update_countdown(self, key: str, value: int | str) -> None:
        ctx = self.countdown_ctx[key]
        canvas = ctx["canvas"]
        text_id = ctx["text"]
        arc_id = ctx["arc"]

        self._stop_rec_blink(key)

        if value == "REC":
            canvas.itemconfig(text_id, text="REC", fill="#ffffff")
            canvas.itemconfig(arc_id, extent=-360, outline=DANGER)
            self._start_rec_blink(key)
            return

        if isinstance(value, int):
            total = int(ctx["total"])
            ratio = max(0.0, min(1.0, float(value) / float(total)))
            extent = -360.0 * ratio

            if value >= 3:
                color = ACCENT
            elif value == 2:
                color = WARNING
            else:
                color = DANGER

            canvas.itemconfig(text_id, text=str(value), fill="#ffffff")
            canvas.itemconfig(arc_id, extent=extent, outline=color)
            return

        canvas.itemconfig(text_id, text="--", fill=MUTED)
        canvas.itemconfig(arc_id, extent=0, outline=ACCENT)

    def _start_rec_blink(self, key: str) -> None:
        ctx = self.countdown_ctx[key]
        canvas = ctx["canvas"]
        text_id = ctx["text"]

        def _blink(on: bool = True) -> None:
            color = "#ffffff" if on else "#7f1d1d"
            canvas.itemconfig(text_id, fill=color)
            self.blink_jobs[key] = self.after(300, _blink, not on)

        _blink(True)

    def _stop_rec_blink(self, key: str) -> None:
        job = self.blink_jobs.get(key)
        if job:
            self.after_cancel(job)
            self.blink_jobs[key] = None

    def _set_result_waiting(self) -> None:
        self._stop_spinner()
        self.result_zone.configure(bg=BG_HOVER)
        self.result_main.configure(text="En attente...", bg=BG_HOVER, fg=MUTED)
        self.result_score.configure(text="", bg=BG_HOVER, fg=MUTED)
        self.result_message.configure(text="", bg=BG_HOVER, fg=MUTED)
        self.verify_score_var.set("Score de similarite: --")
        self.score_bar.set_value(0.0, color=MUTED)

    def _set_result_analyzing(self) -> None:
        self._stop_spinner()
        self.result_zone.configure(bg=BG_HOVER)
        self.result_main.configure(text="Analyse", bg=BG_HOVER, fg=TEXT)
        self.result_score.configure(text="Traitement du voiceprint...", bg=BG_HOVER, fg=MUTED)
        self.result_message.configure(text="", bg=BG_HOVER, fg=MUTED)
        self.score_bar.set_value(0.0, color=ACCENT)
        self._spinner_step = 0
        self._tick_spinner()

    def _tick_spinner(self) -> None:
        dots = "." * ((self._spinner_step % 3) + 1)
        self.result_main.configure(text=f"Analyse{dots}")
        self._spinner_step += 1
        self.spinner_job = self.after(250, self._tick_spinner)

    def _stop_spinner(self) -> None:
        if self.spinner_job:
            self.after_cancel(self.spinner_job)
            self.spinner_job = None

    def _clear_history(self) -> None:
        self.history_list.delete(0, tk.END)

    def shutdown(self) -> None:
        """Nettoyage des timers asynchrones du panel."""
        self._stop_rec_blink("enroll")
        self._stop_rec_blink("verify")
        self._stop_spinner()
