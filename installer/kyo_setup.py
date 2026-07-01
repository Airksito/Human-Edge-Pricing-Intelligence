"""kyo_setup.py — Instalador de Human Edge (un solo HE-Setup.exe).

Copia la app a %LOCALAPPDATA%\\Programs\\Human Edge, crea accesos directos (Escritorio
y Menú Inicio) y la abre. Per-user: no requiere permisos de administrador.

Se empaqueta como HE-Setup.exe con PyInstaller (ver HE-Setup.spec), llevando
la app Human Edge completa adentro como payload (carpeta "HEApp").
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading

APP_NAME = "Human Edge"
EXE_NAME = "HE.exe"
SHORTCUT_NAME = "Human Edge.lnk"
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW para no abrir consolas de PowerShell


def _payload_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "HEApp")


def _install_dir() -> str:
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(root, "Programs", APP_NAME)


def _desktop() -> str:
    return os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "Desktop")


def _start_menu() -> str:
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs") if appdata else ""


def _make_shortcut(lnk: str, target: str, workdir: str) -> None:
    ps = (
        "$w=New-Object -ComObject WScript.Shell;"
        f"$s=$w.CreateShortcut('{lnk}');"
        f"$s.TargetPath='{target}';"
        f"$s.WorkingDirectory='{workdir}';"
        f"$s.IconLocation='{target}';"
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        creationflags=_NO_WINDOW, capture_output=True,
    )


def install(progress=lambda m: None) -> str:
    """Copia la app al directorio de instalación y crea los accesos directos.
    Devuelve la ruta del HE.exe instalado."""
    src = _payload_dir()
    dst = _install_dir()
    if not os.path.isdir(src):
        raise RuntimeError("No se encontró el contenido de la app en el instalador.")

    progress("Copiando archivos…")
    # Limpiar una instalación previa (sin tocar los datos del usuario en HE_data/KYO_data).
    if os.path.isdir(dst):
        for name in os.listdir(dst):
            if name in {"HE_data", "KYO_data"}:
                continue
            path = os.path.join(dst, name)
            try:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except Exception:
                pass
    os.makedirs(dst, exist_ok=True)

    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        tdir = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(tdir, exist_ok=True)
        for f in files:
            shutil.copy2(os.path.join(root, f), os.path.join(tdir, f))

    exe = os.path.join(dst, EXE_NAME)
    progress("Creando accesos directos…")
    try:
        _make_shortcut(os.path.join(_desktop(), SHORTCUT_NAME), exe, dst)
        sm = _start_menu()
        if sm:
            os.makedirs(sm, exist_ok=True)
            _make_shortcut(os.path.join(sm, SHORTCUT_NAME), exe, dst)
    except Exception:
        pass  # los accesos directos son best-effort
    return exe


def launch(exe: str) -> None:
    if not exe or not os.path.exists(exe):
        return
    try:
        os.startfile(exe)  # type: ignore[attr-defined]
    except Exception:
        subprocess.Popen([exe], cwd=os.path.dirname(exe))


# ---- Modo silencioso (CI / sin pantalla): HE_SETUP_SILENT=1 --------------------
def _run_silent() -> None:
    exe = install(lambda m: sys.stdout.write(m + "\n"))
    sys.stdout.write(f"INSTALLED={exe}\n")
    sys.stdout.flush()


def main() -> None:
    if os.environ.get("HE_SETUP_SILENT") == "1" or os.environ.get("KYO_SETUP_SILENT") == "1":
        _run_silent()
        return

    import tkinter as tk
    from tkinter import ttk

    INK = "#0E1726"; WHITE = "#FFFFFF"; GREEN = "#05BE50"; GREEN_D = "#038539"
    MUTED = "#8B98AD"; MUTED2 = "#6B7280"; LINE = "#E6EAF2"

    root = tk.Tk()
    root.title("Instalar Human Edge")
    W, H = 580, 400
    root.configure(bg=WHITE)
    root.resizable(False, False)
    root.update_idletasks()
    x = (root.winfo_screenwidth() - W) // 2
    y = (root.winfo_screenheight() - H) // 3
    root.geometry(f"{W}x{H}+{x}+{y}")
    try:
        root.iconbitmap(os.path.join(getattr(sys, "_MEIPASS", "."), "he.ico"))
    except Exception:
        pass

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("HE.Horizontal.TProgressbar", troughcolor=LINE, background=GREEN,
                    bordercolor=LINE, lightcolor=GREEN, darkcolor=GREEN, thickness=6)

    # --- Banner de marca (izquierda) ---
    banner = tk.Frame(root, bg=INK, width=196, height=H)
    banner.pack(side="left", fill="y"); banner.pack_propagate(False)
    logo = tk.Frame(banner, bg=GREEN, width=58, height=58)
    logo.place(x=30, y=46); logo.pack_propagate(False)
    tk.Label(logo, text="HE", bg=GREEN, fg=WHITE, font=("Segoe UI", 22, "bold")).place(relx=.5, rely=.5, anchor="center")
    tk.Label(banner, text="Human Edge", bg=INK, fg=WHITE, font=("Segoe UI", 19, "bold")).place(x=30, y=120)
    tk.Label(banner, text="PRICING INTELLIGENCE", bg=INK, fg=MUTED, font=("Segoe UI", 8, "bold")).place(x=31, y=153)
    tk.Label(banner, text="Mesa Corporativa", bg=INK, fg=MUTED, font=("Segoe UI", 9)).place(x=30, y=H - 42)

    # --- Panel de instalación (derecha) ---
    pad = tk.Frame(root, bg=WHITE)
    pad.pack(side="left", fill="both", expand=True)
    inner = tk.Frame(pad, bg=WHITE)
    inner.pack(fill="both", expand=True, padx=30, pady=30)
    tk.Label(inner, text="Instalar Human Edge", bg=WHITE, fg=INK, font=("Segoe UI", 17, "bold")).pack(anchor="w")
    tk.Label(inner, text="Pricing Intelligence FX para la mesa de dinero.", bg=WHITE, fg=MUTED2,
             font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))
    tk.Frame(inner, bg=LINE, height=1).pack(fill="x", pady=16)
    tk.Label(inner, text="Se instalará en tu equipo, sin permisos de administrador:", bg=WHITE, fg=INK,
             font=("Segoe UI", 9)).pack(anchor="w")
    tk.Label(inner, text=_install_dir(), bg=WHITE, fg=MUTED2, font=("Consolas", 9)).pack(anchor="w", pady=(3, 0))

    status = tk.StringVar(value="")
    bar = ttk.Progressbar(inner, mode="indeterminate", style="HE.Horizontal.TProgressbar")
    status_lbl = tk.Label(inner, textvariable=status, bg=WHITE, fg=GREEN_D, font=("Segoe UI", 9, "bold"))
    holder: dict = {}

    def mkbtn(parent, text, cmd, primary=True):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, cursor="hand2",
                      font=("Segoe UI", 10, "bold"),
                      fg=WHITE if primary else INK,
                      bg=GREEN if primary else "#EEF1F6",
                      activebackground=GREEN_D if primary else "#E2E6EE",
                      activeforeground=WHITE if primary else INK, padx=22, pady=9)
        if primary:
            b.bind("<Enter>", lambda e: b.config(bg=GREEN_D))
            b.bind("<Leave>", lambda e: b.config(bg=GREEN))
        return b

    btnrow = tk.Frame(inner, bg=WHITE)
    btnrow.pack(side="bottom", fill="x")

    def done():
        bar.stop(); bar.config(mode="determinate", value=100)
        status.set("Instalación completa. Abriendo Human Edge...")
        install_btn.pack_forget()
        mkbtn(btnrow, "Abrir Human Edge", lambda: launch(holder.get("exe"))).pack(side="right")
        launch(holder.get("exe"))

    def fail(exc):
        bar.stop()
        status.set("No se pudo instalar: " + str(exc)[:110]); status_lbl.config(fg="#D11149")
        install_btn.config(state="normal", bg=GREEN)

    def do_install():
        install_btn.config(state="disabled", bg=GREEN_D)
        bar.pack(fill="x", pady=(22, 8)); status_lbl.pack(anchor="w")
        status.set("Copiando archivos…"); bar.start(12)

        def work():
            try:
                holder["exe"] = install(lambda m: root.after(0, lambda: status.set(m)))
                root.after(0, done)
            except Exception as exc:  # noqa: BLE001
                root.after(0, lambda: fail(exc))

        threading.Thread(target=work, daemon=True).start()

    install_btn = mkbtn(btnrow, "Instalar Human Edge", do_install)
    install_btn.pack(side="right")

    root.mainloop()


if __name__ == "__main__":
    main()
