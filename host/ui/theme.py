from tkinter import ttk


def configure_theme(root):
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    root.configure(background="#101923")
    style.configure(
        ".",
        background="#182636",
        foreground="#ebf2fa",
        fieldbackground="#22354a",
        troughcolor="#0f1923",
        bordercolor="#31445a",
        lightcolor="#31445a",
        darkcolor="#31445a",
    )
    style.configure("TNotebook.Tab", padding=(12, 7))
    style.configure("TButton", padding=(6, 5))
    style.configure("Horizontal.TProgressbar", background="#39cf99")
    style.map("TNotebook.Tab", background=[("selected", "#185f56"), ("active", "#31445a")])
    style.map("TButton", background=[("active", "#265277")])
    style.map("TCheckbutton", background=[("active", "#24425b")])
    style.map("TCombobox", fieldbackground=[("readonly", "#22354a")], foreground=[("readonly", "#ebf2fa")])
    style.configure("TScale", background="#4dd8a9")
