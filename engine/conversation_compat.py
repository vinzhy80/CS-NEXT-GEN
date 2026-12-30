"""Public Conversation naming over legacy internal work-record storage."""
from __future__ import annotations
from typing import Any

_PUBLIC_KEY_ALIASES = {
    "project_id": "conversation_id",
    "project_title": "conversation_title",
    "project_status": "conversation_status",
    "project": "conversation",
    "edit_project_id": "edit_sequence_id",
    "edit_projects": "edit_sequences",
}


def publicize_conversation_scope(value: Any) -> Any:
    """Normalize nested API/tool output without mutating stored records."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            public_key = _PUBLIC_KEY_ALIASES.get(str(key), key)
            if public_key in result:
                continue
            result[public_key] = publicize_conversation_scope(item)
        return result
    if isinstance(value, list):
        return [publicize_conversation_scope(item) for item in value]
    if isinstance(value, tuple):
        return [publicize_conversation_scope(item) for item in value]
    return value
