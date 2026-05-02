"""Panel coffre-fort biométrique: chiffrement et déchiffrement de fichiers."""

from __future__ import annotations

import json
from datetime import datetime
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from models.watermarking.watermark import BiometricWatermark
from modules.vault.biometric_vault import BiometricFileVault
from .widgets import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BG_HOVER,
    BORDER,
    DANGER,
    FONT_LABEL,
    FONT_MONO,
    FONT_MONO_SMALL,
    MUTED,
    SUCCESS,
    TEXT,
    AppButton,
    Card,
    center_window,
)


class VaultPanel(tk.Frame):
    """Interface simple du coffre-fort biométrique."""

    WATERMARK_SECRET = "biometric_system_2025"

    def __init__(self, parent, db, set_status, refresh_db_stats):
        super().__init__(parent, bg=BG_DARK)
        self.db = db
        self.set_status = set_status
        self.refresh_db_stats = refresh_db_stats

        self.watermarker = BiometricWatermark()
        self.vault = BiometricFileVault(secret_key=self.WATERMARK_SECRET)

        self.user_map: dict[str, int] = {}
        self.operation_history: list[dict[str, str]] = []
        self.template_info_var = tk.StringVar(value="Aucun gabarit sélectionné.")
        self.source_path_var = tk.StringVar(value="Fichier source: --")
        self.package_path_var = tk.StringVar(value="Paquet coffre-fort: --")
        self.result_var = tk.StringVar(value="Prêt.")

        self._build_ui()
        self._load_users()

    def on_show(self) -> None:
        self._load_users()

    def _build_ui(self) -> None:
        wrapper = tk.Frame(self, bg=BG_DARK)
        wrapper.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        top = Card(wrapper, title="Sélection du gabarit")
        top.pack(fill=tk.X, pady=(0, 10))

        row = tk.Frame(top.body, bg=BG_CARD)
        row.pack(fill=tk.X)

        tk.Label(row, text="👤 Utilisateur :", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(side=tk.LEFT)
        self.user_combo = ttk.Combobox(row, state="readonly")
        self.user_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))
        self.user_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_template_status())

        AppButton(
            row,
            text="🔄",
            command=self._load_users,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.RIGHT)

        tk.Label(top.body, textvariable=self.template_info_var, bg=BG_CARD, fg=MUTED, font=FONT_MONO).pack(
            anchor="w", pady=(8, 0)
        )

        middle = tk.Frame(wrapper, bg=BG_DARK)
        middle.pack(fill=tk.BOTH, expand=True)

        enc_card = Card(middle, title="🔒 Chiffrement AES-256")
        enc_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        tk.Label(enc_card.body, textvariable=self.source_path_var, bg=BG_CARD, fg=MUTED, font=FONT_LABEL).pack(anchor="w")
        AppButton(
            enc_card.body,
            text="📁 Choisir le fichier",
            command=self._pick_source_file,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(fill=tk.X, pady=(8, 8))

        AppButton(
            enc_card.body,
            text="🔐 Chiffrer le fichier",
            command=self._encrypt_selected_file,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
        ).pack(fill=tk.X)

        tk.Label(
            enc_card.body,
            text="Le fichier chiffré est exporté dans un conteneur JSON .vault.json.",
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
            wraplength=320,
            justify=tk.LEFT,
        ).pack(anchor="w", pady=(8, 0))

        dec_card = Card(middle, title="📂 Déchiffrement")
        dec_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))

        tk.Label(dec_card.body, textvariable=self.package_path_var, bg=BG_CARD, fg=MUTED, font=FONT_LABEL).pack(anchor="w")
        AppButton(
            dec_card.body,
            text="📦 Choisir le paquet",
            command=self._pick_package_file,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(fill=tk.X, pady=(8, 8))

        AppButton(
            dec_card.body,
            text="🗝 Déchiffrer le fichier",
            command=self._decrypt_selected_file,
            bg_color=SUCCESS,
            fg_color="#ffffff",
            hover_color="#0f766e",
        ).pack(fill=tk.X)

        tk.Label(
            dec_card.body,
            text="Le déchiffrement refuse automatiquement les templates modifiés ou invalides.",
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_LABEL,
            wraplength=320,
            justify=tk.LEFT,
        ).pack(anchor="w", pady=(8, 0))

        bottom = Card(wrapper, title="Résultat")
        bottom.pack(fill=tk.X, pady=(10, 0))

        tk.Label(bottom.body, textvariable=self.result_var, bg=BG_CARD, fg=TEXT, font=FONT_MONO).pack(anchor="w")

        history_card = Card(wrapper, title="Historique d'opérations")
        history_card.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        toolbar = tk.Frame(history_card.body, bg=BG_CARD)
        toolbar.pack(fill=tk.X, pady=(0, 8))

        AppButton(
            toolbar,
            text="📋 Rapport",
            command=self._open_history_report,
            bg_color=ACCENT,
            fg_color="#ffffff",
            hover_color="#1d4ed8",
        ).pack(side=tk.LEFT)

        AppButton(
            toolbar,
            text="🧹 Vider",
            command=self._clear_history,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.LEFT, padx=(8, 0))

        self.history_text = tk.Text(
            history_card.body,
            height=8,
            bg=BG_CARD,
            fg=TEXT,
            insertbackground=TEXT,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=FONT_MONO_SMALL,
            wrap=tk.WORD,
        )
        self.history_text.pack(fill=tk.BOTH, expand=True)
        self.history_text.configure(state="disabled")

    def _load_users(self) -> None:
        try:
            users = self.db.get_all_users()
        except Exception as exc:
            self.user_combo["values"] = []
            self.template_info_var.set(f"Erreur chargement utilisateurs: {exc}")
            return

        labels: list[str] = []
        self.user_map.clear()
        for row in users:
            label = str(row.get("name", "Utilisateur"))
            labels.append(label)
            self.user_map[label] = int(row["id"])

        self.user_combo["values"] = labels
        if labels and self.user_combo.get() not in labels:
            self.user_combo.set(labels[0])

        self._update_template_status()

    def _selected_user_id(self) -> int | None:
        selected = self.user_combo.get().strip()
        return self.user_map.get(selected)

    def _extract_minutiae_payload(self, payload: str) -> tuple[list[dict], bool]:
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            return [], False

        if isinstance(data, dict) and "minutiae" in data:
            user_id = self._selected_user_id()
            if user_id is None:
                return [], False
            valid = self.watermarker.verify_minutiae_watermark(
                json.dumps(data, ensure_ascii=False),
                int(user_id),
                secret_key=self.WATERMARK_SECRET,
            )
            minutiae = data.get("minutiae")
            return (minutiae if isinstance(minutiae, list) else []), valid

        if isinstance(data, list):
            return data, True

        return [], False

    def _update_template_status(self) -> None:
        user_id = self._selected_user_id()
        if user_id is None:
            self.template_info_var.set("Sélectionnez un utilisateur.")
            return

        ref = self.db.get_fingerprint_ref(user_id)
        if not ref:
            self.template_info_var.set("Aucun gabarit biométrique enregistré pour cet utilisateur.")
            return

        minutiae, valid = self._extract_minutiae_payload(ref.get("minutiae_json", ""))
        if not valid:
            self.template_info_var.set("Gabarit invalide ou altéré. Impossible d'utiliser ce template.")
            return

        self.template_info_var.set(f"Gabarit prêt: {len(minutiae)} minuties, clé dérivée active.")

    def _pick_source_file(self) -> None:
        path = filedialog.askopenfilename(title="Choisir un fichier à chiffrer")
        if path:
            self.source_path_var.set(f"Fichier source: {path}")

    def _pick_package_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Choisir un paquet coffre-fort",
            filetypes=[("Vault JSON", "*.vault.json"), ("JSON", "*.json"), ("Tous", "*.*")],
        )
        if path:
            self.package_path_var.set(f"Paquet coffre-fort: {path}")

    def _append_history(self, operation: str, status: str, details: str) -> None:
        entry = {
            "time": datetime.utcnow().strftime("%H:%M:%S"),
            "operation": operation,
            "status": status,
            "details": details,
        }
        self.operation_history.insert(0, entry)
        self.operation_history = self.operation_history[:12]
        self._refresh_history_view()

    def _refresh_history_view(self) -> None:
        if not hasattr(self, "history_text"):
            return

        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", tk.END)

        if not self.operation_history:
            self.history_text.insert(tk.END, "Aucune opération enregistrée.\n")
        else:
            for entry in self.operation_history:
                line = f"[{entry['time']}] {entry['operation']} - {entry['status']}\n{entry['details']}\n\n"
                self.history_text.insert(tk.END, line)

        self.history_text.configure(state="disabled")

    def _clear_history(self) -> None:
        self.operation_history.clear()
        self._refresh_history_view()
        self.result_var.set("Historique vidé.")
        self.set_status("Historique du coffre vidé.", level="success")

    def _build_report_text(self) -> str:
        selected_user = self.user_combo.get().strip() or "--"
        lines = [
            "Rapport du coffre-fort biométrique",
            "=" * 36,
            f"Utilisateur sélectionné : {selected_user}",
            f"Template : {self.template_info_var.get()}",
            f"Source : {self.source_path_var.get()}",
            f"Paquet : {self.package_path_var.get()}",
            f"Dernier résultat : {self.result_var.get()}",
            f"Opérations historisées : {len(self.operation_history)}",
            "",
        ]

        if self.operation_history:
            lines.append("Dernières opérations :")
            for entry in self.operation_history:
                lines.append(
                    f"- [{entry['time']}] {entry['operation']} / {entry['status']} : {entry['details']}"
                )
        else:
            lines.append("Aucune opération enregistrée.")

        return "\n".join(lines)

    def _open_history_report(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Rapport du coffre-fort")
        dialog.configure(bg=BG_CARD)
        dialog.resizable(False, False)
        center_window(dialog, 720, 460)

        shell = tk.Frame(dialog, bg=BG_CARD)
        shell.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        tk.Label(
            shell,
            text="Rapport d'opérations",
            bg=BG_CARD,
            fg=TEXT,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w")

        text = tk.Text(
            shell,
            bg=BG_CARD,
            fg=TEXT,
            insertbackground=TEXT,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=FONT_MONO_SMALL,
            wrap=tk.WORD,
            height=18,
        )
        text.pack(fill=tk.BOTH, expand=True, pady=(10, 12))
        text.insert(tk.END, self._build_report_text())
        text.configure(state="disabled")

        AppButton(
            shell,
            text="Fermer",
            command=dialog.destroy,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(anchor="e")

    def _encrypt_selected_file(self) -> None:
        user_id = self._selected_user_id()
        if user_id is None:
            messagebox.showwarning("Coffre-fort", "Sélectionnez un utilisateur.")
            return

        source_text = self.source_path_var.get().replace("Fichier source: ", "", 1).strip()
        if not source_text or source_text == "--":
            messagebox.showwarning("Coffre-fort", "Choisissez d'abord un fichier source.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Enregistrer le fichier chiffré",
            defaultextension=".vault.json",
            filetypes=[("Vault JSON", "*.vault.json"), ("JSON", "*.json")],
        )
        if not output_path:
            return

        def _worker() -> None:
            try:
                ref = self.db.get_fingerprint_ref(user_id)
                if not ref or not ref.get("minutiae_json"):
                    raise ValueError("Aucun template biométrique disponible.")

                minutiae, valid = self._extract_minutiae_payload(ref["minutiae_json"])
                if not valid:
                    raise ValueError("Le template biométrique est invalide ou altéré.")

                package_path = self.vault.encrypt_file(source_text, output_path, minutiae)
                self.after(0, lambda: self.result_var.set(f"Fichier chiffré: {package_path}"))
                self.after(0, lambda: self._append_history("Chiffrement", "Succès", f"{source_text} -> {package_path}"))
                self.after(0, lambda: self.set_status("Fichier chiffré avec succès.", level="success"))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self._append_history("Chiffrement", "Erreur", msg))
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    def _decrypt_selected_file(self) -> None:
        user_id = self._selected_user_id()
        if user_id is None:
            messagebox.showwarning("Coffre-fort", "Sélectionnez un utilisateur.")
            return

        package_text = self.package_path_var.get().replace("Paquet coffre-fort: ", "", 1).strip()
        if not package_text or package_text == "--":
            messagebox.showwarning("Coffre-fort", "Choisissez d'abord un paquet coffre-fort.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Enregistrer le fichier déchiffré",
            defaultextension="",
        )
        if not output_path:
            return

        def _worker() -> None:
            try:
                ref = self.db.get_fingerprint_ref(user_id)
                if not ref or not ref.get("minutiae_json"):
                    raise ValueError("Aucun template biométrique disponible.")

                minutiae, valid = self._extract_minutiae_payload(ref["minutiae_json"])
                if not valid:
                    raise ValueError("Le template biométrique est invalide ou altéré.")

                restored_path = self.vault.decrypt_file(package_text, output_path, minutiae)
                self.after(0, lambda: self.result_var.set(f"Fichier déchiffré: {restored_path}"))
                self.after(0, lambda: self._append_history("Déchiffrement", "Succès", f"{package_text} -> {restored_path}"))
                self.after(0, lambda: self.set_status("Fichier déchiffré avec succès.", level="success"))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self._append_history("Déchiffrement", "Erreur", msg))
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()