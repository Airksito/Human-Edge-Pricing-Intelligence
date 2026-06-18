"""launcher.py — Punto de entrada de escritorio de KYO.

Arranca el servidor FastAPI en un puerto LIBRE (elegido automáticamente, así
nunca choca con otro programa) y abre KYO en una ventana nativa de Windows
(WebView2). Sin consola negra, sin navegador, sin URL: para el usuario es una
app normal que se abre con doble clic.

Se empaqueta como KYO.exe con PyInstaller (ver KYO.spec).
"""

from __future__ import annotations
import os
import socket
import threading
import time
import urllib.request

import uvicorn

# Importar la app a nivel de módulo para que PyInstaller la incluya con todas
# sus dependencias (routers, pipeline, etc.).
from main import app


def _free_port() -> int:
    """Pide al SO un puerto TCP libre — elimina los conflictos de puerto fijo."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_ready(port: int, timeout: float = 90.0) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


class _ServerThread(threading.Thread):
    def __init__(self, port: int):
        super().__init__(daemon=True)
        self.port = port
        self._server: uvicorn.Server | None = None

    def run(self) -> None:
        config = uvicorn.Config(
            app, host="127.0.0.1", port=self.port,
            log_level="warning", access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._server.run()

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True


def main() -> None:
    port = _free_port()
    server = _ServerThread(port)
    server.start()

    ready = _wait_until_ready(port, timeout=90)
    url = f"http://127.0.0.1:{port}/KYO.html"

    # Hook de prueba: permite validar el arranque del servidor sin abrir la
    # ventana GUI (útil en CI / entornos sin pantalla).
    if os.environ.get("KYO_NO_WINDOW") == "1":
        print(f"KYO_READY={ready} URL={url}")
        server.stop()
        return

    import webview
    webview.create_window(
        "KYO — Pricing Intelligence",
        url,
        width=1380, height=880,
        min_size=(1024, 680),
        confirm_close=False,
    )
    webview.start()          # bloquea hasta que el usuario cierra la ventana
    server.stop()


if __name__ == "__main__":
    main()
