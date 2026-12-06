#!/usr/bin/env python3
"""Mewtwo Termux Bridge agent: polls approved jobs from the private Supabase queue."""
from __future__ import annotations
import fcntl
import json
import os
import pathlib
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

APP = "mewtwo-bridge"
HOME = pathlib.Path.home().resolve()
CONFIG_DIR = pathlib.Path(os.environ.get("MEWTWO_CONFIG_DIR", HOME / ".config" / "mewtwo"))
STATE_DIR = pathlib.Path(os.environ.get("MEWTWO_STATE_DIR", HOME / ".local" / "state" / "mewtwo"))
CONFIG_FILE = CONFIG_DIR / "agent.json"
LOG_FILE = STATE_DIR / "agent.log"
MAX_LOG_BYTES = 2 * 1024 * 1024
MAX_OUTPUT_BYTES = 96 * 1024
MAX_COMMAND_SECONDS = 300
POLL_SECONDS = 8
STOP = False
SENSITIVE_PARTS = {".ssh", ".gnupg", ".aws", ".termux", "id_rsa", "id_ed25519", "known_hosts", "authorized_keys"}
SENSITIVE_NAMES = {".env", ".env.local", ".env.production", ".npmrc", ".pypirc", "credentials.json", "service-account.json", "secrets.json"}

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def log(message: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > MAX_LOG_BYTES:
            rotated = LOG_FILE.with_suffix(".log.1")
            if rotated.exists():
                rotated.unlink()
            LOG_FILE.replace(rotated)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"{utc_now()} {message[:1200]}\n")
    except OSError:
        pass

def load_config() -> dict[str, Any]:
    if not CONFIG_FILE.exists():
        raise RuntimeError(f"Falta configuración: {CONFIG_FILE}")
    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    required = ("project_url", "publishable_key", "device_id", "device_token")
    missing = [k for k in required if not isinstance(data.get(k), str) or not data[k].strip()]
    if missing:
        raise RuntimeError("Configuración incompleta: " + ", ".join(missing))
    if not data["project_url"].startswith("https://"):
        raise RuntimeError("project_url debe usar HTTPS")
    os.chmod(CONFIG_FILE, 0o600)
    return data

def api(config: dict[str, Any], rpc: str, payload: dict[str, Any]) -> Any:
    url = config["project_url"].rstrip("/") + "/rest/v1/rpc/" + rpc
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "apikey": config["publishable_key"],
        "Authorization": "Bearer " + config["publishable_key"],
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Mewtwo-Termux-Bridge/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            raw = response.read(1024 * 1024)
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"Supabase HTTP {response.status}")
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        raise RuntimeError(f"Supabase HTTP {exc.code}: {detail[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Conexión Supabase: {exc.reason}") from exc

def safe_path(raw: str) -> pathlib.Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Ruta vacía")
    candidate = pathlib.Path(raw)
    if not candidate.is_absolute():
        candidate = HOME / candidate
    resolved = candidate.resolve()
    if resolved != HOME and HOME not in resolved.parents:
        raise ValueError("Ruta fuera del directorio HOME")
    rel_parts = resolved.relative_to(HOME).parts
    if set(rel_parts).intersection(SENSITIVE_PARTS) or resolved.name in SENSITIVE_NAMES:
        raise PermissionError("Ruta protegida: acceso denegado")
    if len(rel_parts) >= 2 and rel_parts[0] == ".config" and rel_parts[1] == "mewtwo":
        raise PermissionError("Configuración privada del agente: acceso denegado")
    if any(part.startswith(".env") for part in rel_parts):
        raise PermissionError("Archivo de entorno protegido")
    if resolved.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".keystore"}:
        raise PermissionError("Material criptográfico protegido")
    return resolved

def trim_output(value: str) -> str:
    encoded = value.encode("utf-8", "replace")
    if len(encoded) > MAX_OUTPUT_BYTES:
        return encoded[:MAX_OUTPUT_BYTES].decode("utf-8", "replace") + "\n[TRUNCADO]"
    return value

def do_health(_: dict[str, Any]) -> dict[str, Any]:
    usage = shutil.disk_usage(HOME)
    return {"ok": True, "agent": APP, "version": "1.0.0", "hostname": platform.node(),
            "platform": platform.platform(), "architecture": platform.machine(),
            "python": sys.version.split()[0], "home": str(HOME),
            "disk_free_bytes": usage.free, "timestamp": utc_now()}

def do_list_dir(payload: dict[str, Any]) -> dict[str, Any]:
    path = safe_path(payload.get("path", "."))
    if not path.exists() or not path.is_dir():
        raise FileNotFoundError("Directorio no encontrado")
    items = []
    for item in sorted(path.iterdir(), key=lambda p: p.name.lower())[:500]:
        if item.name in SENSITIVE_NAMES or item.name in SENSITIVE_PARTS:
            continue
        items.append({"name": item.name, "type": "directory" if item.is_dir() else "file",
                      "size": item.stat().st_size if item.is_file() else None})
    return {"path": str(path), "items": items}

def do_read_file(payload: dict[str, Any]) -> dict[str, Any]:
    path = safe_path(payload.get("path", ""))
    if not path.is_file():
        raise FileNotFoundError("Archivo no encontrado")
    if path.stat().st_size > MAX_OUTPUT_BYTES:
        raise ValueError("Archivo demasiado grande para lectura directa")
    return {"path": str(path), "content": trim_output(path.read_text(encoding="utf-8", errors="replace")),
            "bytes": path.stat().st_size}

def do_write_file(payload: dict[str, Any]) -> dict[str, Any]:
    path = safe_path(payload.get("path", ""))
    content = payload.get("content")
    if not isinstance(content, str):
        raise ValueError("content debe ser texto")
    if len(content.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Archivo supera 1 MiB")
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.exists():
        if not path.is_file():
            raise ValueError("El destino no es un archivo regular")
        backup_dir = STATE_DIR / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = backup_dir / f"{stamp}-{path.name}.bak"
        shutil.copy2(path, backup)
    fd, tmp_name = tempfile.mkstemp(prefix=".mewtwo-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return {"ok": True, "path": str(path), "bytes": path.stat().st_size,
            "backup": str(backup) if backup else None}

def do_exec(payload: dict[str, Any]) -> dict[str, Any]:
    command = payload.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ValueError("command vacío")
    cwd = safe_path(payload.get("cwd", "."))
    if not cwd.exists() or not cwd.is_dir():
        raise FileNotFoundError("Directorio de trabajo no encontrado")
    timeout = payload.get("timeout", 120)
    if not isinstance(timeout, int) or timeout < 1:
        timeout = 120
    timeout = min(timeout, MAX_COMMAND_SECONDS)
    secret_markers = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "ACCESS_KEY", "PRIVATE_KEY", "SUPABASE", "SSH_AUTH")
    safe_env = {k: v for k, v in os.environ.items()
                if not any(marker in k.upper() for marker in secret_markers)}
    safe_env.update({"MEWTWO_BRIDGE": "1", "HOME": str(HOME)})
    completed = subprocess.run(["bash", "-c", command], cwd=str(cwd), capture_output=True,
        text=True, timeout=timeout, env=safe_env, check=False)
    return {"returncode": completed.returncode, "stdout": trim_output(completed.stdout),
            "stderr": trim_output(completed.stderr), "cwd": str(cwd)}

def do_git_status(payload: dict[str, Any]) -> dict[str, Any]:
    path = safe_path(payload.get("path", "."))
    if not path.is_dir():
        raise FileNotFoundError("Directorio no encontrado")
    p = subprocess.run(["git", "-C", str(path), "status", "--short", "--branch"],
        capture_output=True, text=True, timeout=30, check=False)
    return {"returncode": p.returncode, "stdout": trim_output(p.stdout),
            "stderr": trim_output(p.stderr), "path": str(path)}

HANDLERS = {"health": do_health, "list_dir": do_list_dir, "read_file": do_read_file,
            "write_file": do_write_file, "exec": do_exec, "git_status": do_git_status}

def process_job(config: dict[str, Any], job: dict[str, Any]) -> None:
    job_id, action = job.get("id"), job.get("action")
    payload = job.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}
    try:
        handler = HANDLERS.get(action)
        if handler is None:
            raise ValueError(f"Acción no permitida: {action}")
        result, status, error = handler(payload), "completed", None
    except subprocess.TimeoutExpired:
        result, status, error = {"timeout": True, "seconds": MAX_COMMAND_SECONDS}, "failed", "Tiempo máximo de ejecución excedido"
    except Exception as exc:
        result, status, error = {}, "failed", f"{type(exc).__name__}: {str(exc)[:500]}"
        log(f"job={job_id} action={action} failed={type(exc).__name__}")
    api(config, "infinity_bridge_complete", {
        "p_device_id": config["device_id"], "p_token": config["device_token"],
        "p_job_id": job_id, "p_status": status, "p_result": result, "p_error": error,
    })
    log(f"job={job_id} action={action} status={status}")

def stop_handler(signum: int, frame: Any) -> None:
    global STOP
    STOP = True

def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        config = load_config()
        response = api(config, "infinity_bridge_heartbeat", {
            "p_device_id": config["device_id"], "p_token": config["device_token"],
            "p_meta": {"agent": "infinity-termux", "version": "1.0.0", "check": True},
        })
        print(json.dumps({"connection": "ok", "device_id": config["device_id"], "response": response}))
        return 0
    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock_handle = (STATE_DIR / "agent.lock").open("w", encoding="utf-8")
    try:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0
    config = load_config()
    log("agent_start")
    delay = POLL_SECONDS
    while not STOP:
        try:
            api(config, "infinity_bridge_heartbeat", {
                "p_device_id": config["device_id"], "p_token": config["device_token"],
                "p_meta": {"agent": "infinity-termux", "version": "1.0.0", "platform": platform.platform()},
            })
            response = api(config, "infinity_bridge_claim", {
                "p_device_id": config["device_id"], "p_token": config["device_token"],
            })
            job = response.get("job") if isinstance(response, dict) else None
            if job:
                process_job(config, job)
                delay = 2
            else:
                delay = POLL_SECONDS
        except Exception as exc:
            log(f"loop_error={type(exc).__name__}: {str(exc)[:400]}")
            delay = min(max(delay * 2, 8), 120)
        for _ in range(int(delay * 2)):
            if STOP:
                break
            time.sleep(0.5)
    log("agent_stop")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
