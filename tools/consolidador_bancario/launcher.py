"""Launcher de escritorio para las herramientas bancarias.

Inicia FastAPI en un puerto local disponible y abre la aplicación en el
navegador predeterminado. No depende del launcher de Human Edge.
"""

from __future__ import annotations

import os
import socket
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app import app


DEFAULT_PORT = 8765
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        try:
            connection.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.bind(("127.0.0.1", 0))
        return int(connection.getsockname()[1])


def _wait_until_ready(port: int, timeout: float = 120.0) -> bool:
    health_url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with _DIRECT.open(health_url, timeout=1) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


class _ServerThread(threading.Thread):
    def __init__(self, port: int):
        super().__init__(daemon=True)
        self.port = port
        self.server: uvicorn.Server | None = None

    def run(self) -> None:
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=self.port,
            log_level="warning",
            access_log=False,
        )
        self.server = uvicorn.Server(config)
        self.server.run()

    def stop(self) -> None:
        if self.server is not None:
            self.server.should_exit = True


def _run_smoke_test() -> None:
    port = _free_port()
    server = _ServerThread(port)
    server.start()
    ready = _wait_until_ready(port)
    print(f"CONSOLIDADOR_READY={ready} URL=http://localhost:{port}/")
    server.stop()
    server.join(timeout=5)
    if not ready:
        raise SystemExit(1)


def main() -> None:
    if os.environ.get("CONSOLIDADOR_NO_BROWSER") == "1":
        _run_smoke_test()
        return

    port = DEFAULT_PORT if _port_available(DEFAULT_PORT) else _free_port()
    url = f"http://localhost:{port}/"

    def open_when_ready() -> None:
        if _wait_until_ready(port):
            webbrowser.open(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    print("=" * 62)
    print("  Herramientas Bancarias")
    print("  El navegador se abrira automaticamente.")
    print(f"  Si no abre, ingresa manualmente a: {url}")
    print("  Cierra esta ventana para detener la aplicacion.")
    print("=" * 62)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        log_level="info",
        access_log=False,
    )


if __name__ == "__main__":
    main()
