"""Autenticacion de agentes — cierra el hueco de identidad declarada.

El API autorizaba por rango (members.json) pero nunca autenticaba: cualquier
cliente podia declarar actor=USUARIO y pasar el gate de rango 5. Mismo hoyo que
el punto 6 de colmenactl, mismo remedio: un llavero que guarda SOLO huellas
sha256 de llaves, nunca la llave.

Modelo:
- El llavero vive en .state/agent_keys.json (gitignoreado, junto al resto del
  estado local). Si NO existe, el hub opera en modo legacy: identidad declarada,
  comportamiento identico al previo. Nada se rompe hasta que se enrola la
  primera llave.
- Un agente ENROLADO debe presentar su llave (header X-Agent-Key) en toda
  accion de escritura. Llave ausente, incorrecta o revocada -> 401.
- Existiendo llavero, un agente NO enrolado ya no puede escribir: 401. Mientras
  un solo agente siguiera operando con identidad declarada, cualquiera que
  alcanzara el puerto podia escribir a su nombre, y si ese agente era de rango
  alto, con su rango. El primer enrolamiento cierra el hub entero: a partir de
  ahi se enrola a cada agente que vaya a escribir.

Enrolamiento (imprime la llave UNA vez; solo el hash toca disco):

    python -m lib.authn enroll USUARIO
    python -m lib.authn revoke MIMO
    python -m lib.authn list
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from .hierarchy import normalize_agent

KEYRING_FILE = Path(__file__).parent.parent / ".state" / "agent_keys.json"
KEY_HEADER = "X-Agent-Key"


class IdentityError(Exception):
    """La identidad declarada no se pudo autenticar. Mapea a HTTP 401."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _load_keyring() -> dict:
    if not KEYRING_FILE.exists():
        return {}
    return json.loads(KEYRING_FILE.read_text(encoding="utf-8"))


def _save_keyring(keyring: dict) -> None:
    KEYRING_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = KEYRING_FILE.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(keyring, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    tmp.replace(KEYRING_FILE)


def keyring_exists() -> bool:
    return KEYRING_FILE.exists()


def is_enrolled(agent: str) -> bool:
    entry = _load_keyring().get(normalize_agent(agent))
    return entry is not None and not entry.get("revoked", False)


def verify(agent: str, presented_key: str | None) -> None:
    """Autentica al agente declarado, o levanta IdentityError.

    Sin llavero -> modo abierto, pasa. Agente enrolado -> la llave presentada
    debe hashear a su huella. Agente revocado -> rechazado aunque la llave
    coincida. Agente sin entrada, existiendo llavero -> rechazado: un hub con
    llaves no acepta escrituras por nombre declarado.
    """
    keyring = _load_keyring()
    if not keyring:
        return
    entry = keyring.get(normalize_agent(agent))
    if entry is None:
        name = normalize_agent(agent)
        raise IdentityError(
            f"{name} no esta enrolado y este hub ya exige llave para escribir. "
            f"Enrola con: python -m lib.authn enroll {name}"
        )
    if entry.get("revoked", False):
        raise IdentityError(f"la llave de {normalize_agent(agent)} esta revocada")
    if not presented_key:
        raise IdentityError(
            f"{normalize_agent(agent)} esta enrolado: falta el header {KEY_HEADER}"
        )
    if not hmac.compare_digest(_fingerprint(presented_key), entry["key_sha256"]):
        raise IdentityError(f"la llave presentada no es la de {normalize_agent(agent)}")


def require_enrolled(agent: str) -> None:
    """Para acciones de rango 5: existiendo llavero, el privilegio exige llave."""
    if keyring_exists() and not is_enrolled(agent):
        name = normalize_agent(agent)
        raise IdentityError(
            f"accion de rango 5 requiere llave enrolada y {name} no tiene. "
            f"Enrola con: python -m lib.authn enroll {name}"
        )


def enroll(agent: str) -> str:
    """Genera una llave nueva, guarda SOLO su huella, y devuelve la llave.

    La llave viaja al operador una sola vez; el archivo jamas la contiene.
    Re-enrolar rota la llave (huella nueva) y levanta cualquier revocacion.
    """
    name = normalize_agent(agent)
    key = secrets.token_urlsafe(32)
    keyring = _load_keyring()
    keyring[name] = {
        "key_sha256": _fingerprint(key),
        "enrolled_at": datetime.now(timezone.utc).isoformat(),
        "revoked": False,
    }
    _save_keyring(keyring)
    return key


def rename_key(old: str, new: str) -> bool:
    """Pasa la huella de un agente a su nombre nuevo. True si tenia llave."""
    keyring = _load_keyring()
    old_name, new_name = normalize_agent(old), normalize_agent(new)
    if old_name not in keyring:
        return False
    keyring[new_name] = keyring.pop(old_name)
    _save_keyring(keyring)
    return True


def revoke(agent: str) -> bool:
    """Marca la llave como revocada. Devuelve False si no estaba enrolado."""
    name = normalize_agent(agent)
    keyring = _load_keyring()
    if name not in keyring:
        return False
    keyring[name]["revoked"] = True
    _save_keyring(keyring)
    return True


def _main(argv: list[str]) -> int:
    usage = "uso: python -m lib.authn {enroll AGENTE | revoke AGENTE | list}"
    if not argv:
        print(usage)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "enroll" and len(args) == 1:
        key = enroll(args[0])
        name = normalize_agent(args[0])
        print(f"llave de {name} (guardala ahora; no vuelve a mostrarse):")
        print(key)
        print(f"huella sha256:{_fingerprint(key)} -> {KEYRING_FILE}")
        return 0
    if cmd == "revoke" and len(args) == 1:
        ok = revoke(args[0])
        print("revocada" if ok else f"{normalize_agent(args[0])} no estaba enrolado")
        return 0 if ok else 1
    if cmd == "list" and not args:
        keyring = _load_keyring()
        if not keyring:
            print("llavero vacio o inexistente (modo legacy)")
            return 0
        for name, entry in sorted(keyring.items()):
            estado = "REVOCADA" if entry.get("revoked") else "activa"
            print(f"{name:20s} {estado:9s} sha256:{entry['key_sha256'][:16]}…")
        return 0
    print(usage)
    return 2


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))

