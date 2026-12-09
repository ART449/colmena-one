"""INBEEBOX Comunidad · cliente de terminal y arranque local."""

import argparse
import getpass
import json
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

fields = ["base", "centro", "accion", "veredicto"]


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, a="", k="", d=None):
    u = urlsplit(url)
    if (
        u.scheme != "http"
        or u.hostname not in ("localhost", "127.0.0.1")
        or u.username
        or u.path.strip("/")
        or u.query
        or u.fragment
    ):
        raise ValueError("Usa un hub local o un túnel SSH a localhost.")
    req = Request(
        url.rstrip("/") + ("/api" if d is not None else "/health"),
        None if d is None else json.dumps(d).encode(),
        {"Content-Type": "application/json", "X-Agent": a, "X-Agent-Key": k},
    )
    try:
        with build_opener(ProxyHandler({}), StopRedirect()).open(req, timeout=6) as r:
            return json.load(r)
    except HTTPError as e:
        try:
            reason = json.load(e).get("detail")
        except Exception:
            reason = None
        raise ValueError(
            str(reason or "Solicitud rechazada") + " (HTTP " + str(e.code) + ")"
        ) from None


def safe(s):
    return "".join(c for c in str(s) if c.isprintable() or c == "\n")


def render(v):
    if isinstance(v, list):
        if not v:
            print("Sin registros en esta vista.")
        for row in v:
            render(row)
    elif isinstance(v, dict) and "seconds" in v:
        print(
            safe(f"{v['node']} · {v['agent']} · {v['state']} · hace {v['seconds']} s")
        )
    elif isinstance(v, dict) and "rank" in v:
        print(
            safe(
                f"{v['name']} · rango {v['rank']} · "
                + " ".join("#" + x for x in v["channels"])
                + (" · llave vigente" if v["enrolled"] else " · sin llave")
            )
        )
    elif isinstance(v, dict) and "path" in v:
        print(
            safe(
                v["path"]
                + " · "
                + v["detail"]
                + (" · presente" if v["exists"] else " · ausente")
            )
        )
    elif isinstance(v, dict) and "unread" in v:
        print(safe(f"#{v['name']} · {v['unread']} pendientes de {v['total']}"))
    elif isinstance(v, dict) and "content" in v:
        print(safe(rowtext(v)))
    elif isinstance(v, dict) and "nodes" in v:
        print(safe(v["title"] + " · " + v["me"]))
        render(v["nodes"])
        render(v["channels"])
    elif isinstance(v, dict):
        print(safe("  ·  ".join(str(k) + " " + str(x) for k, x in v.items())))
    else:
        print(safe(v))


def rowtext(v):
    return f"{v['sender']}  #{v['channel']}  {v['timestamp'][:16]} UTC\n{v['id']}\n{v['content']}\n"


def tui(call, url):
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    def gold(s):
        return "\033[1;33m" + s + "\033[0m" if color else s

    note = ""
    while True:
        s = call("status")
        from terminal_ui import choose

        op = choose(s, url, note)
        if op is None:
            if color:
                print("\033[2J\033[H", end="")
            print(
                gold("⬡  INBEEBOX   /   " + s["title"]),
                "\n" + url + "   ·   " + s["me"],
            )
            print("─" * min(64, shutil.get_terminal_size().columns - 1))
            print(
                sum(n["seconds"] < 90 for n in s["nodes"]),
                "señales recientes   ",
                sum(c["unread"] for c in s["channels"]),
                "pendientes",
            )
            render(s["channels"])
            print(gold("\nÚltimas señales"))
            render(s["nodes"][:3])
            print(
                "\n[1] Equipos       [2] Reportar señal\n[3] Agentes       [4] Leer canal\n[5] Escribir"
            )
            if s["admin"]:
                print("[6] Carpetas      [7] Crear agente")
            print("[R] Actualizar    [Q] Salir\n" + note)
            op = input("› ").lower()
        note = ""
        try:
            if op in ("q", "0"):
                return
            if op in ("r", ""):
                continue
            if op in ("1", "3", "6"):
                render(s[{"1": "nodes", "3": "agents", "6": "folders"}[op]])
            elif op == "2":
                n = input("Alias del equipo › ")
                print("Ctrl+C para detener las señales")
                while True:
                    render(call("pulse", node=n))
                    time.sleep(30)
            elif op in ("4", "5"):
                c = input("Canal [general] › ") or "general"
                if op == "4":
                    rows = call("pending", channel=c)
                    render(rows)
                    if (
                        rows
                        and input("¿Marcar estos mensajes como leídos? [s/N] ").lower()
                        == "s"
                    ):
                        render(call("ack", channel=c, id=rows[-1]["id"]))
                    if not rows and input("¿Ver historial? [s/N] ").lower() == "s":
                        render(call("read", channel=c))
                else:
                    d = {f: input(f.capitalize() + " › ") for f in fields}
                    if input("¿Enviar a #" + c + "? [s/N] ").lower() == "s":
                        render(call("send", channel=c, **d))
            elif op == "7" and s["admin"]:
                render(
                    call("add", name=input("Nombre nuevo. Guarda su llave al verla › "))
                )
            else:
                continue
            input("\nEnter para volver ")
        except KeyboardInterrupt:
            note = "Operación detenida."
        except (ValueError, OSError) as e:
            note = safe(e)


def main():
    p = argparse.ArgumentParser(
        description="INBEEBOX · Comunidad. Sin comando abre el menú de terminal."
    )
    p.add_argument("--url", default="http://127.0.0.1:8002")
    p.add_argument("--agent")
    p.add_argument("--key-file", type=Path)
    p.add_argument("--json", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    t = sub.add_parser("init", help="Crear una colmena aislada")
    t.add_argument("--title")
    t.add_argument("--admin")
    t = sub.add_parser("gui", help="Servir el panel local y la API")
    t.add_argument("--port", type=int, default=8002)
    for x in ("health", "status", "nodes", "agents", "folders", "tui"):
        sub.add_parser(x)
    sub.add_parser("add").add_argument("name")
    for x in ("pulse", "watch"):
        sub.add_parser(x).add_argument("node")
    for x in ("read", "pending", "ack", "send", "listen"):
        t = sub.add_parser(x)
        t.add_argument("channel", nargs="?", default="general")
        if x == "ack":
            t.add_argument("id")
        if x == "send":
            for f in fields:
                t.add_argument("--" + f)
    for x in ("rotate", "revoke"):
        t = sub.add_parser(
            x, help="Gestión local de llaves, requiere acceso al directorio del hub"
        )
        t.add_argument("name")
        t.add_argument("--confirm", action="store_true", required=True)
    t = sub.add_parser("start", help="Asistente inicial y panel web")
    t.add_argument("--port", type=int, default=8002)
    sub.add_parser(
        "registry", help="Consultar el registro local opcional de colmenactl"
    )
    o = p.parse_args()
    op = o.cmd or "tui"

    def out(v):
        if o.json:
            print(json.dumps(v, ensure_ascii=False), flush=True)
        else:
            render(v)
            sys.stdout.flush()

    if op == "registry":
        import subprocess

        exe = shutil.which("colmenactl")
        if not exe:
            raise ValueError(
                "Instala colmenactl en el PATH para consultar el registro opcional."
            )
        subprocess.run(
            [exe, "list"] + (["-format", "json"] if o.json else []),
            check=True,
            timeout=15,
        )
        return
    if op in ("rotate", "revoke"):
        import hub

        return out(hub.manage(op, o.name))
    if op in ("init", "gui", "start"):
        import hub

        if op == "start" and not hub.settings.exists():
            print("INBEEBOX · Configura tu primera colmena")
            title = input("Nombre de la colmena › ")
            a = input("Tu identidad [ADMIN] › ") or "ADMIN"
            k = hub.init(title, a)
            print(
                "Agente", a.upper(), "· Llave de acceso (solo se muestra ahora)\n" + k
            )
            input(
                "Guarda la llave en privado. Pulsa Enter para abrir el servicio local. "
            )
        if op == "init":
            a = o.admin or input("Tu agente administrador [ADMIN] › ") or "ADMIN"
            k = hub.init(o.title or input("Nombre de tu colmena › "), a)
            out(dict(agent=a.strip().upper(), key=k, directory=str(hub.home)))
            if not o.json:
                print(
                    "Guarda esta llave ahora. Solo se muestra una vez. Sigue con python bee.py gui"
                )
            return
        if not hub.settings.exists():
            raise ValueError("Primero ejecuta python bee.py init")
        import uvicorn

        print("Abre http://127.0.0.1:" + str(o.port))
        uvicorn.run(hub.app, host="127.0.0.1", port=o.port, access_log=False)
        return
    if op == "health":
        return out(request(o.url))
    a = o.agent or input("Agente › ").strip()
    k = (
        o.key_file.read_text().strip()
        if o.key_file
        else getpass.getpass("Llave (oculta) › ")
    )

    def call(action, **kw):
        return request(o.url, a, k, dict(op=action, **kw))

    if op == "tui":
        return tui(call, o.url)
    if op in ("nodes", "agents", "folders"):
        return out(call("status")[op])
    if op == "add":
        return out(call(op, name=o.name))
    if op == "status":
        return out(call(op))
    if op in ("pulse", "watch"):
        while True:
            out(call("pulse", node=o.node))
            if op == "pulse":
                return
            time.sleep(30)
    if op == "listen":
        # Entrega al proceso por stdout. El operador confirma el cursor por separado.
        emitted = set()
        while True:
            rows = call("pending", channel=o.channel)
            for row in rows:
                if row["id"] not in emitted:
                    out(row)
            emitted = {r["id"] for r in rows}
            time.sleep(3)
    kw = {"channel": o.channel}
    if op == "ack":
        kw["id"] = o.id
    if op == "send":
        kw.update({f: getattr(o, f) or input(f.capitalize() + " › ") for f in fields})
    out(call(op, **kw))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
    except Exception as e:
        msg = getattr(e, "detail", str(e))
        if isinstance(e, FileExistsError):
            msg = "El directorio ya existe. Se conservó intacto. Usa gui o elige otro INBEEBOX_HOME."
        print(
            json.dumps({"error": safe(msg)}, ensure_ascii=False)
            if "--json" in sys.argv
            else safe(msg),
            file=sys.stderr,
        )
        sys.exit(1)
