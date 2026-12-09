"""Message store — CRUD for JSON-based chat messages with atomic writes."""

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock

from .hierarchy import normalize_channel, normalize_agent

CHANNELS_DIR = Path(__file__).parent.parent / "channels"
STATE_DIR = Path(__file__).parent.parent / ".state"


def _lock_for(path: Path) -> FileLock:
    """File-level lock for read-modify-write operations on a JSON data file."""
    return FileLock(str(path) + ".lock")


def _ensure_dirs():
    CHANNELS_DIR.mkdir(exist_ok=True)
    STATE_DIR.mkdir(exist_ok=True)


def _channel_path(channel: str) -> Path:
    """Parche 3: Sanitize channel name before building path."""
    _ensure_dirs()
    safe_channel = normalize_channel(channel)
    return CHANNELS_DIR / f"{safe_channel}.json"


def _state_path(agent: str) -> Path:
    """Parche 3: Sanitize agent name for state files."""
    _ensure_dirs()
    safe_agent = normalize_agent(agent)
    return STATE_DIR / f"{safe_agent}.json"


def _read_state(agent: str) -> dict:
    state_file = _state_path(agent)
    if state_file.exists():
        return json.loads(state_file.read_text(encoding="utf-8"))
    return {}


def _write_state(agent: str, state: dict):
    _atomic_json_write(_state_path(agent), state)


def _load_messages(channel: str) -> list:
    path = _channel_path(channel)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _save_messages(channel: str, messages: list):
    """Parche 7: Atomic write via temp file + rename."""
    path = _channel_path(channel)
    _atomic_json_write(path, messages)


def _atomic_json_write(path: Path, data):
    """Write JSON atomically: write to temp, then rename.

    Parche 7: Prevents corrupt JSON if multiple agents write concurrently.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent),
        suffix=".tmp",
        prefix=path.stem + "_",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        # Atomic rename (same directory = same filesystem)
        os.replace(tmp_path, str(path))
    except Exception:
        # Clean up temp file on failure
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _has_veredicto(content: str) -> bool:
    """Check if content contains VEREDICTO section (trilineal compliance)."""
    import re
    return bool(re.search(r"VEREDICTO\s*:", content, re.IGNORECASE))


def send_message(channel: str, sender: str, content: str, mentions: list = None, broadcast: bool = False) -> dict:
    """Send a message. Channel and sender are sanitized internally.
    
    Trilineal enforcement: if VEREDICTO is missing, message is flagged as HOLD
    with a recommendation for the next iteration.
    """
    now = datetime.now(timezone.utc)
    msg_id = f"msg-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    safe_sender = normalize_agent(sender)

    has_veredicto = _has_veredicto(content)

    msg = {
        "id": msg_id,
        "timestamp": now.isoformat(),
        "sender": safe_sender,
        "channel": normalize_channel(channel),
        "type": "text",
        "content": content,
        "mentions": [normalize_agent(m) for m in (mentions or [])],
        "broadcast": broadcast,
        "reply_to": None,
        "trilineal": has_veredicto,
        "status": "active" if has_veredicto else "hold",
    }

    if not has_veredicto:
        msg["hold_reason"] = "Sin VEREDICTO — reescribir con BASE/CENTRO/ACCION/VEREDICTO"
        msg["next_iteration"] = "Agregar VEREDICTO al final del mensaje"

    channel_path = _channel_path(channel)
    with _lock_for(channel_path):
        messages = _load_messages(channel)
        messages.append(msg)
        _save_messages(channel, messages)

    return msg


def read_messages(channel: str, agent: str = None, mentions_only: bool = False, limit: int = 50) -> list:
    channel_path = _channel_path(channel)
    with _lock_for(channel_path):
        messages = _load_messages(channel)

    if agent and mentions_only:
        agent_upper = normalize_agent(agent)
        messages = [m for m in messages if agent_upper in m.get("mentions", []) or m.get("broadcast")]

    return messages[-limit:]


def list_channels() -> list:
    _ensure_dirs()
    channels = []
    for f in sorted(CHANNELS_DIR.glob("*.json")):
        with _lock_for(f):
            messages = json.loads(f.read_text(encoding="utf-8"))
        all_senders = set()
        for m in messages:
            all_senders.add(m["sender"])
            for mention in m.get("mentions", []):
                all_senders.add(mention)
        channels.append({
            "name": f.stem,
            "message_count": len(messages),
            "member_count": len(all_senders),
            "description": _channel_description(f.stem),
        })
    return channels


def mark_read(agent: str, channel: str):
    channel_path = _channel_path(channel)
    state_path = _state_path(agent)
    # Lock order is fixed to avoid deadlocks when both channel/state are needed.
    with _lock_for(channel_path):
        messages = _load_messages(channel)
        if not messages:
            return
        with _lock_for(state_path):
            state = _read_state(agent)
            state[normalize_channel(channel)] = messages[-1]["id"]
            _write_state(agent, state)


def get_unread(agent: str, channel: str) -> list:
    safe_channel = normalize_channel(channel)
    channel_path = _channel_path(channel)
    state_path = _state_path(agent)

    # Keep same lock order as mark_read: channel first, then state.
    with _lock_for(channel_path):
        messages = _load_messages(channel)
        with _lock_for(state_path):
            state = _read_state(agent)
            last_read_id = state.get(safe_channel, "")

    if not last_read_id:
        return messages
    for i, m in enumerate(messages):
        if m["id"] == last_read_id:
            return messages[i + 1:]
    return messages


def _channel_description(name: str) -> str:
    return {"general": "Mensajes de la comunidad", "ops": "Operaciones"}.get(name, "Canal adicional")
