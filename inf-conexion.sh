#!/data/data/com.termux/files/usr/bin/bash
D=~/01_IA_Interna/infinity
OUT=$D/inventario.txt
P='4250|4251|4444|4445|5000|8080|8081|8888|servidor_eterno|cloudflared|llama-server'
{
echo "== SCRIPTS CON PUERTOS/SERVIDORES =="
grep -rIEo --include='*.py' --include='*.sh' --include='*.js' --include='*.json' --include='*.toml' --include='.bashrc' --include='.bash_aliases' --exclude=inf-conexion.sh --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.cache --exclude-dir=.npm "$P" ~ 2>/dev/null | awk -F: '{k[$1]=k[$1] (index(k[$1],$2)?"":" "$2)} END{for(f in k) print f " ->" k[f]}' | sort
echo "== ESCUCHANDO =="
(ss -ltn || netstat -ltn) 2>/dev/null | grep -E ':(4250|4251|4444|4445|5000|8080|8081|8888)\b'
echo "== PROCESOS =="
(ps -A -o PID,ARGS 2>/dev/null || ps -e) | grep -E 'llama|python|node|cloudflared' | grep -v grep | cut -c1-140
echo "== ATAJOS =="
grep -nE '^(alias|[A-Za-z_-]+\(\))' ~/.bashrc | cut -c1-140
echo "== MODELOS =="
find ~ -name '*.gguf' -printf '%s %p\n' 2>/dev/null | sort -n
} > $OUT
sed -i -E 's/(AIza|sk-|ghp_|gho_|github_pat_|grok_|AQ\.)[A-Za-z0-9_.-]+/***/g' $OUT
cd $D && git add inventario.txt && { git commit -qm inventario || true; } && env -u GITHUB_TOKEN git push -q origin main && echo "subido a GitHub"
wc -l $OUT
