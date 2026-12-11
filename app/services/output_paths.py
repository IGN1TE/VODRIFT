"""Safe output path helpers for generated media."""

from pathlib import Path


def unique_output_path(path: Path) -> Path:
    """Return a non-existing sibling path without overwriting existing user media."""
    path = Path(path)
    candidate = path
    index = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        index += 1
    return candidate
