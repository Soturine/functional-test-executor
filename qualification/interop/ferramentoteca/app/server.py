"""Ferramentoteca: small synthetic app for the PBD, FTD and FTE interoperability run.

Usage: python server.py PORT [DEFECT] [VOLUNTEER_LIMIT]
DEFECT: none | double-booking | compact-no-menu | cancel-keeps-tool | duplicate-request | anyone-cancels
State is in memory. POST /test/reset restores it (test fixture, not part of the product contract).
"""

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1])
DEFECT = sys.argv[2] if len(sys.argv) > 2 else "none"
LIMITS = {"comum": 2, "voluntario": int(sys.argv[3]) if len(sys.argv) > 3 else 4}
USERS = {"ana": "comum", "bento": "comum", "vera": "voluntario", "zeca": "zelador"}
TOOLS = ["furadeira", "serrote", "escada", "lixadeira", "alicate", "martelo"]
LOCK = threading.Lock()
STATE = {}


def reset():
    STATE.clear()
    STATE.update(next=1, reservations={}, stuck=set())


def reserved():
    return {r["tool"] for r in STATE["reservations"].values()} | STATE["stuck"]


PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Ferramentoteca</title>
<body><h1>Ferramentoteca</h1><nav aria-label="Menu"><a href="/?__Q__">Ferramentas</a>__MENU__</nav><main></main>
<script>
const user = new URLSearchParams(location.search).get('user') || 'ana';
const api = (path, options = {}) => fetch(path, {...options, headers: {'X-User': user, 'Content-Type': 'application/json'}});
async function draw() {
  const main = document.querySelector('main');
  if (location.pathname === '/minhas-reservas') {
    const list = await (await api('/api/reservations')).json();
    main.innerHTML = '<h2>Minhas reservas</h2><ul>' + list.map(r => `<li>${r.tool} <button data-id="${r.id}">Cancelar ${r.tool}</button></li>`).join('') + '</ul>';
    main.querySelectorAll('button').forEach(b => b.onclick = async () => { await api('/api/reservations/' + b.dataset.id, {method: 'DELETE'}); draw(); });
  } else {
    const tools = await (await api('/api/tools')).json();
    main.innerHTML = '<h2>Ferramentas</h2><ul>' + tools.map(t => `<li>${t.name}: ${t.status === 'available' ? 'disponível' : 'reservada'} <button data-t="${t.id}" ${t.status === 'available' ? '' : 'disabled'}>Reservar ${t.name}</button></li>`).join('') + '</ul><p role="status"></p>';
    main.querySelectorAll('button').forEach(b => b.onclick = async () => { await api('/api/reservations', {method: 'POST', body: JSON.stringify({tool: b.dataset.t})}); draw(); });
  }
}
draw();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, body=None, kind="application/json"):
        data = b"" if body is None else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @property
    def user(self):
        return self.headers.get("X-User", "")

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/api/tools":
            taken = reserved()
            return self.send(200, [{"id": t, "name": t, "status": "reserved" if t in taken else "available"} for t in TOOLS])
        if path == "/api/reservations":
            return self.send(200, [r for r in STATE["reservations"].values() if r["user"] == self.user])
        if path in ("/", "/minhas-reservas"):
            safe = re.sub(r"[^\w=&-]", "", query)
            hidden = DEFECT == "compact-no-menu" and "layout=compact" in query
            menu = "" if hidden else f' <a href="/minhas-reservas?{safe}">Minhas reservas</a>'
            return self.send(200, PAGE.replace("__MENU__", menu).replace("__Q__", safe), "text/html")
        return self.send(404, {"error": "not found"})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        with LOCK:
            if self.path == "/test/reset":
                reset()
                return self.send(204)
            if self.path != "/api/reservations" or self.user not in USERS:
                return self.send(404, {"error": "not found"})
            tool = json.loads(raw or b"{}").get("tool")
            mine = [r for r in STATE["reservations"].values() if r["user"] == self.user]
            same = next((r for r in mine if r["tool"] == tool), None)
            if same and DEFECT != "duplicate-request":
                return self.send(200, same)
            if tool not in TOOLS or (tool in reserved() and not same and DEFECT != "double-booking"):
                return self.send(409, {"error": "unavailable"})
            if len(mine) >= LIMITS.get(USERS[self.user], 0):
                return self.send(409, {"error": "limit"})
            entry = {"id": STATE["next"], "tool": tool, "user": self.user}
            STATE["next"] += 1
            STATE["reservations"][entry["id"]] = entry
            return self.send(201, entry)

    def do_DELETE(self):
        found = re.fullmatch(r"/api/reservations/(\d+)", self.path)
        with LOCK:
            entry = STATE["reservations"].get(int(found[1])) if found else None
            if not entry:
                return self.send(404, {"error": "not found"})
            allowed = entry["user"] == self.user or USERS.get(self.user) == "zelador" or DEFECT == "anyone-cancels"
            if not allowed:
                return self.send(403, {"error": "forbidden"})
            del STATE["reservations"][entry["id"]]
            if DEFECT == "cancel-keeps-tool":
                STATE["stuck"].add(entry["tool"])
            return self.send(204)


reset()
print(f"ready {PORT} {DEFECT}", flush=True)
ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
