"""Conservative hardware detection for Lite/Balanced/Performance profiles."""
from __future__ import annotations

import platform
import shutil
import subprocess

try:
    import psutil
except ImportError:
    psutil = None


def detect_hardware() -> dict[str, object]:
    ram_gb = round(psutil.virtual_memory().total / (1024**3), 1) if psutil else 0.0
    gpu = None
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            result = subprocess.run(
                [nvidia_smi, "--query-gpu=name", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                gpu = result.stdout.strip().splitlines()[0]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {
        "os": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "logical_cores": psutil.cpu_count(logical=True) if psutil else None,
        "ram_gb": ram_gb,
        "gpu": gpu,
    }


def recommended_profile(hardware: dict[str, object]) -> str:
    ram = float(hardware.get("ram_gb") or 0)
    gpu = hardware.get("gpu")
    if ram and ram < 12:
        return "Lite"
    if gpu and ram >= 16:
        return "Performance"
    return "Balanced"
