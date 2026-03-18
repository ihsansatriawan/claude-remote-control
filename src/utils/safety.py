from __future__ import annotations

import re
from urllib.parse import urlparse


# Characters that could be used for shell injection
_DANGEROUS_CHARS = re.compile(r'[;&|`$(){}\\<>!\n]')


class SafetyChecker:
    def __init__(
        self,
        blocked_commands: list[str],
        confirm_patterns: list[str],
    ):
        self._blocked = blocked_commands
        self._confirm_patterns = confirm_patterns

    def is_blocked(self, command: str) -> bool:
        cmd_lower = command.lower()
        return any(b.lower() in cmd_lower for b in self._blocked)

    def needs_confirmation(self, command: str) -> bool:
        cmd_lower = command.lower()
        return any(p.lower() in cmd_lower for p in self._confirm_patterns)

    @staticmethod
    def sanitize_url(url: str) -> str | None:
        if _DANGEROUS_CHARS.search(url):
            return None
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return None
        return url

    @staticmethod
    def sanitize_arg(arg: str) -> str | None:
        if _DANGEROUS_CHARS.search(arg):
            return None
        return arg
