"""Shared look for every window: colours, fonts and styled widgets."""
import tkinter as tk
from tkinter import ttk

# ---------------- COLOURS ----------------
BG = "#f4f6fb"          # window background
CARD = "#ffffff"        # cards / panels
BORDER = "#e5e7eb"
TEXT = "#111827"
MUTED = "#6b7280"
PRIMARY = "#2563eb"
PRIMARY_DARK = "#1d4ed8"
PRIMARY_LIGHT = "#eff4ff"
GREEN = "#16a34a"
GREEN_DARK = "#15803d"
RED = "#dc2626"
RED_DARK = "#b91c1c"
SIDEBAR = "#0f172a"     # dark panels
SIDEBAR_MUTED = "#94a3b8"

FONT = "Segoe UI"


def font(size=10, weight="normal"):
    return (FONT, size, weight)


# ---------------- WINDOWS ----------------
def make_window(title, width, height, resizable=False):
    """Creates a centred window with the app background."""
    win = tk.Tk()
    win.title(title)
    win.configure(bg=BG)
    win.resizable(resizable, resizable)
    win.update_idletasks()
    # Never bigger than the screen (leave room for the title bar and taskbar)
    width = min(width, win.winfo_screenwidth() - 40)
    height = min(height, win.winfo_screenheight() - 100)
    x = (win.winfo_screenwidth() - width) // 2
    y = max(0, (win.winfo_screenheight() - height) // 2 - 30)
    win.geometry(f"{width}x{height}+{x}+{y}")
    style_ttk(win)
    return win


def auth_layout(win, heading, subheading, badge=None):
    """Two-panel layout: blue brand panel on the left, white form panel on the right.
    Returns the form frame to put fields into."""
    left = tk.Frame(win, bg=PRIMARY, width=300)
    left.pack(side="left", fill="y")
    left.pack_propagate(False)

    inner = tk.Frame(left, bg=PRIMARY)
    inner.place(relx=0.5, rely=0.45, anchor="center")
    tk.Label(inner, text="\U0001F441", bg=PRIMARY, fg="white", font=font(38)).pack()
    tk.Label(inner, text="Attention Monitor", bg=PRIMARY, fg="white",
             font=font(18, "bold")).pack(pady=(6, 2))
    tk.Label(inner, text="Smart exam monitoring with\nlive attention tracking",
             bg=PRIMARY, fg="#dbe7ff", font=font(10), justify="center").pack()
    if badge:
        tk.Label(inner, text=badge, bg="white", fg=PRIMARY, font=font(10, "bold"),
                 padx=14, pady=5).pack(pady=(22, 0))

    right = tk.Frame(win, bg=CARD)
    right.pack(side="left", fill="both", expand=True)
    form = tk.Frame(right, bg=CARD)
    form.place(relx=0.5, rely=0.5, anchor="center", width=320)

    tk.Label(form, text=heading, bg=CARD, fg=TEXT, font=font(19, "bold")).pack(anchor="w")
    tk.Label(form, text=subheading, bg=CARD, fg=MUTED, font=font(10),
             wraplength=320, justify="left").pack(anchor="w", pady=(2, 18))
    return form


# ---------------- BUTTONS ----------------
_BUTTON_KINDS = {
    #            bg        hover          fg
    "primary": (PRIMARY, PRIMARY_DARK, "white"),
    "success": (GREEN, GREEN_DARK, "white"),
    "danger": (RED, RED_DARK, "white"),
    "secondary": ("#eef0f4", "#e2e5eb", TEXT),
    "dark": ("#1e293b", "#334155", "white"),
}


def button(parent, text, command, kind="primary", width=None, size=10, pady=8, padx=16):
    bg, hover, fg = _BUTTON_KINDS[kind]
    b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                  activebackground=hover, activeforeground=fg, relief="flat", bd=0,
                  font=font(size, "bold"), cursor="hand2", pady=pady, padx=padx)
    if width:
        b.config(width=width)
    b.bind("<Enter>", lambda e: b.config(bg=hover) if str(b["state"]) != "disabled" else None)
    b.bind("<Leave>", lambda e: b.config(bg=bg))
    return b


def link(parent, text, command, bg=CARD, fg=PRIMARY, size=9):
    """A text-only button that looks like a link."""
    l = tk.Label(parent, text=text, bg=bg, fg=fg, font=font(size, "bold"), cursor="hand2")
    l.bind("<Button-1>", lambda e: command())
    l.bind("<Enter>", lambda e: l.config(font=(FONT, size, "bold underline")))
    l.bind("<Leave>", lambda e: l.config(font=font(size, "bold")))
    return l


# ---------------- INPUTS ----------------
def field(parent, label, show=None, bg=CARD):
    """Label + bordered entry that turns blue when focused. Returns the Entry."""
    tk.Label(parent, text=label, bg=bg, fg=TEXT, font=font(9, "bold")).pack(anchor="w")
    box = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=BORDER,
                   highlightcolor=PRIMARY)
    box.pack(fill="x", pady=(4, 12))
    entry = tk.Entry(box, relief="flat", bd=0, bg=bg, fg=TEXT, font=font(11),
                     insertbackground=TEXT, show=show or "")
    entry.pack(side="left", fill="x", expand=True, padx=10, ipady=7)

    entry.bind("<FocusIn>", lambda e: box.config(highlightbackground=PRIMARY, highlightthickness=2))
    entry.bind("<FocusOut>", lambda e: box.config(highlightbackground=BORDER, highlightthickness=1))

    if show:  # password: add a Show / Hide toggle
        def toggle():
            hidden = entry.cget("show") != ""
            entry.config(show="" if hidden else show)
            toggle_lbl.config(text="Hide" if hidden else "Show")
        toggle_lbl = tk.Label(box, text="Show", bg=bg, fg=MUTED, font=font(8, "bold"), cursor="hand2")
        toggle_lbl.pack(side="right", padx=8)
        toggle_lbl.bind("<Button-1>", lambda e: toggle())
    return entry


# ---------------- TTK (tables, tabs, scrollbars) ----------------
def style_ttk(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                rowheight=32, font=font(10), borderwidth=0)
    s.configure("Treeview.Heading", background="#f1f3f7", foreground=MUTED,
                font=font(9, "bold"), relief="flat", padding=(6, 8))
    s.map("Treeview.Heading", background=[("active", "#e8ebf1")])
    s.map("Treeview", background=[("selected", PRIMARY_LIGHT)],
          foreground=[("selected", PRIMARY_DARK)])

    s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    s.configure("TNotebook.Tab", background=BG, foreground=MUTED, font=font(10, "bold"),
                padding=(18, 9), borderwidth=0)
    s.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", PRIMARY)])

    s.configure("Vertical.TScrollbar", background="#d6dae2", troughcolor=CARD,
                borderwidth=0, arrowsize=12)


def stat_card(parent, label, color=PRIMARY):
    """Small dashboard card. Returns the value Label so it can be updated."""
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    card.pack(side="left", fill="x", expand=True, padx=6)
    tk.Frame(card, bg=color, height=3).pack(fill="x")
    value = tk.Label(card, text="0", bg=CARD, fg=TEXT, font=font(20, "bold"))
    value.pack(anchor="w", padx=16, pady=(10, 0))
    tk.Label(card, text=label.upper(), bg=CARD, fg=MUTED, font=font(8, "bold")).pack(
        anchor="w", padx=16, pady=(0, 12))
    return value
