"""Panel Logs: affichage filtrable des authentifications biométriques."""

from __future__ import annotations

from datetime import datetime
import threading
import tkinter as tk
from tkinter import ttk

from .widgets import (
    BG_CARD,
    BG_DARK,
    BG_HOVER,
    DANGER,
    FONT_LABEL,
    FONT_LABEL_BOLD,
    MUTED,
    SUCCESS,
    TEXT,
    AppButton,
    Card,
    ask_confirmation,
)


class LogsPanel(tk.Frame):
    """Affiche l'historique des résultats MATCH / NO MATCH."""

    def __init__(self, parent, db, set_status, refresh_db_stats):
        super().__init__(parent, bg=BG_DARK)
        self.db = db
        self.set_status = set_status
        self.refresh_db_stats = refresh_db_stats

        self.filter_var = tk.StringVar(value="Tous")
        self.count_var = tk.StringVar(value="0 entrées")

        self._build_ui()
        self.refresh_logs()

    def _build_ui(self) -> None:
        wrapper = tk.Frame(self, bg=BG_DARK)
        wrapper.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        controls = Card(wrapper, title="Filtres")
        controls.pack(fill=tk.X, pady=(0, 10))

        row = tk.Frame(controls.body, bg=BG_CARD)
        row.pack(fill=tk.X)

        tk.Label(row, text="Module :", bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(
            side=tk.LEFT
        )

        combo = ttk.Combobox(
            row,
            values=["Tous", "Empreinte", "Son"],
            textvariable=self.filter_var,
            state="readonly",
            width=16,
        )
        combo.pack(side=tk.LEFT, padx=(8, 8))
        combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_logs())

        AppButton(
            row,
            text="🔄 Rafraîchir",
            command=self.refresh_logs,
            bg_color=BG_HOVER,
            fg_color=TEXT,
            hover_color="#2d333b",
        ).pack(side=tk.LEFT)

        table_card = Card(wrapper, title="Historique")
        table_card.pack(fill=tk.BOTH, expand=True)

        columns = ("horodatage", "utilisateur", "module", "resultat", "score")
        self.tree = ttk.Treeview(table_card.body, columns=columns, show="headings", height=14)

        self.tree.heading("horodatage", text="Horodatage")
        self.tree.heading("utilisateur", text="Utilisateur")
        self.tree.heading("module", text="Module")
        self.tree.heading("resultat", text="Résultat")
        self.tree.heading("score", text="Score")

        self.tree.column("horodatage", width=140, stretch=False)
        self.tree.column("utilisateur", width=140, stretch=False)
        self.tree.column("module", width=90, stretch=False)
        self.tree.column("resultat", width=90, stretch=False)
        self.tree.column("score", width=70, stretch=False)

        style = ttk.Style(self)
        style.configure(
            "Treeview",
            background=BG_HOVER,
            fieldbackground=BG_HOVER,
            foreground=TEXT,
            rowheight=24,
            borderwidth=0,
            relief="flat",
            font=FONT_LABEL,
        )
        style.configure(
            "Treeview.Heading",
            background=BG_CARD,
            foreground=TEXT,
            relief="flat",
            font=FONT_LABEL_BOLD,
        )

        self.tree.tag_configure("match", foreground=SUCCESS)
        self.tree.tag_configure("no_match", foreground=DANGER)

        scroll = ttk.Scrollbar(table_card.body, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        footer = tk.Frame(wrapper, bg=BG_DARK)
        footer.pack(fill=tk.X, pady=(10, 0))

        tk.Label(footer, textvariable=self.count_var, bg=BG_DARK, fg=MUTED, font=FONT_LABEL).pack(
            side=tk.LEFT
        )

        AppButton(
            footer,
            text="🗑️ Vider",
            command=self.clear_logs,
            bg_color=DANGER,
            fg_color="#ffffff",
            hover_color="#dc2626",
        ).pack(side=tk.RIGHT)

    def on_show(self) -> None:
        """Hook appelé quand le panel devient visible."""
        self.refresh_logs()

    def refresh_logs(self) -> None:
        """Recharge les lignes selon le filtre actif."""
        self.set_status("Chargement des logs...", level="info")
        selected = self.filter_var.get()

        def _worker() -> None:
            try:
                rows = self._fetch_rows(selected)
                self.after(0, lambda r=rows: self._apply_rows(r))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    def _fetch_rows(self, selected: str) -> list[dict]:
        params: list[str] = []
        where_sql = ""

        if selected == "Empreinte":
            where_sql = "WHERE lower(a.module) IN ('fingerprint', 'fingerprint_v2', 'empreinte')"
        elif selected == "Son":
            where_sql = "WHERE lower(a.module) IN ('son', 'sound')"

        sql = f"""
            SELECT
                a.attempted_at,
                COALESCE(u.name, 'Inconnu') AS user_name,
                a.module,
                a.result,
                a.score
            FROM auth_log a
            LEFT JOIN users u ON u.id = a.user_id
            {where_sql}
            ORDER BY datetime(a.attempted_at) DESC, a.id DESC
            LIMIT 1000
        """

        raw = self.db.query(sql, tuple(params))
        rows: list[dict] = []

        for item in raw:
            module_value = str(item.get("module", "")).lower()
            if module_value in ("fingerprint", "fingerprint_v2", "empreinte"):
                module_label = "Empreinte"
            elif module_value in ("son", "sound"):
                module_label = "Son"
            else:
                module_label = str(item.get("module", "-"))

            score = float(item.get("score") or 0.0)
            score_pct = int(round(max(0.0, min(1.0, score)) * 100.0))

            rows.append(
                {
                    "horodatage": self._fmt_dt(item.get("attempted_at")),
                    "utilisateur": str(item.get("user_name", "Inconnu")),
                    "module": module_label,
                    "resultat": str(item.get("result", "-")).upper(),
                    "score": f"{score_pct}%",
                }
            )

        return rows

    def _apply_rows(self, rows: list[dict]) -> None:
        for child in self.tree.get_children():
            self.tree.delete(child)

        for row in rows:
            result = row["resultat"]
            tags = ()
            if result == "MATCH":
                tags = ("match",)
            elif result == "NO MATCH":
                tags = ("no_match",)

            self.tree.insert(
                "",
                tk.END,
                values=(
                    row["horodatage"],
                    row["utilisateur"],
                    row["module"],
                    row["resultat"],
                    row["score"],
                ),
                tags=tags,
            )

        self.count_var.set(f"{len(rows)} entrées")
        self.set_status("Logs mis à jour.", level="success")

    def clear_logs(self) -> None:
        """Supprime auth_log et sound_log après confirmation."""
        confirmed = ask_confirmation(self, "Voulez-vous vraiment vider les logs ?", "Confirmation")
        if not confirmed:
            return

        def _worker() -> None:
            try:
                self.db.insert("DELETE FROM auth_log")
                self.db.insert("DELETE FROM sound_log")
                self.after(0, self.refresh_logs)
                self.after(0, self.refresh_db_stats)
                self.after(0, lambda: self.set_status("Logs supprimés.", level="warning"))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda msg=message: self.set_status(msg, level="error"))

        threading.Thread(target=_worker, daemon=True).start()

    @staticmethod
    def _fmt_dt(raw_value) -> str:
        if not raw_value:
            return "-"
        try:
            dt = datetime.fromisoformat(str(raw_value))
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return str(raw_value)
