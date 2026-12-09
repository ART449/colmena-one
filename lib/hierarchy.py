"""Rangos y validación de permisos para INBEEBOX Comunidad."""

import re
from .config import get_members

# === RANK DEFINITIONS ===

RANKS = {
    5: "ARCHITECT",
    4: "SENIOR",
    3: "AUDITOR",
    2: "TACTICAL",
    1: "OPERATOR",
    0: "OBSERVER",
}

RANK_NAMES = {v: k for k, v in RANKS.items()}

# Parche 3: regex para sanitizar nombres de canal y agente
_CHANNEL_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
_AGENT_RE = re.compile(r"^[A-Z0-9_]{1,40}$")

def normalize_channel(channel: str) -> str:
    """Parche 3: Sanitize channel name to prevent path traversal."""
    channel = channel.lower().strip()
    if not _CHANNEL_RE.fullmatch(channel):
        raise ValueError(f"Canal inválido: '{channel}'. Solo [a-z0-9_-], máx 40 chars.")
    return channel


def normalize_agent(agent: str) -> str:
    """Sanitize agent name."""
    agent = agent.upper().strip()
    if not _AGENT_RE.fullmatch(agent):
        raise ValueError(f"Agente inválido: '{agent}'. Solo [A-Z0-9_], máx 40 chars.")
    return agent


# === REGISTRATION CHECKS (Parche 4) ===

def is_registered(agent: str) -> bool:
    """Check if agent is actually registered in members.json."""
    members = get_members()
    return normalize_agent(agent) in members


def get_rank(agent: str) -> int:
    """Parche 4: Returns -1 for unregistered agents instead of 0."""
    members = get_members()
    agent_upper = normalize_agent(agent)
    if agent_upper not in members:
        return -1
    return members[agent_upper].get("rank", 0)


def get_rank_name(agent: str) -> str:
    """Get rank name for an agent."""
    rank = get_rank(agent)
    if rank == -1:
        return "UNREGISTERED"
    return RANKS.get(rank, "OBSERVER")


def is_superior(sender: str, target: str) -> bool:
    """Check if sender outranks target."""
    return get_rank(sender) > get_rank(target)


def is_equal_or_superior(sender: str, target: str) -> bool:
    """Check if sender rank >= target rank."""
    return get_rank(sender) >= get_rank(target)


# === PERMISSION CHECKS ===

def can_send_message(agent: str) -> bool:
    """Parche 4: Requires actual registration, not just rank >= 0."""
    return is_registered(agent)


def can_broadcast(agent: str) -> bool:
    """Only rank 3+ can broadcast (@todos). Checks restrictions override."""
    members = get_members()
    agent_upper = normalize_agent(agent)
    if agent_upper not in members:
        return False
    info = members[agent_upper]
    # Restrictions override: if restrictions.can_broadcast is explicitly False, deny
    restrictions = info.get("restrictions", {})
    if "can_broadcast" in restrictions:
        return restrictions["can_broadcast"]
    return info.get("rank", 0) >= 3


def can_command(agent: str, target: str) -> bool:
    """Can only command equal or lower rank agents. Both must be registered."""
    if not is_registered(agent) or not is_registered(target):
        return False
    # Check restrictions override
    members = get_members()
    agent_upper = normalize_agent(agent)
    info = members.get(agent_upper, {})
    restrictions = info.get("restrictions", {})
    if "can_command" in restrictions and not restrictions["can_command"]:
        return False
    return is_equal_or_superior(agent, target)


def can_mute(agent: str) -> bool:
    """Only rank 4+ can mute agents."""
    return get_rank(agent) >= 4


def can_add_member(agent: str) -> bool:
    """Only ARCHITECT (rank 5) can add members."""
    return get_rank(agent) >= 5


def can_change_rank(agent: str) -> bool:
    """Only ARCHITECT (rank 5) can change ranks."""
    return get_rank(agent) >= 5


def can_delete_message(agent: str) -> bool:
    """Only rank 4+ can delete messages."""
    return get_rank(agent) >= 4


def can_create_channel(agent: str) -> bool:
    """Only rank 4+ can create channels."""
    return get_rank(agent) >= 4


def can_moderate(agent: str, target: str) -> bool:
    """Can moderate (mute/remove) equal or lower rank."""
    return is_equal_or_superior(agent, target)


# === SANDBOX CHECKS ===

def is_sandbox(agent: str) -> bool:
    """Check if agent is in sandbox mode."""
    members = get_members()
    agent_upper = normalize_agent(agent)
    if agent_upper not in members:
        return False
    return members[agent_upper].get("sandbox", False)


def can_send_to_channel(agent: str, channel: str) -> tuple:
    """Check if agent can write to a specific channel."""
    members = get_members()
    agent_upper = normalize_agent(agent)

    if agent_upper not in members:
        return False, f"{agent_upper} no registrado."

    info = members[agent_upper]

    # ARCHITECT (rank 5) can write anywhere
    if info.get("rank", 0) >= 5:
        return True, ""

    # Check write_channels restriction (for sandbox AND non-sandbox agents)
    restrictions = info.get("restrictions", {})
    if "write_channels" in restrictions:
        write_channels = restrictions["write_channels"]
        if channel not in write_channels:
            mode = "SANDBOX" if info.get("sandbox", False) else "OBSERVER"
            return False, f"{agent_upper} ({mode}) solo puede escribir en: {write_channels}"
        return True, ""

    # Sandbox agents without explicit write_channels: deny by default
    if info.get("sandbox", False):
        return False, f"{agent_upper} (SANDBOX) sin write_channels definido."

    # Regular agents: must belong to channel
    agent_channels = info.get("channels", [])
    if channel not in agent_channels:
        return False, f"{agent_upper} no pertenece al canal #{channel}."

    return True, ""


# Parche 2: Validación de lectura por canal
def can_read_channel(agent: str, channel: str) -> tuple:
    """Check if agent can read a specific channel. Returns (allowed, reason)."""
    members = get_members()
    agent_upper = normalize_agent(agent)

    if agent_upper not in members:
        return False, f"{agent_upper} no registrado."

    info = members[agent_upper]

    # ARCHITECT (rank 5) can read anything
    if info.get("rank", 0) >= 5:
        return True, ""

    # Build read set: channels + read_only_channels from restrictions
    read_channels = set(info.get("channels", []))
    restrictions = info.get("restrictions", {})
    read_channels.update(restrictions.get("read_only_channels", []))

    if channel not in read_channels:
        return False, f"{agent_upper} no puede leer #{channel}."

    return True, ""


def validate_read(agent: str, channel: str) -> tuple:
    """Validate read permission for a channel."""
    safe_channel = normalize_channel(channel)
    return can_read_channel(agent, safe_channel)


def get_sandbox_info(agent: str) -> dict:
    """Get sandbox restrictions for an agent."""
    members = get_members()
    agent_upper = normalize_agent(agent)
    if agent_upper not in members:
        return {}
    info = members[agent_upper]
    if not info.get("sandbox", False):
        return {"sandbox": False}
    return {
        "sandbox": True,
        "rank": info.get("rank", 0),
        "restrictions": info.get("restrictions", {}),
        "write_channels": info.get("restrictions", {}).get("write_channels", []),
        "read_only_channels": info.get("restrictions", {}).get("read_only_channels", []),
    }


# === VALIDATION ===

def validate_broadcast(agent: str) -> tuple:
    """Validate if agent can broadcast."""
    if can_broadcast(agent):
        return True, ""
    rank_name = get_rank_name(agent)
    return False, f"{agent} ({rank_name}) no tiene permiso para broadcast. Requiere AUDITOR (3) o superior."


def validate_command(agent: str, target: str) -> tuple:
    """Validate if agent can command target."""
    if not is_registered(target):
        return False, f"{target} no está registrado en Colmena."
    if can_command(agent, target):
        return True, ""
    agent_rank = get_rank_name(agent)
    target_rank = get_rank_name(target)
    return False, f"{agent} ({agent_rank}) no puede comandar a {target} ({target_rank}). Rango insuficiente."


def validate_message(agent: str, content: str, mentions: list, broadcast: bool, channel: str = None) -> tuple:
    """Full validation of a message before sending."""
    # Parche 3: Sanitize channel name
    if channel:
        try:
            safe_channel = normalize_channel(channel)
        except ValueError as e:
            return False, str(e)
        # Check write permission
        ok, reason = can_send_to_channel(agent, safe_channel)
        if not ok:
            return False, reason

    # Check broadcast permission
    if broadcast:
        ok, reason = validate_broadcast(agent)
        if not ok:
            return False, reason

    # Sandbox agents cannot broadcast at all (defense in depth)
    if broadcast and is_sandbox(agent):
        return False, f"{agent} (SANDBOX) no puede hacer broadcast."

    # Check command permission for each mention
    for target in mentions:
        ok, reason = validate_command(agent, target)
        if not ok:
            return False, reason

    return True, ""


# === HIERARCHY REPORT ===

def get_hierarchy_tree() -> str:
    """Generate ASCII hierarchy tree."""
    members = get_members()
    by_rank = {}
    for name, info in members.items():
        rank = info.get("rank", 0)
        if rank not in by_rank:
            by_rank[rank] = []
        by_rank[rank].append(name)

    lines = ["COLMENA HIERARCHY", "=" * 50]
    for rank_num in sorted(by_rank.keys(), reverse=True):
        rank_name = RANKS.get(rank_num, "OBSERVER")
        agents = sorted(by_rank[rank_num])
        lines.append(f"  [{rank_num}] {rank_name}")
        for agent in agents:
            modelo = members[agent].get("modelo", "?")
            sandbox_tag = " [SANDBOX]" if members[agent].get("sandbox", False) else ""
            lines.append(f"      ├── {agent} ({modelo}){sandbox_tag}")
    lines.append("=" * 50)
    return "\n".join(lines)

