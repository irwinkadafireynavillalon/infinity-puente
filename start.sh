#!/data/data/com.termux/files/usr/bin/bash
pgrep -x llama-server >/dev/null && exit 0
M="${INF_MODEL:-$(find ~ -name '*.gguf' -printf '%s %p\n' 2>/dev/null | sort -n | head -1 | cut -d' ' -f2-)}"
[ -z "$M" ] && { echo "no hay .gguf"; exit 1; }
nohup llama-server -m "$M" --host 127.0.0.1 --port 4444 -c 2048 > ~/01_IA_Interna/infinity/llama.log 2>&1 &
for i in $(seq 60); do curl -sf http://127.0.0.1:4444/health >/dev/null && exit 0; sleep 1; done
echo "llama no arrancó, mira llama.log"; exit 1
