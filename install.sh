#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
umask 077

PROJECT_URL="https://ziirzktpjsecgellbevn.supabase.co"
PUBLISHABLE_KEY="sb_publishable_-icaBjNqP0yUS2pKz8sFbg_02BApqwf"
DEVICE_ID="429bb2db-f5ed-420c-9588-a64f266791dd"
AGENT_COMMIT="c79c8c1d54de5e319d43d2337be2624693cccf07"
AGENT_URL="https://raw.githubusercontent.com/irwinkadafireynavillalon/infinity-puente/\${AGENT_COMMIT}/agent.py"

PREFIX="\${PREFIX:-/data/data/com.termux/files/usr}"
CONFIG_DIR="$HOME/.config/mewtwo"
LIB_DIR="$HOME/.local/lib/mewtwo"
STATE_DIR="$HOME/.local/state/mewtwo"
CONFIG_FILE="$CONFIG_DIR/agent.json"
AGENT_FILE="$LIB_DIR/agent.py"
BOOT_DIR="$HOME/.termux/boot"
BOOT_FILE="$BOOT_DIR/00-mewtwo-bridge"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

fail() { printf '\n[MEWTWO] ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '[MEWTWO] %s\n' "$*"; }

[[ -d "$PREFIX" && -x "$PREFIX/bin/python" ]] || fail "Este instalador requiere Termux y Python."
command -v curl >/dev/null 2>&1 || fail "Falta curl en Termux."
command -v python >/dev/null 2>&1 || fail "Falta Python en Termux."

mkdir -p "$CONFIG_DIR" "$LIB_DIR" "$STATE_DIR" "$BOOT_DIR"
chmod 700 "$CONFIG_DIR" "$STATE_DIR"
chmod 700 "$LIB_DIR"

if [[ -f "$CONFIG_FILE" ]]; then
  info "Configuración previa detectada; se conservará sin sobrescribir."
  python - "$CONFIG_FILE" "$DEVICE_ID" <<'PY'
import json,sys
p,expected=sys.argv[1:3]
d=json.load(open(p,encoding="utf-8"))
if d.get("device_id") != expected:
    raise SystemExit("La configuración existente pertenece a otro dispositivo. No se modificó nada.")
for k in ("project_url","publishable_key","device_id","device_token"):
    if not isinstance(d.get(k),str) or not d[k]:
        raise SystemExit("La configuración existente está incompleta. No se modificó nada.")
PY
else
  printf '\nSe necesita el token privado de activación de este Motorola.\n'
  IFS= read -r -s -p "Pega el token de activación y presiona Enter: " DEVICE_TOKEN </dev/tty
  printf '\n'
  [[ "\${#DEVICE_TOKEN}" -eq 64 ]] || fail "Token inválido; debe tener 64 caracteres."
  [[ "$DEVICE_TOKEN" != *[!0-9a-fA-F]* ]] || fail "Token inválido; formato hexadecimal incorrecto."
  export MEWTWO_DEVICE_TOKEN="$DEVICE_TOKEN"
  export MEWTWO_DEVICE_ID="$DEVICE_ID"
  export MEWTWO_PROJECT_URL="$PROJECT_URL"
  export MEWTWO_PUBLISHABLE_KEY="$PUBLISHABLE_KEY"
  python - "$CONFIG_FILE" <<'PY'
import json,os,sys
p=sys.argv[1]
d={
 "project_url":os.environ["MEWTWO_PROJECT_URL"],
 "publishable_key":os.environ["MEWTWO_PUBLISHABLE_KEY"],
 "device_id":os.environ["MEWTWO_DEVICE_ID"],
 "device_token":os.environ["MEWTWO_DEVICE_TOKEN"],
}
with open(p,"x",encoding="utf-8") as f:
    json.dump(d,f,separators=(",",":"))
    f.write("\n")
os.chmod(p,0o600)
PY
  unset DEVICE_TOKEN MEWTWO_DEVICE_TOKEN MEWTWO_DEVICE_ID MEWTWO_PROJECT_URL MEWTWO_PUBLISHABLE_KEY
fi

TMP_AGENT="$LIB_DIR/.agent.py.tmp"
curl --fail --silent --show-error --location "$AGENT_URL" --output "$TMP_AGENT" || fail "No se pudo descargar el agente."
python -m py_compile "$TMP_AGENT" || fail "El agente descargado no pasó la validación de sintaxis."
if [[ -f "$AGENT_FILE" ]]; then
  mkdir -p "$STATE_DIR/backups"
  cp -p "$AGENT_FILE" "$STATE_DIR/backups/agent.py.$STAMP.bak"
fi
mv "$TMP_AGENT" "$AGENT_FILE"
chmod 700 "$AGENT_FILE"

# Comprueba el token y la conexión real antes de iniciar el proceso.
python "$AGENT_FILE" --check || fail "La validación de Supabase falló. La configuración quedó preservada; no se inició el agente."

# Conserva .bashrc y agrega un bloque administrado para iniciar el agente al abrir Termux.
BASHRC="$HOME/.bashrc"
if ! grep -q 'MEWTWO-BRIDGE AUTOSTART' "$BASHRC" 2>/dev/null; then
  if [[ -f "$BASHRC" ]]; then cp -p "$BASHRC" "$STATE_DIR/bashrc.$STAMP.bak"; fi
  cat >> "$BASHRC" <<'BASHRC_BLOCK'

# >>> MEWTWO-BRIDGE AUTOSTART >>>
if [ -x "$PREFIX/bin/python" ] && [ -f "$HOME/.local/lib/mewtwo/agent.py" ]; then
  "$PREFIX/bin/python" "$HOME/.local/lib/mewtwo/agent.py" >/dev/null 2>&1 &
fi
# <<< MEWTWO-BRIDGE AUTOSTART <<<
BASHRC_BLOCK
fi

# Termux:Boot ejecuta este lanzador después de reiniciar Android.
if [[ -f "$BOOT_FILE" ]]; then
  cp -p "$BOOT_FILE" "$STATE_DIR/boot.$STAMP.bak"
fi
cat > "$BOOT_FILE" <<'BOOT_BLOCK'
#!/data/data/com.termux/files/usr/bin/sh
mkdir -p "$HOME/.local/state/mewtwo"
nohup "$PREFIX/bin/python" "$HOME/.local/lib/mewtwo/agent.py" >> "$HOME/.local/state/mewtwo/console.log" 2>&1 </dev/null &
BOOT_BLOCK
chmod 700 "$BOOT_FILE"

# Arranca ahora; el bloqueo interno evita procesos duplicados.
nohup "$PREFIX/bin/python" "$AGENT_FILE" >> "$STATE_DIR/console.log" 2>&1 </dev/null &
sleep 2

info "Instalación terminada."
info "Conexión Supabase validada; agente iniciado en segundo plano."
info "Configuración privada: $CONFIG_FILE (permisos 600)."
if command -v pm >/dev/null 2>&1 && pm path com.termux.boot >/dev/null 2>&1; then
  info "Termux:Boot detectado; inicio tras reinicio preparado."
else
  info "Para iniciar automáticamente tras reiniciar Android, instala una sola vez la app Termux:Boot desde la misma fuente que Termux."
fi
info "Abre Ajustes de Android > Apps > Termux > Batería y permite actividad sin restricciones para mayor continuidad."
