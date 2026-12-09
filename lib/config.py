"""Configuration — agents, channels, and permissions."""

import json
from pathlib import Path

MEMBERS_FILE = Path(__file__).parent.parent / "members.json"
SEATS_FILE = Path(__file__).parent.parent / "sillas.json"

ROLES = ("admin", "agent", "observer")


class RosterError(ValueError):
    """El cambio pedido al roster no se puede hacer; el mensaje dice por que."""


def get_members() -> dict:
    if not MEMBERS_FILE.exists():
        return {}
    return json.loads(MEMBERS_FILE.read_text(encoding="utf-8"))


def get_agent_channels(agent: str) -> list:
    members = get_members()
    agent_upper = agent.upper()
    if agent_upper in members:
        return members[agent_upper].get("channels", [])
    return []


def validate_sender(sender: str) -> bool:
    return sender.upper() in get_members()


def architect_name() -> str | None:
    """Primer agente de rango 5 del roster, o None si no hay ninguno.

    El arquitecto es quien este en members.json con rank 5, no un nombre fijo.
    """
    for name, spec in get_members().items():
        if isinstance(spec, dict) and spec.get("rank") == 5:
            return name
    return None


# ─── Roster: sillas, altas y cambios de nombre ──────────────────


def _save_members(members: dict) -> None:
    tmp = MEMBERS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(members, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(MEMBERS_FILE)


def _clean_name(name: str) -> str:
    from .hierarchy import normalize_agent  # import local: hierarchy importa este modulo

    try:
        return normalize_agent(name)
    except ValueError as exc:
        raise RosterError(str(exc)) from exc


def get_seat_catalog() -> dict:
    """Especialidades conocidas (sillas.json). Las claves con "_" son notas."""
    if not SEATS_FILE.exists():
        return {}
    raw = json.loads(SEATS_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, dict)}


def vacant_seats() -> dict:
    """Sillas del catalogo que hoy no ocupa ningun agente del roster."""
    taken = {
        seat
        for spec in get_members().values()
        if isinstance(spec, dict)
        for seat in spec.get("sillas", [])
    }
    return {seat: info for seat, info in get_seat_catalog().items() if seat not in taken}


def add_member(
    name: str,
    silla: str,
    *,
    modelo: str = "sin-definir",
    channels: list[str] | None = None,
    rank: int | None = None,
    role: str | None = None,
) -> dict:
    """Da de alta un agente. Sin especialidad no entra: una silla, un trabajo.

    Si la silla esta en el catalogo, rango, rol y canales salen de ahi salvo
    que se indiquen. Si es una silla propia, rango y canales son obligatorios.
    """
    agent = _clean_name(name)
    silla = (silla or "").strip().lower()
    if not silla:
        raise RosterError("falta la especialidad: un agente sin silla no entra al roster")
    members = get_members()
    if agent in members:
        raise RosterError(f"{agent} ya existe en el roster")

    seat = get_seat_catalog().get(silla, {})
    rank = seat.get("rank") if rank is None else rank
    channels = seat.get("channels") if channels is None else channels
    role = role or seat.get("role") or "agent"
    if rank is None or not channels:
        raise RosterError(
            f"'{silla}' no esta en sillas.json: indica rango y canales, o agrega la silla al catalogo"
        )
    if not isinstance(rank, int) or not 0 <= rank <= 5:
        raise RosterError("el rango va de 0 a 5")
    if role not in ROLES:
        raise RosterError(f"rol invalido: usa uno de {', '.join(ROLES)}")

    spec = {
        "modelo": modelo,
        "sillas": [silla],
        "channels": list(channels),
        "role": role,
        "rank": rank,
    }
    members[agent] = spec
    _save_members(members)
    return spec


def rename_member(old: str, new: str) -> str:
    """Cambia el nombre de un agente y conserva su silla, rango y llave."""
    old_name, new_name = _clean_name(old), _clean_name(new)
    members = get_members()
    if old_name not in members:
        raise RosterError(f"{old_name} no esta en el roster")
    if new_name in members:
        raise RosterError(f"{new_name} ya existe en el roster")
    renamed = {(new_name if key == old_name else key): spec for key, spec in members.items()}
    _save_members(renamed)

    from . import authn  # import local: authn importa hierarchy, que importa este modulo

    authn.rename_key(old_name, new_name)
    return new_name

