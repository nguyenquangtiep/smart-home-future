"""Write evaluation evidence without silently replacing earlier evidence (ADR 0015, section 16.8).

Every evaluation runner writes through ``write_evidence``. The file is created exclusively, so a
second run with the same output path fails instead of destroying the first result. Replacing a file
is allowed only when the person passes ``--allow-overwrite`` on purpose.
"""

from __future__ import annotations

from pathlib import Path


class EvidenceExistsError(FileExistsError):
    """The output path already holds evidence, and overwriting was not authorized."""


def write_evidence(path: Path, text: str, *, allow_overwrite: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if allow_overwrite else "x"
    try:
        with path.open(mode, encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except FileExistsError as exc:
        raise EvidenceExistsError(
            f"evidence already exists and was not overwritten: {path} "
            "(choose a new path, or pass --allow-overwrite on purpose)"
        ) from exc
