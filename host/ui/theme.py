from tkinter import ttk


def configure_theme(root, light=False):
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure("TButton", padding=(6, 5))
    style.configure("Horizontal.TProgressbar", background="#39cf99")
    style.configure("TScale", background="#4dd8a9")
    bg, fg, field, accent, hover = (
        ("#edf3f7", "#163147", "#ffffff", "#106859", "#d0e5ee")
        if light
        else ("#182636", "#ebf2fa", "#22354a", "#52dfb1", "#265277")
    )
    root.configure(background=bg)
    style.configure(
        ".",
        background=bg,
        foreground=fg,
        fieldbackground=field,
        troughcolor=field,
        bordercolor=hover,
        lightcolor=hover,
        darkcolor=hover,
    )
    style.configure("Heading.TLabel", foreground=accent, font=("Arial", 13, "bold"))
    style.configure("TNotebook.Tab", padding=(6, 7))
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#185f56"), ("active", hover)],
        foreground=[("disabled", "#8195a5"), ("selected", "#ffffff")],
    )
    style.map("TButton", background=[("active", hover)])
    style.map("TCheckbutton", background=[("active", hover)])
    style.map("TCombobox", fieldbackground=[("readonly", field)], foreground=[("readonly", fg)])
    style.layout("Studio.TNotebook.Tab", [])
    style.configure("Active.TButton", background="#166559", foreground="white", font=("Arial", 10, "bold"))
    style.map("Active.TButton", background=[("active", "#197669")], foreground=[("active", "white")])
