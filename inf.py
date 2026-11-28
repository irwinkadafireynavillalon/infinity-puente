import json, subprocess, urllib.request
U = "http://127.0.0.1:4444/v1/chat/completions"
h = [{"role": "system", "content": "Eres Infinity, asistente directo y breve. Responde en español."}]
print("Infinity · offline · 'off' apaga todo · 'salir' sale")
while True:
    try:
        t = input("\n> ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if not t:
        continue
    if t == "salir":
        break
    if t == "off":
        subprocess.run(["pkill", "llama-server"]); print("apagado"); break
    h.append({"role": "user", "content": t})
    try:
        r = urllib.request.Request(U, json.dumps({"messages": h, "stream": False}).encode(), {"Content-Type": "application/json"})
        a = json.load(urllib.request.urlopen(r, timeout=300))["choices"][0]["message"]["content"]
    except Exception as e:
        print("error:", e); h.pop(); continue
    h.append({"role": "assistant", "content": a}); print(a)
