"""Prueba aislada de entrega, permisos y revocación en INBEEBOX Comunidad."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from queue import Queue, Empty
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

# Este cliente viaja por stdin. Usa solo la biblioteca estándar.
PEER = r'''
import hashlib, json, sys
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

opener = build_opener(ProxyHandler({}), NoRedirect())
cfg = json.loads(sys.stdin.readline())

def need(ok):
    if not ok:
        raise RuntimeError("verificación del receptor fallida")

def call(op, expected=200, **kw):
    req = Request("http://127.0.0.1:%d/api" % cfg["port"],
                  json.dumps(dict(op=op, **kw)).encode(),
                  {"Content-Type":"application/json", "X-Agent":"RECEPTOR",
                   "X-Agent-Key":cfg["key"]})
    try:
        with opener.open(req,timeout=6) as r:
            need(r.status == expected)
            return json.load(r)
    except HTTPError as e:
        need(e.code == expected)
        return e.code

need(call("status")["me"] == "RECEPTOR")
need(call("pulse",node="equipo-b")["accepted"])
denied = call("read",expected=403,channel="ops")
messages = call("pending")
need(len(messages)==1 and messages[0]["sender"]=="EMISOR")
m=messages[0]
digest=hashlib.sha256(m["content"].encode()).hexdigest()
need(call("ack",id=m["id"])["read"]==m["id"] and not call("pending"))
answer=call("send",base=m["id"],centro="Prueba de entrega",accion=digest,veredicto="RECIBIDO")
print(json.dumps(dict(id=answer["id"],denied=denied)),flush=True)
need(sys.stdin.readline().strip()=="revocada")
print(json.dumps(dict(revoked=call("status",expected=401))),flush=True)
'''


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def command(args, port):
    bootstrap = 'import sys,json;exec(json.loads(sys.stdin.readline()))'
    if args.local:
        return [sys.executable, "-I", "-B", "-u", "-c", bootstrap], port
    require(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.@-]*", args.ssh),
            "Usa un alias SSH o usuario@equipo.")
    require(1024 <= args.puerto <= 65535, "Puerto remoto inválido.")
    cmd = ["ssh", "-T", "-a", "-x", "-S", "none", "-o", "ControlMaster=no",
           "-o", "ExitOnForwardFailure=yes", "-o", "StrictHostKeyChecking=yes",
           "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=10",
           "-o", "ServerAliveCountMax=2"]
    if args.config:
        cmd.extend(["-F", str(args.config)])
    cmd.extend(["-R", f"127.0.0.1:{args.puerto}:127.0.0.1:{port}", args.ssh,
                f'{args.python} -I -B -u -c "{bootstrap}"'])
    return cmd, args.puerto


def read_lines(stream, queue):
    for line in stream:
        queue.put(line)
    queue.put(None)


def receive(queue):
    try:
        line = queue.get(timeout=90)
    except Empty:
        raise RuntimeError("El receptor excedió el tiempo de espera.") from None
    require(line, "El receptor se desconectó. Revisa SSH, Python y el puerto remoto.")
    return json.loads(line)


def verify(args, port, admin, peer):
    import bee
    import hub

    def call(op, **kw):
        return bee.request(f"http://127.0.0.1:{port}", "EMISOR", admin, dict(op=op, **kw))

    run = secrets.token_hex(16)
    call("pulse", node="equipo-a")
    msg = call("send", base=run, centro="Prueba de entrega",
               accion="Confirmar identificador y huella", veredicto="PENDIENTE")
    digest = hashlib.sha256(msg["content"].encode()).hexdigest()
    cli, remote_port = command(args, port)
    q = Queue()
    with subprocess.Popen(cli, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf8") as proc:
        try:
            threading.Thread(target=read_lines, args=(proc.stdout, q), daemon=True).start()
            proc.stdin.write(json.dumps(PEER) + "\n")
            proc.stdin.write(json.dumps(dict(port=remote_port, key=peer)) + "\n")
            proc.stdin.flush()
            answer = receive(q)
            require(answer["denied"] == 403, "No se confirmó el aislamiento de ops.")
            rows = call("pending")
            require(len(rows) == 2, "Número de mensajes inesperado.")
            reply = rows[-1]
            expected = (f"BASE: {msg['id']}\nCENTRO: Prueba de entrega\n"
                        f"ACCION: {digest}\nVEREDICTO: RECIBIDO")
            require(reply["id"] == answer["id"] and reply["sender"] == "RECEPTOR"
                    and reply["content"] == expected, "Acuse no correlacionado.")
            require(call("ack", id=reply["id"])["read"] == reply["id"]
                    and not call("pending"), "Cursor de lectura incorrecto.")
            call("pulse", node="equipo-a")
            nodes = {(n["agent"], n["node"]) for n in call("status")["nodes"]
                     if n["state"] == "reciente"}
            require(nodes == {("EMISOR", "equipo-a"), ("RECEPTOR", "equipo-b")},
                    "Falta una señal reciente.")
            require(hub.manage("revoke", "RECEPTOR")["revoked"], "Falló la revocación.")
            proc.stdin.write("revocada\n")
            proc.stdin.flush()
            require(receive(q)["revoked"] == 401, "La llave revocada sigue activa.")
            require(proc.wait(timeout=10) == 0, "El cliente no finalizó correctamente.")
        finally:
            if proc.poll() is None:
                proc.kill()

    return dict(resultado="PASS_INTERCAMBIO", transporte="local" if args.local else "SSH",
                equipos_fisicos="sin verificación independiente",
                utc=datetime.now(timezone.utc).isoformat(), corrida=run,
                reto=msg["id"], sha256_contenido=digest, acuse=reply["id"],
                lecturas_confirmadas=2, senales_recientes_antes_de_revocar=2,
                canal_restringido_http=403, llave_revocada_http=401)


def run_test(args):
    with tempfile.TemporaryDirectory(prefix="inbeebox-qa-") as temp:
        os.environ["INBEEBOX_HOME"] = str(Path(temp) / "hub")
        import hub
        import uvicorn
        require(hub.home == (Path(temp) / "hub").resolve(), "Entorno de prueba inválido.")
        admin = hub.init("Validación aislada", "EMISOR")
        peer = hub.create_agent("RECEPTOR")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(hub.app, log_level="error", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.05)
                require(server.started, "El hub temporal no arrancó.")
                return verify(args, port, admin, peer)
            finally:
                server.should_exit = True
                thread.join(5)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", action="store_true", help="Ensayo en una máquina")
    mode.add_argument("--ssh", metavar="DESTINO", help="Segundo equipo autorizado")
    p.add_argument("--puerto", type=int, default=18764, help="Puerto remoto del túnel")
    p.add_argument("--python", choices=["python3", "python"], default="python3")
    p.add_argument("--config", type=Path, help="Configuración SSH opcional")
    p.add_argument("--recibo", type=Path, help="Archivo JSON nuevo para el comprobante")
    args = p.parse_args()
    try:
        result = run_test(args)
        receipt = json.dumps(result, ensure_ascii=False, indent=2)
        print(receipt)
        if args.recibo:
            with args.recibo.open("x", encoding="utf8") as f:
                f.write(receipt + "\n")
    except (Exception, KeyboardInterrupt) as exc:
        detail = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        print(json.dumps(dict(resultado="INCOMPLETO", detalle=detail)), file=sys.stderr)
        sys.exit(1)
