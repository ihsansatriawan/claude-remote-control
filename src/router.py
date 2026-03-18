from __future__ import annotations

BUILTIN_COMMANDS = {"help", "start", "sessions", "session", "logs", "dryrun", "confirm", "cancel", "unlock"}
CLAUDE_PREFIXES = {"claude", "claude_session", "claude_resume", "claude_stop", "claude_cd", "claude_timeout", "claude_attach", "claude_detach"}


def classify_message(
    text: str,
    known_commands: set[str],
) -> tuple[str, str, str]:
    """Classify a message into (type, command, arg).

    Types: "predefined", "claude", "builtin", "freeform"
    """
    text = text.strip()

    if not text.startswith("/"):
        return ("freeform", "", text)

    # Parse /command arg
    parts = text[1:].split(None, 1)
    command = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""

    if command in BUILTIN_COMMANDS:
        return ("builtin", command, arg)
    if command in CLAUDE_PREFIXES:
        return ("claude", command, arg)
    if command in known_commands:
        return ("predefined", command, arg)

    # Unknown /command — treat as freeform
    return ("freeform", "", text)
