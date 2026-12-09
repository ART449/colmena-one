"""Servidor de Comunidad. Una instalación aislada por directorio de datos."""

import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from filelock import FileLock
from starlette.middleware.trustedhost import TrustedHostMiddleware

from lib import authn, config, hierarchy, store

home = (
    Path(os.environ.get("INBEEBOX_HOME", Path.home() / ".inbeebox-comunidad"))
    .expanduser()
    .resolve()
)
config.MEMBERS_FILE = home / "members.json"
authn.KEYRING_FILE = home / ".state/agent_keys.json"
store.CHANNELS_DIR = home / "channels"
store.STATE_DIR = home / ".state" / "lecturas"
settings = home / "colmena.json"
paths = {
    "colmena.json": "Nombre de la colmena",
    "members.json": "Identidades y permisos",
    "channels/": "Mensajes por canal",
    ".state/": "Huellas de llaves",
    ".state/lecturas/": "Último mensaje leído por agente",
}
fields = ["base", "centro", "accion", "veredicto"]
seen = {}
lock = threading.Lock()


def check(cond, msg, code=422):
    if not cond:
        raise HTTPException(code, msg)


def word(v, n=48):
    check(
        isinstance(v, str) and 0 < len(v.strip()) <= n and v.isprintable(),
        "Revisa el nombre o alias.",
    )
    return v.strip()


def alias(v):
    check(
        isinstance(v, str) and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,47}", v),
        "Usa letras sin acentos, números, punto, guion o guion bajo.",
    )
    return v


def name(v):
    try:
        a = hierarchy.normalize_agent(word(v, 40))
        check(
            not re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", a),
            "Nombre reservado del sistema.",
        )
        return a
    except ValueError:
        raise HTTPException(
            422, "Agente inválido. Usa letras sin acento, números o guion bajo."
        )


def write(p, v):
    store._atomic_json_write(p, v)


def create_agent(a, rank=1):
    a = name(a)
    with FileLock(str(home / "members.lock")):
        m = config.get_members()
        check(
            a not in m and a not in authn._load_keyring(),
            "Ese agente ya existe. Se conservó su llave.",
            409,
        )
        m[a] = dict(
            rank=rank, channels=["general", "ops"] if rank == 5 else ["general"]
        )
        write(config.MEMBERS_FILE, m)
        return authn.enroll(a)


def init(title, admin):
    title = word(title)
    admin = name(admin)
    home.mkdir(mode=0o700, parents=True, exist_ok=False)
    store.STATE_DIR.mkdir(parents=True, mode=0o700)
    store._ensure_dirs()
    for c in ["general", "ops"]:
        write(store.CHANNELS_DIR / (c + ".json"), [])
    k = create_agent(admin, 5)
    write(settings, dict(title=title))
    return k


def identify(a, key):
    a = name(a)
    entry = authn._load_keyring().get(a, {})
    check(
        bool(key)
        and not entry.get("revoked")
        and hmac.compare_digest(
            hashlib.sha256(key.encode()).hexdigest(), entry.get("key_sha256", "")
        )
        and hierarchy.is_registered(a),
        "Revisa tu agente y la vigencia de la llave.",
        401,
    )
    return a


def signals(a, admin, node=None):
    with lock:
        t = time.monotonic()
        for k in list(seen):
            if t - seen[k] >= 86400:
                del seen[k]
        if node:
            check(
                (a, node) in seen or len(seen) < 1024,
                "Se alcanzó el límite de señales.",
                429,
            )
            seen[a, node] = t
        return [
            dict(
                agent=x,
                node=n,
                seconds=int(t - v),
                state="reciente" if t - v < 90 else "sin señal reciente",
            )
            for (x, n), v in sorted(seen.items(), key=lambda p: -p[1])
            if admin or x == a
        ]


def run(a, key, d):
    a = identify(a, key)
    m = config.get_members()
    admin = m[a]["rank"] == 5
    channels = m[a]["channels"]
    op = d.get("op")
    c = d.get("channel", "general")
    if op == "pulse":
        return dict(
            accepted=True, node=signals(a, admin, alias(d.get("node")))[0]["node"]
        )
    if op == "add":
        check(admin, "Solo administración puede crear agentes.", 403)
        return dict(agent=name(d.get("name")), key=create_agent(d["name"]))
    if op == "status":
        return dict(
            title=json.loads(settings.read_text(encoding="utf8"))["title"],
            me=a,
            admin=admin,
            nodes=signals(a, admin),
            agents=[
                dict(
                    name=x,
                    rank=v["rank"],
                    channels=v["channels"],
                    enrolled=authn.is_enrolled(x),
                )
                for x, v in m.items()
                if admin or x == a
            ],
            channels=[
                dict(
                    name=x,
                    unread=len(store.get_unread(a, x)),
                    total=len(store.read_messages(x, limit=1000000000)),
                )
                for x in channels
            ],
            folders=[
                dict(path=p, detail=v, exists=(home / p).exists())
                for p, v in paths.items()
            ]
            if admin
            else [],
        )
    check(c in channels, "Canal fuera de tus permisos.", 403)
    if op == "read":
        return store.read_messages(c, limit=100)
    if op == "pending":
        return store.get_unread(a, c)
    if op == "ack":
        # Nunca adelantar el cursor por mensajes que llegaron después de la vista.
        target = d.get("id")
        with store._lock_for(store._channel_path(c)):
            msgs = store._load_messages(c)
            check(
                msgs and msgs[-1]["id"] == target,
                "Llegaron cambios. Vuelve a leer antes de confirmar.",
                409,
            )
            with store._lock_for(store._state_path(a)):
                state = store._read_state(a)
                state[c] = target
                store._write_state(a, state)
        return dict(read=target)
    if op == "send":
        parts = []
        for f in fields:
            v = d.get(f)
            check(
                isinstance(v, str) and 0 < len(v.strip()) <= 2000,
                "Completa los cuatro campos, máximo 2000 caracteres por campo.",
            )
            parts.append(f.upper() + ": " + v.strip())
        body = "\n".join(parts)
        ok, why = hierarchy.validate_message(a, body, [], False, c)
        check(ok, why, 403)
        return store.send_message(c, a, body)
    raise HTTPException(404, "Operación desconocida.")


app = FastAPI(openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def guard(req, next):
    if req.headers.get("origin") not in (None, "http://" + req.headers["host"]):
        return JSONResponse({}, 403)
    res = await next(req)
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        }
    )
    return res


@app.get("/")
def page():
    return HTMLResponse(
        Path(__file__).with_name("panel.html").read_text(encoding="utf8")
    )


@app.get("/health")
def health():
    return dict(service="inbeebox-comunidad", status="ok", version="0.2.2")


@app.post("/api")
def api(req: Request, d: dict):
    return run(req.headers.get("x-agent", ""), req.headers.get("x-agent-key", ""), d)


def manage(action, a):
    a = name(a)
    check(settings.exists(), "Primero crea una colmena.")
    with FileLock(str(home / "members.lock")):
        check(hierarchy.is_registered(a), "Agente desconocido.")
        if action == "rotate":
            return dict(agent=a, key=authn.enroll(a))
        return dict(agent=a, revoked=authn.revoke(a))
