import psutil
import platform
import cpuinfo
import os
from functools import lru_cache


def safe(function, default=None):
    """One failed reading should not break the whole report."""

    try:
        return function()
    except Exception:
        return default


@lru_cache(maxsize=1)
def get_cpu_name():
    # cpuinfo is slow, so read the name only once.
    return safe(
        lambda: cpuinfo.get_cpu_info().get("brand_raw")
    ) or platform.processor() or "Unknown"


def to_gb(value):
    return round(value / (1024 ** 3), 2)


def get_memory_info():
    memory = psutil.virtual_memory()

    return {
        "total_gb": to_gb(memory.total),
        "used_gb": to_gb(memory.used),
        "available_gb": to_gb(memory.available),
        "usage_percent": memory.percent
    }


def get_disk_info():
    root = os.environ.get("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
    disk = psutil.disk_usage(root)

    return {
        "total_gb": to_gb(disk.total),
        "used_gb": to_gb(disk.used),
        "free_gb": to_gb(disk.free),
        "usage_percent": disk.percent
    }


def get_system_info():
    frequency = safe(psutil.cpu_freq)

    return {
        "cpu": {
            "name": get_cpu_name(),
            "usage_percent": safe(lambda: psutil.cpu_percent(interval=0.5)),
            "physical_cores": safe(lambda: psutil.cpu_count(logical=False)),
            "logical_cores": safe(lambda: psutil.cpu_count(logical=True)),
            "frequency_mhz": frequency.current if frequency else None
        },
        "memory": safe(get_memory_info, {"error": "Memory information unavailable."}),
        "disk": safe(get_disk_info, {"error": "Disk information unavailable."})
    }
