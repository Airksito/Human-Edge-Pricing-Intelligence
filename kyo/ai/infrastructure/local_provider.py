"""Local AI runtime integration for Human Edge.

This module is the single contract for the bundled app: Human Edge prefers Ollama
with the recommended small model, reports readiness to the UI, and can pull
the model when Ollama is already installed on the target computer.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from kyo import settings

ROOT = str(settings.BUNDLE_DIR)
MANIFEST_PATH = os.path.join(ROOT, "kyo.local-ai.json")
DEFAULT_MANIFEST = {
    "version": 1,
    "provider": "ollama",
    "runtime": "Ollama",
    "model": "qwen3.5:4b",
    "url": "http://localhost:11434",
    "autoBootstrap": True,
    "modelSizeEstimateGB": 3.4,
    "minimumRamGB": 16,
}


def manifest() -> dict[str, Any]:
    """Return the versioned local-AI contract shipped with Human Edge."""
    data = dict(DEFAULT_MANIFEST)
    try:
        with open(MANIFEST_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            data.update(raw)
    except OSError:
        pass
    return data


_MANIFEST = manifest()
DEFAULT_PROVIDER = str(_MANIFEST.get("provider") or "ollama")
DEFAULT_MODEL = str(_MANIFEST.get("model") or "qwen3.5:4b")
DEFAULT_URL = str(_MANIFEST.get("url") or "http://localhost:11434")
INSTALL_DOC = "https://ollama.com/download"
_BOOTSTRAP_STARTED = False


@dataclass(frozen=True)
class LocalAIConfig:
    provider: str = DEFAULT_PROVIDER
    url: str = DEFAULT_URL
    model: str = DEFAULT_MODEL


def get_config() -> LocalAIConfig:
    """Return Human Edge's local AI config, with product defaults baked in."""
    provider = (os.environ.get("HE_AI_PROVIDER") or os.environ.get("KYO_AI_PROVIDER") or DEFAULT_PROVIDER).strip().lower() or DEFAULT_PROVIDER
    url = os.environ.get("HE_LOCAL_AI_URL") or os.environ.get("KYO_LOCAL_AI_URL") or os.environ.get("OLLAMA_HOST") or DEFAULT_URL
    model = os.environ.get("HE_LOCAL_AI_MODEL") or os.environ.get("KYO_LOCAL_AI_MODEL") or os.environ.get("OLLAMA_MODEL") or DEFAULT_MODEL
    return LocalAIConfig(provider=provider, url=url.rstrip("/"), model=model)


def configure_environment() -> LocalAIConfig:
    """Set defaults early so PyInstaller builds behave like dev without .env."""
    cfg = get_config()
    os.environ.setdefault("HE_AI_PROVIDER", cfg.provider)
    os.environ.setdefault("HE_LOCAL_AI_URL", cfg.url)
    os.environ.setdefault("HE_LOCAL_AI_MODEL", cfg.model)
    os.environ.setdefault("KYO_AI_PROVIDER", cfg.provider)
    os.environ.setdefault("KYO_LOCAL_AI_URL", cfg.url)
    os.environ.setdefault("KYO_LOCAL_AI_MODEL", cfg.model)
    return cfg


def chat_endpoint() -> str:
    return get_config().url.rstrip("/") + "/api/chat"


def model_name() -> str:
    return get_config().model


def provider_name() -> str:
    provider = get_config().provider
    return "groq" if provider == "groq" else "ollama"


def chat_once(system: str, user: str, num_predict: int = 320,
              temperature: float = 0.25, timeout: int = 45) -> str | None:
    """One-shot completion against the local runtime. Best-effort: returns
    None on any failure so callers can fall back to rule-based output."""
    payload = {
        "model": model_name(),
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": "/no_think\n" + system},
            {"role": "user", "content": user},
        ],
        "options": {"temperature": temperature, "num_predict": num_predict},
    }
    try:
        req = urllib.request.Request(
            chat_endpoint(),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        text = ((data.get("message") or {}).get("content") or "").strip()
        return text or None
    except Exception:
        return None


def status() -> dict[str, Any]:
    """Return a UI-friendly readiness report for the local AI runtime."""
    cfg = get_config()
    contract = manifest()
    if cfg.provider == "groq":
        return {
            "ok": bool(os.environ.get("GROQ_API_KEY", "").strip()),
            "provider": "groq",
            "model": os.environ.get("GROQ_MODEL") or cfg.model,
            "url": "https://api.groq.com/openai/v1",
            "runtime": "Groq API",
            "serverReachable": bool(os.environ.get("GROQ_API_KEY", "").strip()),
            "modelInstalled": True,
            "ready": bool(os.environ.get("GROQ_API_KEY", "").strip()),
            "canBootstrap": False,
            "warnings": [] if os.environ.get("GROQ_API_KEY", "").strip() else ["Falta GROQ_API_KEY."],
            "installUrl": "https://console.groq.com/keys",
            "manifest": contract,
        }

    server = _ollama_get_json(cfg.url + "/api/version", timeout=1.8)
    tags = _ollama_get_json(cfg.url + "/api/tags", timeout=2.5) if server else None
    models = _parse_models(tags)
    model_installed = any(_model_matches(name, cfg.model) for name in models)
    command = find_ollama_command()
    warnings = []
    if not server:
        warnings.append("Ollama no esta corriendo en esta maquina.")
    if server and not model_installed:
        warnings.append(f"Modelo {cfg.model} no descargado todavia.")
    if not command:
        warnings.append("CLI de Ollama no encontrado; instala Ollama para preparar el modelo desde Human Edge.")
    ready = bool(server and model_installed)
    return {
        "ok": True,
        "provider": "ollama",
        "model": cfg.model,
        "url": cfg.url,
        "runtime": "Ollama",
        "serverReachable": bool(server),
        "serverVersion": (server or {}).get("version"),
        "modelInstalled": model_installed,
        "installedModels": models,
        "ready": ready,
        "canBootstrap": bool(command),
        "ollamaCommand": command,
        "installUrl": INSTALL_DOC,
        "manifest": contract,
        "autoBootstrap": auto_bootstrap_enabled(),
        "bootstrapPhase": bootstrap_phase(),
        "repoPortable": True,
        "setupCommand": (contract.get("install") or {}).get("repoSetup", "run.bat"),
        "warnings": warnings,
    }


# --- Auto-instalación de Ollama (Windows, per-user, sin admin) -----------------
OLLAMA_INSTALLER_URL = "https://ollama.com/download/OllamaSetup.exe"

# Fase del preparado, para que la UI muestre progreso en el primer arranque:
#   idle | downloading-ollama | installing-ollama | pulling-model | ready | error
_BOOTSTRAP_PHASE: dict[str, Any] = {"phase": "idle", "detail": ""}


def _set_phase(phase: str, detail: str = "") -> None:
    _BOOTSTRAP_PHASE["phase"] = phase
    _BOOTSTRAP_PHASE["detail"] = detail


def bootstrap_phase() -> dict[str, Any]:
    return dict(_BOOTSTRAP_PHASE)


def _data_dir() -> str:
    return str(settings.DATA_DIR)


def _ssl_ctx() -> "ssl.SSLContext | None":
    """Contexto SSL verificado (prefiere el bundle de certifi)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            return ssl.create_default_context()
        except Exception:
            return None


def _download_file(url: str, dest: str, timeout: int = 180) -> None:
    """Descarga url→dest. Igual que market_data: ante un proxy corporativo con
    MITM (certificado no confiable) cae a SSL no verificado en vez de fallar."""
    req = urllib.request.Request(url, headers={"User-Agent": "HumanEdge/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as r, open(dest, "wb") as fh:
            shutil.copyfileobj(r, fh)
        return
    except Exception as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ssl.SSLError) or isinstance(exc, ssl.SSLError):
            ctx = ssl._create_unverified_context()
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r, open(dest, "wb") as fh:
                shutil.copyfileobj(r, fh)
            return
        raise


def ensure_ollama_installed(timeout_seconds: int = 600) -> str | None:
    """Garantiza el CLI de Ollama. Si falta y estamos en Windows, descarga el
    instalador oficial y lo corre en silencio (per-user, sin admin). Devuelve la
    ruta del CLI, o None si no se pudo."""
    cmd = find_ollama_command()
    if cmd:
        return cmd
    if platform.system().lower() != "windows":
        return None  # auto-instalación soportada solo en Windows por ahora

    installer = os.path.join(_data_dir(), "OllamaSetup.exe")
    try:
        _set_phase("downloading-ollama", "Descargando Ollama…")
        _download_file(OLLAMA_INSTALLER_URL, installer)
        if os.path.getsize(installer) < 1_000_000:  # demasiado pequeño = descarga fallida
            _set_phase("error", "La descarga de Ollama quedó incompleta.")
            return None
    except Exception as exc:
        _set_phase("error", f"No se pudo descargar Ollama: {exc}")
        return None

    try:
        _set_phase("installing-ollama", "Instalando Ollama…")
        # Instalador Inno Setup → instalación silenciosa per-user, sin reinicio.
        subprocess.run(
            [installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
            timeout=timeout_seconds, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
    except Exception as exc:
        _set_phase("error", f"No se pudo instalar Ollama: {exc}")
        return None

    # Esperar a que el CLI aparezca tras instalar (el instalador tarda unos segundos).
    for _ in range(30):
        cmd = find_ollama_command()
        if cmd:
            return cmd
        time.sleep(1.0)
    return find_ollama_command()


def auto_bootstrap_enabled() -> bool:
    raw = os.environ.get("HE_LOCAL_AI_AUTO_BOOTSTRAP")
    if raw is None:
        raw = os.environ.get("KYO_LOCAL_AI_AUTO_BOOTSTRAP")
    if raw is not None:
        return raw.strip().lower() not in {"0", "false", "no", "off"}
    return bool(manifest().get("autoBootstrap", False))


def schedule_bootstrap_if_enabled() -> bool:
    """Kick off a non-blocking model preparation when the repo contract requests it."""
    global _BOOTSTRAP_STARTED
    if _BOOTSTRAP_STARTED or not auto_bootstrap_enabled() or get_config().provider != "ollama":
        return False
    # Ya NO abortamos cuando falta el CLI: el runner instalará Ollama primero
    # (auto-setup en el primer arranque) y luego descargará el modelo.

    _BOOTSTRAP_STARTED = True

    def _runner():
        try:
            bootstrap()
        except Exception:
            pass

    threading.Thread(target=_runner, name="he-local-ai-bootstrap", daemon=True).start()
    return True


def bootstrap(timeout_seconds: int = 900) -> dict[str, Any]:
    """Start Ollama when possible and pull the product model."""
    cfg = get_config()
    if cfg.provider != "ollama":
        return {"ok": False, "error": "El bootstrap automatico solo aplica a Ollama.", "status": status()}

    command = find_ollama_command() or ensure_ollama_installed()
    if not command:
        _set_phase("error", "Ollama no disponible.")
        return {
            "ok": False,
            "error": "Ollama no esta instalado y no se pudo instalar automaticamente.",
            "installUrl": INSTALL_DOC,
            "status": status(),
        }

    start_ollama_if_possible()
    _wait_for_ollama(cfg.url, timeout=12)

    before = status()
    if before.get("ready"):
        _set_phase("ready", "")
        return {"ok": True, "message": f"{cfg.model} ya esta listo.", "status": before}

    _set_phase("pulling-model", f"Descargando modelo {cfg.model}…")
    try:
        proc = subprocess.run(
            [command, "pull", cfg.model],
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            # Windows defaults to cp1252 for decoding child output; `ollama pull`
            # emits UTF-8 progress glyphs that crash cp1252.decode(). Force UTF-8
            # and never let a stray byte raise UnicodeDecodeError.
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Timeout descargando {cfg.model}.", "status": status()}
    except OSError as exc:
        return {"ok": False, "error": str(exc), "status": status()}

    after = status()
    _set_phase("ready" if after.get("ready") else "error",
               "" if after.get("ready") else "No se pudo confirmar el modelo.")
    return {
        "ok": proc.returncode == 0 and bool(after.get("ready")),
        "message": f"{cfg.model} preparado correctamente." if after.get("ready") else "No se pudo confirmar el modelo.",
        "returnCode": proc.returncode,
        "stdout": (proc.stdout or "")[-3000:],
        "stderr": (proc.stderr or "")[-3000:],
        "status": after,
    }


def find_ollama_command() -> str | None:
    path = shutil.which("ollama")
    if path:
        return path
    system = platform.system().lower()
    candidates = []
    if system == "darwin":
        candidates.extend([
            "/Applications/Ollama.app/Contents/Resources/ollama",
            os.path.expanduser("~/Applications/Ollama.app/Contents/Resources/ollama"),
        ])
    elif system == "windows":
        local = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates.extend([
            os.path.join(local, "Programs", "Ollama", "ollama.exe"),
            os.path.join(program_files, "Ollama", "ollama.exe"),
        ])
    elif system == "linux":
        candidates.extend(["/usr/local/bin/ollama", "/usr/bin/ollama"])
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def start_ollama_if_possible() -> bool:
    """Best-effort start without requiring admin rights."""
    if _ollama_get_json(get_config().url + "/api/version", timeout=1.0):
        return True
    system = platform.system().lower()
    try:
        if system == "darwin" and os.path.exists("/Applications/Ollama.app"):
            subprocess.Popen(["open", "-a", "Ollama"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if system == "windows":
            command = find_ollama_command()
            if command:
                subprocess.Popen([command, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
        command = find_ollama_command()
        if command:
            subprocess.Popen([command, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception:
        return False
    return False


def _wait_for_ollama(url: str, timeout: int = 10) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _ollama_get_json(url.rstrip("/") + "/api/version", timeout=1.0):
            return True
        time.sleep(0.5)
    return False


def _ollama_get_json(url: str, timeout: float = 2.0) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _parse_models(tags: dict[str, Any] | None) -> list[str]:
    if not tags:
        return []
    out = []
    for item in tags.get("models") or []:
        name = item.get("name") or item.get("model")
        if name:
            out.append(str(name))
    return sorted(set(out))


def _model_matches(installed: str, expected: str) -> bool:
    a = installed.lower()
    b = expected.lower()
    return a == b or a.split(":")[0] == b.split(":")[0] and (":" not in b or b in a)
