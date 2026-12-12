"""Deterministic long-form and weekly compilation assembly planning."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone
from pathlib import Path

@dataclass(frozen=True)
class CompilationClip:
    path: Path
    start_seconds: float
    duration_seconds: float
    title: str = ""

def build_compilation_manifest(clips:list[CompilationClip],destination:Path,*,title:str)->Path:
    if not title.strip(): raise ValueError("Compilation title is required.")
    if not clips: raise ValueError("At least one clip is required.")
    lines=["# VODRIFT compilation manifest",f"title={title.strip()}",
           f"created_at={datetime.now(timezone.utc).isoformat()}"]
    for clip in clips:
        path=Path(clip.path).expanduser().resolve()
        if not path.is_file(): raise FileNotFoundError(path)
        if clip.start_seconds<0 or clip.duration_seconds<=0: raise ValueError("Clip ranges must be positive.")
        # JSON-lines-like escaped fields keep paths with spaces safe for downstream tooling.
        import json
        lines.append(json.dumps({"path":str(path),"start":clip.start_seconds,
                                 "duration":clip.duration_seconds,"title":clip.title},ensure_ascii=False))
    output=Path(destination); output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text("\n".join(lines)+"\n",encoding="utf-8")
    return output
