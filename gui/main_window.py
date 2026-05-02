"""Fenêtre principale Tkinter: header, sidebar, panels et statusbar."""

from __future__ import annotations

from datetime import datetime
import tkinter as tk

from .fp_panel import FingerprintPanel
from .logs_panel import LogsPanel
from .settings_panel import SettingsPanel
from .snd_panel import SoundPanel
from .vault_panel import VaultPanel
from .widgets import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BORDER,
    FONT_LABEL,
    FONT_LABEL_BOLD,
    FONT_SUBTITLE,
    FONT_TITLE,
    MUTED,
    SUCCESS,
    TEXT,
    center_window,
    SidebarButton,
    StatusDot,
)


class MainWindow:
    """Construit et pilote toute l'application GUI."""

    def __init__(self, root: tk.Tk, db, config: dict, voice_embedder=None):
        self.root = root
        self.db = db
        self.config = config
        self.voice_embedder = voice_embedder

        self.nav_buttons: dict[str, SidebarButton] = {}
        self.panels: dict[str, tk.Frame] = {}
        self.active_panel = "fingerprint"

        self.status_message_var = tk.StringVar(value="Prêt")
        self.status_level = "success"

        self.header_clock_var = tk.StringVar(value="--:--:--")
        self.status_clock_var = tk.StringVar(value="--:--:--")
        self.db_stats_var = tk.StringVar(value="DB: -- users | -- logs")

        self._configure_window()
        self._build_layout()
        self._build_header()
        self._build_statusbar()
        self._build_body()

        self.show_panel("fingerprint")
        self.refresh_db_stats()
        self._tick_time()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_window(self) -> None:
        self.root.title("Système Biométrique V1 + V2")
        self.root.configure(bg=BG_DARK)
        center_window(self.root, 1100, 700)
        self.root.resizable(False, False)

    def _build_layout(self) -> None:
        self.header = tk.Frame(
            self.root,
            bg=BG_CARD,
            height=60,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.header.pack(side=tk.TOP, fill=tk.X)
        self.header.pack_propagate(False)

        self.body = tk.Frame(self.root, bg=BG_DARK)
        self.body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.statusbar = tk.Frame(
            self.root,
            bg="#0a0e17",
            height=28,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.statusbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.statusbar.pack_propagate(False)

    def _build_header(self) -> None:
        left = tk.Frame(self.header, bg=BG_CARD)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=14)

        tk.Label(
            left,
            text="🔬",
            bg=BG_CARD,
            fg=TEXT,
            font=("Segoe UI", 18, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 8))

        titles = tk.Frame(left, bg=BG_CARD)
        titles.pack(side=tk.LEFT, fill=tk.Y)

        tk.Label(
            titles,
            text="Système Biométrique",
            bg=BG_CARD,
            fg=TEXT,
            font=FONT_TITLE,
        ).pack(anchor="w")

        tk.Label(
            titles,
            text="Empreinte · Son · Scanner V2",
            bg=BG_CARD,
            fg=MUTED,
            font=FONT_SUBTITLE,
        ).pack(anchor="w")

        right = tk.Frame(self.header, bg=BG_CARD)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=14)

        self.header_clock = tk.Label(
            right,
            textvariable=self.header_clock_var,
            bg=BG_CARD,
            fg=TEXT,
            font=("Consolas", 11, "bold"),
        )
        self.header_clock.pack(side=tk.RIGHT, padx=(10, 0))

        tk.Label(
            right,
            text="V2.0",
            bg=ACCENT,
            fg="#ffffff",
            padx=8,
            pady=2,
            font=FONT_LABEL_BOLD,
        ).pack(side=tk.RIGHT)

    def _build_body(self) -> None:
        self.sidebar = tk.Frame(
            self.body,
            width=200,
            bg=BG_CARD,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        self.content = tk.Frame(self.body, bg=BG_DARK)
        self.content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._build_sidebar_nav()
        self._build_panels()

    def _build_sidebar_nav(self) -> None:
        nav_items = [
            ("fingerprint", "🔏  Empreinte"),
            ("sound", "🎤  Son"),
            ("vault", "🗄️  Coffre-fort"),
            ("logs", "📋  Logs"),
        ]

        for key, label in nav_items:
            item = SidebarButton(
                self.sidebar,
                text=label,
                command=lambda target=key: self.show_panel(target),
            )
            item.pack(fill=tk.X)
            self.nav_buttons[key] = item

        tk.Frame(self.sidebar, bg=BORDER, height=1).pack(fill=tk.X, pady=12, padx=10)

        settings_item = SidebarButton(
            self.sidebar,
            text="⚙️  Paramètres",
            command=lambda: self.show_panel("settings"),
        )
        settings_item.pack(fill=tk.X)
        self.nav_buttons["settings"] = settings_item

    def _build_panels(self) -> None:
        self.panels["fingerprint"] = FingerprintPanel(
            self.content,
            db=self.db,
            config=self.config,
            set_status=self.set_status,
            refresh_db_stats=self.refresh_db_stats,
        )
        self.panels["sound"] = SoundPanel(
            self.content,
            db=self.db,
            config=self.config,
            set_status=self.set_status,
            refresh_db_stats=self.refresh_db_stats,
            voice_embedder=self.voice_embedder,
        )
        self.panels["vault"] = VaultPanel(
            self.content,
            db=self.db,
            set_status=self.set_status,
            refresh_db_stats=self.refresh_db_stats,
        )
        self.panels["logs"] = LogsPanel(
            self.content,
            db=self.db,
            set_status=self.set_status,
            refresh_db_stats=self.refresh_db_stats,
        )
        self.panels["settings"] = SettingsPanel(
            self.content,
            db=self.db,
            config=self.config,
            set_status=self.set_status,
            refresh_db_stats=self.refresh_db_stats,
        )

        for panel in self.panels.values():
            panel.place(relx=0, rely=0, relwidth=1, relheight=1)
            panel.place_forget()

    def _build_statusbar(self) -> None:
        left = tk.Frame(self.statusbar, bg="#0a0e17")
        left.pack(side=tk.LEFT, fill=tk.Y, padx=10)

        self.status_dot = StatusDot(left, size=12)
        self.status_dot.configure(bg="#0a0e17")
        self.status_dot.pack(side=tk.LEFT, pady=6)

        self.status_label = tk.Label(
            left,
            textvariable=self.status_message_var,
            bg="#0a0e17",
            fg=TEXT,
            font=FONT_LABEL,
        )
        self.status_label.pack(side=tk.LEFT, padx=(6, 0))

        self.status_db_label = tk.Label(
            self.statusbar,
            textvariable=self.db_stats_var,
            bg="#0a0e17",
            fg=MUTED,
            font=FONT_LABEL,
        )
        self.status_db_label.pack(side=tk.LEFT, expand=True)

        self.status_clock_label = tk.Label(
            self.statusbar,
            textvariable=self.status_clock_var,
            bg="#0a0e17",
            fg=TEXT,
            font=("Consolas", 10, "bold"),
        )
        self.status_clock_label.pack(side=tk.RIGHT, padx=10)

        self.set_status("Prêt", level="success")

    def show_panel(self, panel_name: str) -> None:
        """Affiche un panel et met à jour l'état de la sidebar."""
        if panel_name not in self.panels:
            return

        for key, button in self.nav_buttons.items():
            button.set_active(key == panel_name)

        for key, panel in self.panels.items():
            if key == panel_name:
                panel.place(relx=0, rely=0, relwidth=1, relheight=1)
                on_show = getattr(panel, "on_show", None)
                if callable(on_show):
                    on_show()
            else:
                panel.place_forget()

        self.active_panel = panel_name

    def refresh_db_stats(self) -> None:
        """Met à jour les compteurs DB dans la statusbar."""
        try:
            users_rows = self.db.query("SELECT COUNT(*) AS total FROM users")
            auth_rows = self.db.query("SELECT COUNT(*) AS total FROM auth_log")
            snd_rows = self.db.query("SELECT COUNT(*) AS total FROM sound_log")

            users = int(users_rows[0]["total"]) if users_rows else 0
            logs = int(auth_rows[0]["total"]) + int(snd_rows[0]["total"])
            self.db_stats_var.set(f"DB: {users} users | {logs} logs")
        except Exception:
            self.db_stats_var.set("DB: indisponible")

    def set_status(self, message: str, level: str = "info") -> None:
        """Met à jour le message de statut global."""
        color_map = {
            "success": SUCCESS,
            "info": ACCENT,
            "error": "#ef4444",
            "warning": "#f59e0b",
        }
        dot_color = color_map.get(level, ACCENT)
        self.status_dot.stop_blink()
        self.status_dot.set_color(dot_color)

        self.status_level = level
        self.status_message_var.set(message)

    def _tick_time(self) -> None:
        now = datetime.now().strftime("%H:%M:%S")
        self.header_clock_var.set(now)
        self.status_clock_var.set(now)

        self.refresh_db_stats()
        self.root.after(1000, self._tick_time)

    def _on_close(self) -> None:
        for panel in self.panels.values():
            shutdown = getattr(panel, "shutdown", None)
            if callable(shutdown):
                shutdown()

        self.db.close()
        self.root.destroy()
