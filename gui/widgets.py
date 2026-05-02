"""Widgets réutilisables et thème visuel pour l'interface Tkinter."""

from __future__ import annotations

import tkinter as tk


BG_DARK = "#0d1117"
BG_CARD = "#161b22"
BG_HOVER = "#21262d"
ACCENT = "#2563eb"
ACCENT_LIGHT = "#38bdf8"
SUCCESS = "#10b981"
DANGER = "#ef4444"
WARNING = "#f59e0b"
TEXT = "#e2e8f0"
MUTED = "#64748b"
BORDER = "#30363d"

FONT_LABEL = ("Segoe UI", 10, "normal")
FONT_LABEL_BOLD = ("Segoe UI", 10, "bold")
FONT_TITLE = ("Segoe UI", 16, "bold")
FONT_SUBTITLE = ("Segoe UI", 9, "normal")
FONT_MONO = ("Consolas", 10, "normal")
FONT_MONO_SMALL = ("Consolas", 9, "normal")


def center_window(window: tk.Toplevel | tk.Tk, width: int, height: int) -> None:
    """Centre une fenêtre sur l'écran."""
    window.update_idletasks()
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    x_pos = int((screen_w - width) / 2)
    y_pos = int((screen_h - height) / 2)
    window.geometry(f"{width}x{height}+{x_pos}+{y_pos}")


class Card(tk.Frame):
    """Carte visuelle avec bordure et titre optionnel."""

    def __init__(
        self,
        master,
        title: str | None = None,
        width: int | None = None,
        height: int | None = None,
        padx: int = 12,
        pady: int = 10,
    ):
        super().__init__(master, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)

        if width is not None:
            self.configure(width=width)
        if height is not None:
            self.configure(height=height)

        if width is not None or height is not None:
            self.pack_propagate(False)

        self.body = tk.Frame(self, bg=BG_CARD)
        self.body.pack(fill=tk.BOTH, expand=True, padx=padx, pady=pady)

        if title:
            self.title_label = tk.Label(
                self.body,
                text=title,
                bg=BG_CARD,
                fg=TEXT,
                font=FONT_LABEL_BOLD,
                anchor="w",
            )
            self.title_label.pack(fill=tk.X, pady=(0, 8))


class AppButton(tk.Button):
    """Bouton avec hover uniforme sur le thème sombre."""

    def __init__(
        self,
        master,
        text: str,
        command=None,
        bg_color: str = BG_HOVER,
        fg_color: str = TEXT,
        hover_color: str | None = None,
        active_bg: str | None = None,
        width: int | None = None,
        height: int = 1,
        font=FONT_LABEL_BOLD,
        padx: int = 10,
        pady: int = 6,
    ):
        self.normal_bg = bg_color
        self.hover_bg = hover_color or BG_HOVER
        self.active_bg = active_bg or self.hover_bg

        super().__init__(
            master,
            text=text,
            command=command,
            bg=bg_color,
            fg=fg_color,
            activebackground=self.active_bg,
            activeforeground=fg_color,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            font=font,
            padx=padx,
            pady=pady,
            highlightthickness=0,
            width=width,
            height=height,
        )

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event=None):
        self.configure(bg=self.hover_bg)

    def _on_leave(self, _event=None):
        self.configure(bg=self.normal_bg)

    def set_colors(self, bg_color: str, fg_color: str, hover_color: str | None = None):
        """Met à jour les couleurs du bouton dynamiquement."""
        self.normal_bg = bg_color
        self.hover_bg = hover_color or bg_color
        self.configure(
            bg=bg_color,
            fg=fg_color,
            activeforeground=fg_color,
            activebackground=self.hover_bg,
        )


class SidebarButton(tk.Frame):
    """Élément de navigation latérale avec indicateur actif."""

    def __init__(self, master, text: str, command):
        super().__init__(master, bg=BG_CARD, height=50)
        self.pack_propagate(False)

        self.indicator = tk.Frame(self, bg=BG_CARD, width=3)
        self.indicator.pack(side=tk.LEFT, fill=tk.Y)

        self.button = AppButton(
            self,
            text=text,
            command=command,
            bg_color=BG_CARD,
            fg_color=TEXT,
            hover_color=BG_HOVER,
            font=("Segoe UI", 11, "bold"),
            padx=14,
            pady=10,
        )
        self.button.configure(anchor="w", justify="left")
        self.button.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    def set_active(self, active: bool) -> None:
        """Active/désactive l'état visuel du bouton."""
        if active:
            self.configure(bg=ACCENT)
            self.indicator.configure(bg="#ffffff")
            self.button.set_colors(bg_color=ACCENT, fg_color="#ffffff", hover_color=ACCENT)
        else:
            self.configure(bg=BG_CARD)
            self.indicator.configure(bg=BG_CARD)
            self.button.set_colors(bg_color=BG_CARD, fg_color=TEXT, hover_color=BG_HOVER)


class StatusDot(tk.Canvas):
    """Pastille d'état avec option de clignotement."""

    def __init__(self, master, size: int = 12):
        super().__init__(
            master,
            width=size,
            height=size,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.size = size
        self.dot = self.create_oval(2, 2, size - 2, size - 2, fill=MUTED, outline=MUTED)
        self._blink_after_id: str | None = None
        self._blink_visible = True
        self._blink_color = SUCCESS

    def set_color(self, color: str) -> None:
        self.itemconfig(self.dot, fill=color, outline=color)

    def start_blink(self, color: str = SUCCESS, interval_ms: int = 550) -> None:
        """Démarre le clignotement de la pastille."""
        self.stop_blink()
        self._blink_color = color
        self._blink_visible = True

        def _blink():
            self._blink_visible = not self._blink_visible
            next_color = self._blink_color if self._blink_visible else BG_CARD
            self.set_color(next_color)
            self._blink_after_id = self.after(interval_ms, _blink)

        _blink()

    def stop_blink(self) -> None:
        """Arrête le clignotement de la pastille."""
        if self._blink_after_id:
            self.after_cancel(self._blink_after_id)
            self._blink_after_id = None


class AnimatedBar(tk.Canvas):
    """Barre de progression custom animée."""

    def __init__(self, master, width: int, height: int = 12, bg_color: str = BORDER):
        super().__init__(
            master,
            width=width,
            height=height,
            bg=bg_color,
            highlightthickness=0,
            bd=0,
        )
        self.width = width
        self.height = height
        self.current_value = 0.0
        self.fill_rect = self.create_rectangle(0, 0, 0, height, fill=ACCENT, outline="")

    def set_value(self, ratio: float, color: str = ACCENT) -> None:
        """Applique immédiatement une valeur entre 0 et 1."""
        value = max(0.0, min(1.0, ratio))
        self.current_value = value
        fill_w = int(self.width * value)
        self.coords(self.fill_rect, 0, 0, fill_w, self.height)
        self.itemconfig(self.fill_rect, fill=color)

    def animate_to(self, ratio: float, color: str = ACCENT, duration_ms: int = 500) -> None:
        """Anime la progression vers une nouvelle valeur."""
        target = max(0.0, min(1.0, ratio))
        start = self.current_value
        steps = max(1, int(duration_ms / 20))

        def _step(index: int = 1):
            progress = index / steps
            value = start + (target - start) * progress
            self.set_value(value, color=color)
            if index < steps:
                self.after(20, _step, index + 1)

        _step()


def _modal_shell(parent, title: str, width: int, height: int) -> tk.Toplevel:
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.configure(bg=BG_CARD)
    dialog.resizable(False, False)
    center_window(dialog, width, height)
    dialog.transient(parent)
    dialog.grab_set()
    return dialog


def ask_text_dialog(parent, title: str, label: str) -> str | None:
    """Affiche un dialog texte simple et renvoie la valeur saisie."""
    dialog = _modal_shell(parent, title=title, width=300, height=150)

    result: dict[str, str | None] = {"value": None}

    tk.Label(dialog, text=label, bg=BG_CARD, fg=TEXT, font=FONT_LABEL).pack(
        anchor="w",
        padx=16,
        pady=(14, 6),
    )

    value_var = tk.StringVar()
    entry = tk.Entry(
        dialog,
        textvariable=value_var,
        bg=BG_HOVER,
        fg=TEXT,
        insertbackground=TEXT,
        relief=tk.FLAT,
        highlightthickness=1,
        highlightbackground=BORDER,
        font=FONT_LABEL,
    )
    entry.pack(fill=tk.X, padx=16, pady=(0, 10))
    entry.focus_set()

    buttons = tk.Frame(dialog, bg=BG_CARD)
    buttons.pack(fill=tk.X, padx=16, pady=(0, 12))

    def _confirm():
        text = value_var.get().strip()
        result["value"] = text if text else None
        dialog.destroy()

    def _cancel():
        dialog.destroy()

    AppButton(
        buttons,
        text="✅ Confirmer",
        command=_confirm,
        bg_color=ACCENT,
        fg_color="#ffffff",
        hover_color="#1d4ed8",
    ).pack(side=tk.LEFT)

    AppButton(
        buttons,
        text="❌ Annuler",
        command=_cancel,
        bg_color=BG_HOVER,
        fg_color=TEXT,
        hover_color="#2d333b",
    ).pack(side=tk.RIGHT)

    entry.bind("<Return>", lambda _e: _confirm())
    dialog.wait_window()
    return result["value"]


def ask_confirmation(parent, message: str, title: str = "Confirmation") -> bool:
    """Affiche un dialog de confirmation et renvoie True/False."""
    dialog = _modal_shell(parent, title=title, width=350, height=150)
    decision = {"ok": False}

    row = tk.Frame(dialog, bg=BG_CARD)
    row.pack(fill=tk.BOTH, expand=True, padx=16, pady=(12, 8))

    tk.Label(
        row,
        text="⚠️",
        bg=BG_CARD,
        fg=WARNING,
        font=("Segoe UI", 18, "bold"),
    ).pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(
        row,
        text=message,
        bg=BG_CARD,
        fg=TEXT,
        justify="left",
        wraplength=260,
        font=FONT_LABEL,
    ).pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    buttons = tk.Frame(dialog, bg=BG_CARD)
    buttons.pack(fill=tk.X, padx=16, pady=(0, 12))

    def _confirm():
        decision["ok"] = True
        dialog.destroy()

    def _cancel():
        dialog.destroy()

    AppButton(
        buttons,
        text="Confirmer",
        command=_confirm,
        bg_color=DANGER,
        fg_color="#ffffff",
        hover_color="#dc2626",
    ).pack(side=tk.LEFT)

    AppButton(
        buttons,
        text="Annuler",
        command=_cancel,
        bg_color=BG_HOVER,
        fg_color=TEXT,
        hover_color="#2d333b",
    ).pack(side=tk.RIGHT)

    dialog.wait_window()
    return bool(decision["ok"])
