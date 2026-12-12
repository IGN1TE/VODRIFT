"""Conservative resource and disk-space policies for local processing."""
from __future__ import annotations
import shutil
from pathlib import Path

class ResourceError(RuntimeError): pass

def processing_limits(profile:str, hardware:dict)->dict:
    profile=profile.casefold()
    if profile not in {"auto","lite","balanced","performance"}: raise ValueError("Unknown hardware profile.")
    cores=max(1,int(hardware.get("logical_cores") or 1))
    ram=float(hardware.get("ram_gb") or 0)
    if profile=="auto": profile="lite" if ram and ram<12 else "balanced"
    if profile=="lite": return {"profile":"Lite","parallel_jobs":1,"analysis_seconds":300,"model_device":"cpu"}
    if profile=="performance" and hardware.get("gpu"):
        return {"profile":"Performance","parallel_jobs":min(3,max(1,cores//4)),"analysis_seconds":1800,"model_device":"auto"}
    return {"profile":"Balanced","parallel_jobs":1,"analysis_seconds":900,"model_device":"cpu"}

def require_free_space(path:Path, *, required_bytes:int, reserve_bytes:int=1_000_000_000)->int:
    if required_bytes<0 or reserve_bytes<0: raise ValueError("Space requirements cannot be negative.")
    target=Path(path).expanduser()
    target.mkdir(parents=True,exist_ok=True)
    free=shutil.disk_usage(target).free
    if free < required_bytes+reserve_bytes:
        raise ResourceError(f"Not enough free disk space: need {required_bytes+reserve_bytes} bytes, have {free}.")
    return free
