#!/usr/bin/env python3
"""check_no_private.py — guardia: nada privado entra a un repo publico.

Revisa los archivos del repo y falla (exit 1) si encuentra datos que solo
tienen sentido en la instalacion de UNA persona: IPs reales, rutas de usuario,
tokens, estado de runtime o mensajes reales de canales.

Uso:
    python tools/check_no_private.py [RAIZ] [--deny ARCHIVO]

RAIZ      carpeta a revisar (por defecto, la raiz del repo de este script).
--deny    lista extra de terminos prohibidos, uno por linea. Sirve para que
          cada quien vete sus propios nombres de maquina o de usuario sin
          escribirlos dentro del repo publico.

Solo usa la biblioteca estandar. Corre igual en Linux, macOS, Windows y Termux.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist"}
SKIP_FILES = {"go.sum"}

# Rangos reservados para documentacion (RFC 5737): se pueden usar en ejemplos.
_DOC_IP = re.compile(r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}$")

# (id, descripcion, regex). Los patrones de token exigen el cuerpo del token,
# asi que un prefijo suelto dentro de un filtro de secretos no dispara nada.
CONTENT_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    # Ojo: aqui no se escribe ninguna IP completa de ese rango, ni de ejemplo:
    # el exportador la tomaria por un dato real y la cambiaria.
    ("ip-malla", "IP de malla privada (rango CGNAT 100.64/10, Tailscale/Headscale)",
     re.compile(r"(?<![\d.])100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("host-malla", "nombre de maquina en una malla (*.ts.net)",
     re.compile(r"\b[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b", re.I)),
    ("ip-lan", "IP de red local (192.168.x.x, 10.x.x.x, 172.16-31.x.x)",
     re.compile(r"(?<![\d.])(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
                r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\d.])")),
    ("ruta-usuario", "ruta dentro de la carpeta de un usuario de Windows",
     re.compile(r"(?:[A-Za-z]:[\\/]+|/[a-z]/)Users[\\/]+(?!usuario\b|ejemplo\b|Public\b)[^\\/\s\"'<>|]+", re.I)),
    ("token", "token o llave con pinta de real",
     re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
                r"|AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16}|hf_[A-Za-z0-9]{30,}"
                r"|tskey-[a-z]+-[A-Za-z0-9]{8,}|\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"
                r"|BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
]

# Archivos que no deben existir en un repo publico, por nombre.
FORBIDDEN_PATHS: list[tuple[str, str]] = [
    (".env", "archivo .env"),
    ("*/.env", "archivo .env"),
    (".state/*", "estado local de runtime (.state/)"),
    ("*/.state/*", "estado local de runtime (.state/)"),
    (".pids/*", "estado local de runtime (.pids/)"),
    ("CHECKPOINT_*", "checkpoint de una sesion de trabajo"),
    ("*/CHECKPOINT_*", "checkpoint de una sesion de trabajo"),
    ("*.bak", "respaldo suelto"),
    ("*.bak-*", "respaldo suelto"),
    ("*HANDOFF*", "handoff interno entre agentes"),
    ("channels/secretos.json", "canal de secretos"),
]


def list_files(root: Path) -> list[Path]:
    """Archivos a revisar: los que git trackea, o todos si no hay repo."""
    if (root / ".git").exists():
        try:
            out = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z"],
                check=True, capture_output=True,
            ).stdout.decode("utf-8", "replace")
            return [root / p for p in out.split("\0") if p]
        except (OSError, subprocess.CalledProcessError):
            pass
    files = []
    for path in root.rglob("*"):
        if path.is_file() and not (set(path.relative_to(root).parts) & SKIP_DIRS):
            files.append(path)
    return files


def load_deny(path: Path | None) -> list[re.Pattern[str]]:
    if path is None:
        return []
    patterns = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        term = line.split("=>", 1)[0].strip()
        if term.startswith("re:"):
            patterns.append(re.compile(term[3:].strip(), re.I))
        elif term:
            patterns.append(re.compile(
                r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.I))
    return patterns


def check_channel_file(rel: str, text: str) -> str | None:
    """Un canal publicado va vacio: los mensajes son datos de quien lo corre."""
    if not fnmatch.fnmatch(rel, "channels/*.json"):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return "canal ilegible (no es JSON)"
    count = len(data) if isinstance(data, list) else len(data.get("messages", [])) \
        if isinstance(data, dict) else 0
    return f"canal con {count} mensaje(s) guardado(s)" if count else None


def scan(root: Path, deny: list[re.Pattern[str]]) -> list[str]:
    findings: list[str] = []
    for path in sorted(list_files(root)):
        rel = path.relative_to(root).as_posix()
        if path.name in SKIP_FILES or not path.is_file():
            continue
        for pattern, why in FORBIDDEN_PATHS:
            if fnmatch.fnmatch(rel, pattern) and not rel.endswith(".example"):
                findings.append(f"{rel}: [archivo] {why}")
                break
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binario: no se revisa por contenido
        channel_problem = check_channel_file(rel, text)
        if channel_problem:
            findings.append(f"{rel}: [canal] {channel_problem}")
        for lineno, line in enumerate(text.splitlines(), 1):
            for rule_id, why, regex in CONTENT_RULES:
                for match in regex.finditer(line):
                    if rule_id.startswith("ip-") and _DOC_IP.match(match.group(0)):
                        continue
                    findings.append(f"{rel}:{lineno}: [{rule_id}] {why}")
            for regex in deny:
                if regex.search(line):
                    findings.append(f"{rel}:{lineno}: [vetado] termino de la lista --deny")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guardia: nada privado en un repo publico.")
    parser.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--deny", default=None, help="archivo con terminos prohibidos extra")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    deny = load_deny(Path(args.deny)) if args.deny else []
    findings = scan(root, deny)

    for item in findings:
        print(item)
    total = len(list_files(root))
    if findings:
        print(f"\nBLOQUEADO: {len(findings)} hallazgo(s) en {total} archivo(s) revisados.")
        print("Quita el dato o cambialo por un ejemplo generico antes de subir.")
        return 1
    print(f"LIMPIO: 0 hallazgos en {total} archivo(s) revisados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

