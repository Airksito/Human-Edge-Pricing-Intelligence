"""launcher.py — Punto de entrada de escritorio de Human Edge.

Arranca el servidor FastAPI en un puerto LIBRE (elegido automáticamente, así
nunca choca con otro programa) y abre Human Edge en una ventana nativa de Windows
(WebView2). Sin consola negra, sin navegador, sin URL: para el usuario es una
app normal que se abre con doble clic.

Se empaqueta como HE.exe con PyInstaller (ver HE.spec).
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


# Cliente HTTP que IGNORA el proxy del sistema: en máquinas corporativas el
# proxy suele interceptar también 127.0.0.1 y rechaza la conexión a nuestro
# propio servidor local. Forzamos conexión directa (sin proxy) para localhost.
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _wait_until_ready(port: int, timeout: float = 120.0) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with _DIRECT.open(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


# Pantalla de carga (se muestra mientras el server arranca). Sondea /api/health
# en conexión directa y entra a la app recién cuando responde — así la ventana
# nunca muestra "ERR_CONNECTION_REFUSED" por una carrera o por el proxy.
_LOADING_HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>
  html,body{{margin:0;height:100%;background:#0E1726;color:#fff;
    font-family:'Segoe UI',system-ui,sans-serif;}}
  .wrap{{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px}}
  .logo{{width:64px;height:64px;border-radius:16px;background:#05BE50;display:grid;place-items:center;
    font-size:26px;font-weight:900;color:#fff;box-shadow:0 8px 30px rgba(5,190,80,.35)}}
  .name{{font-size:22px;font-weight:800;letter-spacing:-.01em}}
  .sub{{font-size:13px;color:#8b98ad}}
  .bar{{width:200px;height:4px;border-radius:99px;background:#1e2a3d;overflow:hidden;margin-top:6px}}
  .bar > div{{height:100%;width:40%;border-radius:99px;background:#05BE50;animation:slide 1.1s ease-in-out infinite}}
  @keyframes slide{{0%{{transform:translateX(-120%)}}100%{{transform:translateX(320%)}}}}
</style></head><body><div class="wrap">
  <div class="logo">HE</div>
  <div class="name">Human Edge</div>
  <div class="sub" id="msg">Iniciando Human Edge...</div>
  <div class="bar"><div></div></div>
</div><script>
  var target="{target}", health="{health}", tries=0;
  function go(){{
    tries++;
    if(tries===25) document.getElementById('msg').textContent='Preparando el primer arranque…';
    fetch(health,{{mode:'no-cors',cache:'no-store'}})
      .then(function(){{ location.replace(target); }})
      .catch(function(){{ setTimeout(go,400); }});
  }}
  go();
</script></body></html>"""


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


def _force_direct_proxy_in_webview() -> None:
    """pywebview fija AdditionalBrowserArguments y pisa la env var de WebView2.
    Lo parcheamos para AÑADIR conexión directa (sin proxy): en redes corporativas
    el proxy intercepta 127.0.0.1/localhost y rompe la app con ERR_CONNECTION_REFUSED.
    Best-effort: si algo cambia en pywebview, la app sigue (y el URL 'localhost'
    ya evita el proxy por la regla <local> del sistema)."""
    try:
        from webview.platforms import edgechromium as ec
        if getattr(ec, "_he_direct_proxy", False):
            return
        extra = ' --proxy-server="direct://" --proxy-bypass-list="<-loopback>;localhost;127.0.0.1"'
        orig_init = ec.EdgeChrome.__init__

        def patched_init(self, *args, **kwargs):
            orig_init(self, *args, **kwargs)
            try:
                cp = self.webview.CreationProperties
                cur = cp.AdditionalBrowserArguments or ""
                if "direct://" not in cur:
                    cp.AdditionalBrowserArguments = cur + extra
                    self.webview.CreationProperties = cp
            except Exception:
                pass

        ec.EdgeChrome.__init__ = patched_init
        ec._he_direct_proxy = True
    except Exception:
        pass


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _run_browser() -> None:
    """Modo por defecto: igual que run.bat — consola con logs + abre Human Edge en el
    navegador del sistema en localhost (que el proxy corporativo SÍ exime). Sin
    ventana embebida, sin instalación: doble clic y listo."""
    import webbrowser
    port = 8502 if _port_available(8502) else _free_port()
    url = f"http://localhost:{port}/HE.html"

    def _open_when_ready():
        if _wait_until_ready(port, timeout=120):
            try:
                webbrowser.open(url)
            except Exception:
                pass

    threading.Thread(target=_open_when_ready, daemon=True).start()

    print("=" * 60)
    print("  HE: Human Edge — Pricing Intelligence")
    print("  Iniciando servidor... el navegador se abrira solo en unos segundos.")
    print(f"  Si no abre, entra manualmente a:  {url}")
    print("  Deja ESTA ventana abierta mientras uses Human Edge (cierrala para apagarlo).")
    print("=" * 60)

    # uvicorn en primer plano: la consola muestra los logs (como run.bat).
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info", access_log=False)


def _run_desktop() -> None:
    """Modo ventana nativa (WebView2). Opcional: HE_DESKTOP=1.

    pywebview no forma parte de las dependencias obligatorias (ver
    requirements-desktop.txt), así que puede no estar instalado. En ese caso se
    cae al modo navegador en vez de morir: perder la ventana embebida no puede
    dejar sin app a quien solo quería usar Human Edge.
    """
    try:
        import webview  # noqa: F401
    except ImportError:
        print("Ventana nativa no disponible (falta pywebview): abriendo en el navegador.")
        print("Para la ventana embebida:  pip install -r requirements-desktop.txt")
        _run_browser()
        return

    os.environ.setdefault(
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
        '--proxy-server="direct://" --proxy-bypass-list="<-loopback>;localhost;127.0.0.1"',
    )
    port = _free_port()
    server = _ServerThread(port)
    server.start()
    app_url = f"http://localhost:{port}/HE.html"
    health = f"http://localhost:{port}/api/health"

    import webview
    _force_direct_proxy_in_webview()
    loading = _LOADING_HTML.format(target=app_url, health=health)
    webview.create_window(
        "HE: Human Edge — Pricing Intelligence", html=loading,
        width=1380, height=880, min_size=(1024, 680), confirm_close=False,
    )
    webview.start()
    server.stop()


def main() -> None:
    # Hook de prueba: valida el arranque del server sin abrir nada.
    if os.environ.get("HE_NO_WINDOW") == "1" or os.environ.get("KYO_NO_WINDOW") == "1":
        port = _free_port()
        server = _ServerThread(port)
        server.start()
        ready = _wait_until_ready(port, timeout=120)
        print(f"HE_READY={ready} URL=http://localhost:{port}/HE.html")
        server.stop()
        return

    if os.environ.get("HE_DESKTOP") == "1" or os.environ.get("KYO_DESKTOP") == "1":
        _run_desktop()
    else:
        _run_browser()


if __name__ == "__main__":
    main()
