from __future__ import annotations

from enum import Enum


class OutputType(Enum):
    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    PROGRESS = "progress"
    CODE = "code"
    PLAIN = "plain"


_PREFIXES = {
    OutputType.SUCCESS: "\u2705 ",
    OutputType.ERROR: "\u274c ",
    OutputType.WARNING: "\u26a0\ufe0f ",
    OutputType.PROGRESS: "\u23f3 ",
    OutputType.CODE: "",
    OutputType.PLAIN: "",
}


def format_output(text: str, output_type: OutputType = OutputType.PLAIN) -> str:
    prefix = _PREFIXES[output_type]
    if output_type == OutputType.CODE:
        return f"```\n{text}\n```"
    return f"{prefix}{text}"


def split_message(
    text: str, max_size: int = 4096, label: bool = False
) -> list[str]:
    if len(text) <= max_size:
        return [text]

    chunks: list[str] = []
    remaining = text

    while remaining:
        if len(remaining) <= max_size:
            chunks.append(remaining)
            break

        effective_max = max_size

        # Try to split at newline
        cut = remaining[:effective_max].rfind("\n")
        if cut > 0:
            chunks.append(remaining[: cut + 1])
            remaining = remaining[cut + 1 :]
            continue

        # Try to split at space
        cut = remaining[:effective_max].rfind(" ")
        if cut > 0:
            chunks.append(remaining[: cut + 1])
            remaining = remaining[cut + 1 :]
            continue

        # Hard cut
        chunks.append(remaining[:effective_max])
        remaining = remaining[effective_max:]

    if label and len(chunks) > 1:
        total = len(chunks)
        chunks = [f"[{i + 1}/{total}] {chunk}" for i, chunk in enumerate(chunks)]

    return chunks
