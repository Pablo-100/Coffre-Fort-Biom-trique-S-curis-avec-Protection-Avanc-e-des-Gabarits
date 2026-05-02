"""Panel Empreinte: chargement image, extraction minuties et matching."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageDraw, ImageTk

from models.watermarking.watermark import BiometricWatermark
from modules.fingerprint.capture_v1 import load_fingerprint_image
from modules.fingerprint.capture_v2 import FingerprintScannerV2
from modules.fingerprint.extract import extract_minutiae
from modules.fingerprint.matcher import authenticate
from modules.fingerprint.preprocess import preprocess
from .widgets import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BG_HOVER,
    BORDER,
    DANGER,
    FONT_LABEL,
    FONT_LABEL_BOLD,
    FONT_MONO,
    MUTED,
    WARNING,
    SUCCESS,
    TEXT,
    AnimatedBar,
    AppButton,
    Card,
    ask_text_dialog,
)


class FingerprintPanel(tk.Frame):
    """Interface complète du module empreinte."""

    WATERMARK_SECRET = "biometric_system_2025"

    def __init__(self, parent, db, config: dict, set_status, refresh_db_stats):
        super().__init__(parent, bg=BG_DARK)
        self.db = db
        self.config = config
        self.set_status = set_status
        self.refresh_db_stats = refresh_db_stats

        self.current_image_path: str | None = None
        self.current_original: np.ndarray | None = None
        self.current_processed: np.ndarray | None = None
        self.current_minutiae: list[dict] = []
        
        self.v2_scanner = FingerprintScannerV2(port="COM3", baudrate=115200)
        self.is_scanning_v2 = False

        self.user_map: dict[str, int] = {}
        self.input_photo = None
        self.processed_photo = None

        self.minutiae_count_var = tk.StringVar(value="0 minuties détectées")
        self.score_var = tk.StringVar(value="Score: --")
        self.watermarker = BiometricWatermark()

        self._build_ui()
        self._load_users()
        self._draw_processed_placeholder()
        self._reset_result_state()

    def on_show(self) -> None:
        """Hook appelé lors de l'affichage du panel."""
        self._load_users()

    def _build_ui(self) -> None:
        wrapper = tk.Frame(self, bg=BG_DARK)
        wrapper.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        left_col = tk.Frame(wrapper, bg=BG_DARK, width=420)
        left_col.pack(side=tk.LEFT, fill=tk.Y)
        left_col.pack_propagate(False)

        right_col = tk.Frame(wrapper, bg=BG_DARK)
        right_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))

        self._build_left_column(left_col)
        self._build_right_column(right_col)

    def _build_left_column(self, parent) -> None:
        input_card = Card(parent, title="Image d'Entrée")
        input_card.pack(fill=tk.X, pady=(0, 10))

        self.input_canvas = tk.Canvas(
            input_card.body,
            width=280,
            height=280,
            bg="#0a0e17",
            highlightbackground=BORDER,
            highlightthickness=1,
            relief=tk.FLAT,
            bd=0,
        )
        self.input_canvas.pack(anchor="center")
        self._draw_input_placeholder()

        AppButton(
            input_card.body,
            text="📁  Charger image empreinte",
            command=self._on_load_image,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
            font=("Segoe UI", 11, "bold"),
            pady=8,
        ).pack(fill=tk.X, pady=(10, 0))
        AppButton(
            input_card.body,
            text="ðŸ“¡ Scanner ESP32 (COM3)",
            command=self._on_scan_v2,
            bg_color=SUCCESS,
            fg_color="#ffffff",
            hover_color="#059669",
            font=("Segoe UI", 11, "bold"),
            pady=8,
        ).pack(fill=tk.X, pady=(5, 0))
        preprocess_card = Card(parent, title="Prétraitement")
        preprocess_card.pack(fill=tk.X)

        tk.Label(
            preprocess_card.body,
            text="Squelette & Minuties",
            bg=BG_CARD,
            fg=TEXT,
            font=FONT_LABEL_BOLD,
        ).pack(anchor="w")

        self.processed_canvas = tk.Canvas(
            preprocess_card.body,
            width=280,
            height=120,
            bg="#0a0e17",
            highlightbackground=BORDER,
            highlightthickness=1,
            relief=tk.FLAT,
            bd=0,
        )
        self.processed_canvas.pack(anchor="center", pady=(6, 6))

        tk.Label(
            preprocess_card.body,
            textvariable=self.minutiae_count_var,
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(anchor="w")

    def _build_right_column(self, parent) -> None:
        identify_card = Card(parent, title="Identification")
        identify_card.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            identify_card.body,
            text="Utilisateur de référence :",
            bg=BG_CARD,
            fg=TEXT,
            font=FONT_LABEL,
        ).pack(anchor="w")

        combo_row = tk.Frame(identify_card.body, bg=BG_CARD)
        combo_row.pack(fill=tk.X, pady=(6, 0))

        self.user_combo = ttk.Combobox(combo_row, state="readonly")
        self.user_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        AppButton(
            combo_row,
            text="➕ Nouvel utilisateur",
            command=self._on_new_user,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
            font=FONT_LABEL,
            padx=8,
            pady=5,
        ).pack(side=tk.LEFT, padx=(8, 0))

        result_card = Card(parent, title="Résultat de comparaison")
        result_card.pack(fill=tk.X, pady=(0, 10))

        self.result_zone = tk.Frame(
            result_card.body,
            height=140,
            bg=BG_HOVER,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.result_zone.pack(fill=tk.X)
        self.result_zone.pack_propagate(False)

        self.result_main = tk.Label(
            self.result_zone,
            text="En attente...",
            bg=BG_HOVER,
            fg=MUTED,
            font=("Segoe UI", 24, "bold"),
        )
        self.result_main.pack(pady=(25, 4))

        self.result_sub = tk.Label(
            self.result_zone,
            text="",
            bg=BG_HOVER,
            fg=MUTED,
            font=("Consolas", 12, "bold"),
        )
        self.result_sub.pack()

        self.score_bar = AnimatedBar(result_card.body, width=460, height=12, bg_color=BORDER)
        self.score_bar.pack(fill=tk.X, pady=(10, 4))

        tk.Label(
            result_card.body,
            textvariable=self.score_var,
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_MONO,
        ).pack(anchor="w")

        actions = tk.Frame(parent, bg=BG_DARK)
        actions.pack(fill=tk.X, pady=(0, 10))

        AppButton(
            actions,
            text="🔍  Comparer",
            command=self._on_compare,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        AppButton(
            actions,
            text="💾  Enregistrer ref",
            command=self._on_save_reference,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)

        AppButton(
            actions,
            text="🗑️  Effacer",
            command=self._clear,
            bg_color=BG_HOVER,
            fg_color=MUTED,
            hover_color="#2d333b",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        details_card = Card(parent, title="Détails minuties")
        details_card.pack(fill=tk.BOTH, expand=True)

        self._build_minutiae_table(details_card.body)

    def _build_minutiae_table(self, parent) -> None:
        headers = ["#", "Type", "X", "Y", "Angle"]
        widths = [40, 60, 70, 70, 90]

        header_row = tk.Frame(parent, bg=BG_CARD)
        header_row.pack(fill=tk.X)
        for idx, text in enumerate(headers):
            tk.Label(
                header_row,
                text=text,
                bg=BG_CARD,
                fg=TEXT,
                font=FONT_LABEL_BOLD,
                width=widths[idx] // 10,
                anchor="w",
            ).grid(row=0, column=idx, sticky="w", padx=4, pady=2)

        self.table_cells: list[list[tk.Label]] = []
        for row_index in range(8):
            bg = BG_HOVER if row_index % 2 == 0 else BG_CARD
            row_frame = tk.Frame(parent, bg=bg)
            row_frame.pack(fill=tk.X)

            cells: list[tk.Label] = []
            for col_index in range(len(headers)):
                lbl = tk.Label(
                    row_frame,
                    text="-",
                    bg=bg,
                    fg=TEXT,
                    font=FONT_MONO,
                    width=widths[col_index] // 10,
                    anchor="w",
                )
                lbl.grid(row=0, column=col_index, sticky="w", padx=4, pady=1)
                cells.append(lbl)

            self.table_cells.append(cells)

    def _draw_input_placeholder(self) -> None:
        self.input_canvas.delete("all")
        self.input_canvas.create_text(
            140,
            125,
            text="🖐",
            fill=MUTED,
            font=("Segoe UI", 30, "bold"),
        )
        self.input_canvas.create_text(
            140,
            170,
            text="Charger une image",
            fill=MUTED,
            font=FONT_LABEL,
        )

    def _draw_processed_placeholder(self) -> None:
        self.processed_canvas.delete("all")
        self.processed_canvas.create_text(
            140,
            58,
            text="Aucun prétraitement",
            fill=MUTED,
            font=FONT_LABEL,
        )

    def _load_users(self) -> None:
        rows = self.db.query("SELECT id, name FROM users ORDER BY id")
        self.user_map.clear()

        values: list[str] = []
        for row in rows:
            text = f"{row['id']} - {row['name']}"
            self.user_map[text] = int(row["id"])
            values.append(text)

        self.user_combo.configure(values=values)
        if values:
            self.user_combo.current(0)

    def _on_new_user(self) -> None:
        name = ask_text_dialog(self, title="Ajouter un utilisateur", label="Nom:")
        if not name:
            return

        try:
            now = datetime.utcnow().isoformat()
            new_id = self.db.insert(
                "INSERT INTO users (name, created_at) VALUES (?, ?)",
                (name, now),
            )
            self._load_users()
            for key, user_id in self.user_map.items():
                if user_id == new_id:
                    self.user_combo.set(key)
                    break
            self.refresh_db_stats()
            self.set_status("Utilisateur ajouté.", level="success")
        except Exception as exc:
            messagebox.showerror("Erreur utilisateur", str(exc))
            self.set_status("Impossible d'ajouter l'utilisateur.", level="error")

    def _on_scan_v2(self) -> None:
        """Déclenché par le bouton Scanner (V2)."""
        if self.is_scanning_v2:
            self.v2_scanner.disconnect()
            self.is_scanning_v2 = False
            self.set_status("Scanner arrêté.", level="info")
            return

        if not self.v2_scanner.connect():
            self.set_status("Impossible de contacter le Scanner sur COM3.", level="error")
            return

        self.is_scanning_v2 = True
        self.set_status("Écoute du Scanner V2 sur COM3...", level="info")

        def handle_v2_message(msg):
            if msg.get("type") == "match":
                matched_id = msg.get("id", -1)
                self.after(0, lambda: self._handle_v2_auth(matched_id))
            elif msg.get("type") == "error":
                self.after(0, lambda: self.set_status("Scanner: Empreinte non reconnue.", level="error"))
            else:
                self.after(0, lambda: self.set_status(f"Scanner V2: {msg.get('raw')}", level="info"))

        self.v2_scanner.start_listening(handle_v2_message)

    def _handle_v2_auth(self, matched_id: int) -> None:
        """Traite une réussite d'authentification du scanner hardware."""
        found_name = "Utilisateur inconnu"
        for name, uid in self.user_map.items():
            if uid == matched_id:
                found_name = name
                break

        # Mettre à jour le panel avec le succès via les widgets existants
        self.score_var.set(f"ID hardware: {matched_id}")
        self.score_bar.animate_to(1.0, color=SUCCESS, duration_ms=500)

        bg = "#0d2b1a"
        self.result_zone.configure(bg=bg)
        self.result_main.configure(
            text=f"✅ Réussite: {found_name}",
            bg=bg,
            fg=SUCCESS,
        )
        self.result_sub.configure(
            text=f"Accès Autorisé (Hardware V2)",
            bg=bg,
            fg=SUCCESS,
        )
        self.set_status(f"Identifié (V2) par ESP32: {found_name}", level="success")

        # Afficher un message dans le canvas d'entrée
        if hasattr(self, 'input_canvas'):
            self.input_canvas.delete("all")
            self.input_canvas.create_text(
                140, 140, text=f"Scan réussi\nID: {matched_id}",
                fill=SUCCESS, justify="center", font=("Segoe UI", 12, "bold")
            )

    def _on_load_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Choisir une empreinte",
            filetypes=[("Images", "*.png *.jpg *.jpeg")],
        )
        if not path:
            return

        self.set_status("Traitement empreinte en cours...", level="info")

        def _worker():
            try:
                original = load_fingerprint_image(path)
                processed = preprocess(original)
                minutiae = extract_minutiae(processed)
                self.after(
                    0,
                    lambda: self._apply_loaded_image(path, original, processed, minutiae),
                )
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Erreur empreinte", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_loaded_image(
        self,
        path: str,
        original: np.ndarray,
        processed: np.ndarray,
        minutiae: list[dict],
    ) -> None:
        self.current_image_path = path
        self.current_original = original
        self.current_processed = processed
        self.current_minutiae = minutiae

        self._render_input_image(original)
        self._render_processed_image(processed, minutiae)
        self._update_minutiae_table(minutiae)

        self.minutiae_count_var.set(f"{len(minutiae)} minuties détectées")
        self._reset_result_state()
        self.set_status("Image empreinte chargée.", level="success")

    def _render_input_image(self, image_array: np.ndarray) -> None:
        pil = Image.fromarray(image_array.astype(np.uint8)).convert("L")
        pil = self._fit_image(pil, 280, 280)
        self.input_photo = ImageTk.PhotoImage(pil.convert("RGB"))

        self.input_canvas.delete("all")
        self.input_canvas.create_image(140, 140, image=self.input_photo)

    def _render_processed_image(self, image_array: np.ndarray, minutiae: list[dict]) -> None:
        pil = Image.fromarray(image_array.astype(np.uint8)).convert("L").convert("RGB")
        src_h, src_w = image_array.shape

        pil = pil.resize((280, 120), getattr(Image, "Resampling", Image).NEAREST)
        draw = ImageDraw.Draw(pil)

        scale_x = 280 / max(src_w, 1)
        scale_y = 120 / max(src_h, 1)

        for item in minutiae:
            px = float(item.get("x", 0)) * scale_x
            py = float(item.get("y", 0)) * scale_y
            color = "#ef4444" if item.get("type") == "T" else "#38bdf8"
            draw.ellipse((px - 1.5, py - 1.5, px + 1.5, py + 1.5), fill=color)

        self.processed_photo = ImageTk.PhotoImage(pil)
        self.processed_canvas.delete("all")
        self.processed_canvas.create_image(140, 60, image=self.processed_photo)

    def _on_compare(self) -> None:
        if not self.current_minutiae:
            messagebox.showwarning("Comparaison", "Chargez une image d'empreinte d'abord.")
            return

        user_id = self._selected_user_id()
        if user_id is None:
            messagebox.showwarning("Comparaison", "Sélectionnez un utilisateur de référence.")
            return

        self.set_status("Comparaison empreinte...", level="info")

        fp_cfg = self.config.get("fingerprint", {})
        threshold = float(fp_cfg.get("threshold", 0.7))
        max_distance = float(fp_cfg.get("max_distance_px", 20))
        max_angle = float(fp_cfg.get("max_angle_diff_deg", 15))

        query = list(self.current_minutiae)

        def _worker():
            try:
                result = authenticate(
                    user_id,
                    query,
                    self.db,
                    threshold=threshold,
                    max_distance_px=max_distance,
                    max_angle_diff_deg=max_angle,
                )
                self.after(0, lambda: self._apply_compare_result(result))
                self.after(0, self.refresh_db_stats)
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Erreur comparaison", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_compare_result(self, result: dict) -> None:
        if result.get("blocked"):
            self.result_zone.configure(bg="#3b2f0b")
            self.result_main.configure(text="⛔ BLOCAGE", bg="#3b2f0b", fg=WARNING)
            self.result_sub.configure(text="Trop d'échecs récents. Réessayez plus tard.", bg="#3b2f0b", fg=WARNING)
            self.score_var.set("Score: 0%")
            self.score_bar.animate_to(0.0, color=WARNING, duration_ms=250)
            self.set_status("Accès temporairement bloqué.", level="warning")
            return

        score = float(result.get("score", 0.0))
        score_pct = int(round(score * 100))
        is_match = bool(result.get("is_match", False))

        if is_match:
            bg = "#0d2b1a"
            fg = SUCCESS
            title = "✅ MATCH"
            level = "success"
        else:
            bg = "#2b0d0d"
            fg = DANGER
            title = "❌ NO MATCH"
            level = "error"

        self.result_zone.configure(bg=bg)
        self.result_main.configure(text=title, bg=bg, fg=fg)
        self.result_sub.configure(text=f"Score : {score_pct}%", bg=bg, fg=fg)

        self.score_var.set(f"Score: {score_pct}%")
        self.score_bar.animate_to(score, color=fg, duration_ms=500)

        self.set_status("Comparaison terminée.", level=level)

    def _on_save_reference(self) -> None:
        if self.current_original is None or not self.current_minutiae:
            messagebox.showwarning("Sauvegarde", "Aucune empreinte valide à enregistrer.")
            return

        user_id = self._selected_user_id()
        if user_id is None:
            messagebox.showwarning("Sauvegarde", "Sélectionnez un utilisateur.")
            return

        self.set_status("Enregistrement référence...", level="info")

        original_copy = self.current_original.copy()
        minutiae_copy = list(self.current_minutiae)

        def _worker():
            try:
                save_dir = Path("data/fingerprints")
                save_dir.mkdir(parents=True, exist_ok=True)

                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_path = save_dir / f"user_{user_id}_{stamp}.png"
                Image.fromarray(original_copy.astype(np.uint8)).save(out_path)

                minutiae_json = self.watermarker.watermark_minutiae_json(
                    minutiae_copy,
                    int(user_id),
                    secret_key=self.WATERMARK_SECRET,
                )

                self.db.insert(
                    """
                    INSERT INTO fingerprint_refs (user_id, image_path, minutiae_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        int(user_id),
                        str(out_path),
                        minutiae_json,
                        datetime.utcnow().isoformat(),
                    ),
                )

                self.after(0, self.refresh_db_stats)
                self.after(
                    0,
                    lambda: self.set_status("Référence empreinte enregistrée.", level="success"),
                )
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Erreur sauvegarde", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _clear(self) -> None:
        self.current_image_path = None
        self.current_original = None
        self.current_processed = None
        self.current_minutiae = []

        self.input_photo = None
        self.processed_photo = None

        self._draw_input_placeholder()
        self._draw_processed_placeholder()
        self._update_minutiae_table([])
        self.minutiae_count_var.set("0 minuties détectées")
        self._reset_result_state()
        self.set_status("Panel empreinte réinitialisé.", level="info")

    def _update_minutiae_table(self, minutiae: list[dict]) -> None:
        preview = minutiae[:8]

        for row_index in range(8):
            if row_index < len(preview):
                item = preview[row_index]
                row_values = [
                    str(row_index + 1),
                    str(item.get("type", "-")),
                    str(item.get("x", "-")),
                    str(item.get("y", "-")),
                    f"{float(item.get('angle', 0.0)):.1f}",
                ]
            else:
                row_values = ["-", "-", "-", "-", "-"]

            for col_index, value in enumerate(row_values):
                self.table_cells[row_index][col_index].configure(text=value)

    def _selected_user_id(self) -> int | None:
        selected = self.user_combo.get().strip()
        return self.user_map.get(selected)

    def _reset_result_state(self) -> None:
        self.result_zone.configure(bg=BG_HOVER)
        self.result_main.configure(text="En attente...", bg=BG_HOVER, fg=MUTED)
        self.result_sub.configure(text="", bg=BG_HOVER, fg=MUTED)
        self.score_var.set("Score: --")
        self.score_bar.set_value(0.0, color=MUTED)

    def _handle_error(self, title: str, exc: Exception) -> None:
        messagebox.showerror(title, str(exc))
        self.set_status(str(exc), level="error")

    @staticmethod
    def _fit_image(image: Image.Image, width: int, height: int) -> Image.Image:
        canvas = Image.new("RGB", (width, height), color=(10, 14, 23))
        resampling = getattr(Image, "Resampling", Image)
        img = image.copy()
        img.thumbnail((width, height), resampling.LANCZOS)
        pos_x = (width - img.width) // 2
        pos_y = (height - img.height) // 2
        canvas.paste(img.convert("RGB"), (pos_x, pos_y))
        return canvas
