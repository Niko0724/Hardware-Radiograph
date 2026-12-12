"""
GPU information for NVIDIA, AMD and other (Intel etc.) graphics cards.

No admin rights or kernel drivers are used. Each source is optional; the
first one that works wins:

1. NVIDIA: NVML (nvidia-ml-py), then nvidia-smi
2. AMD:    ADLX (amd-adlx), installed with the AMD driver
3. Other:  Windows GPU performance counters (usage and memory only;
           Windows offers no admin-free GPU temperature for these cards)
"""

import csv
import io
import os
import re
import shutil
import subprocess
import threading

try:
    from .wmi_worker import run_wmi
except ImportError:
    from wmi_worker import run_wmi

_adlx_lock = threading.Lock()


def safe(function, default=None):
    try:
        return function()
    except Exception:
        return default


def to_int(value):
    """nvidia-smi prints [N/A] or [Not Supported] for missing readings."""

    try:
        return int(float(str(value).strip().split()[0]))
    except (ValueError, IndexError):
        return None


def text(value):
    return value.decode() if isinstance(value, bytes) else str(value)


# ---------------------------------------------------------------- NVIDIA

def read_nvml():
    import pynvml  # provided by the nvidia-ml-py package

    pynvml.nvmlInit()

    try:
        gpus = []

        for index in range(pynvml.nvmlDeviceGetCount()):
            handle = pynvml.nvmlDeviceGetHandleByIndex(index)
            memory = safe(lambda: pynvml.nvmlDeviceGetMemoryInfo(handle))
            usage = safe(lambda: pynvml.nvmlDeviceGetUtilizationRates(handle))

            gpus.append({
                "vendor": "NVIDIA",
                "source": "nvml",
                "name": text(pynvml.nvmlDeviceGetName(handle)),
                "temperature_celsius": safe(
                    lambda: int(pynvml.nvmlDeviceGetTemperature(
                        handle, pynvml.NVML_TEMPERATURE_GPU
                    ))
                ),
                "memory_used_mb": memory.used // (1024 ** 2) if memory else None,
                "memory_total_mb": memory.total // (1024 ** 2) if memory else None,
                "utilization_percent": int(usage.gpu) if usage else None
            })

        return gpus

    finally:
        safe(pynvml.nvmlShutdown)


def find_nvidia_smi():
    candidates = [
        shutil.which("nvidia-smi"),
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                     "System32", "nvidia-smi.exe"),
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"
    ]

    return next((p for p in candidates if p and os.path.isfile(p)), None)


def read_nvidia_smi():
    nvidia_smi = find_nvidia_smi()

    if not nvidia_smi:
        raise RuntimeError("nvidia-smi was not found.")

    result = subprocess.run(
        [
            nvidia_smi,
            "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu",
            "--format=csv,noheader,nounits"
        ],
        capture_output=True,
        text=True,
        timeout=5
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip() or result.stdout.strip() or "nvidia-smi failed."
        )

    gpus = []

    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) < 5:
            continue

        gpus.append({
            "vendor": "NVIDIA",
            "source": "nvidia-smi",
            "name": row[0].strip(),
            "temperature_celsius": to_int(row[1]),
            "memory_used_mb": to_int(row[2]),
            "memory_total_mb": to_int(row[3]),
            "utilization_percent": to_int(row[4])
        })

    return gpus


# ------------------------------------------------------------------- AMD

def collect_adlx(helper):
    """Runs in its own scope so ADLX objects are released before Terminate."""

    system = helper.GetSystemServices()
    monitoring = system.GetPerformanceMonitoringServices()
    gpus = []

    for gpu in system.GetGPUs():
        metrics = monitoring.GetCurrentGPUMetrics(gpu)

        gpus.append({
            "vendor": "AMD",
            "source": "adlx",
            "name": text(gpu.Name()),
            "temperature_celsius": safe(lambda: metrics.GPUTemperature()),
            "memory_used_mb": safe(lambda: metrics.GPUVRAM()),
            "memory_total_mb": safe(lambda: gpu.TotalVRAM()),
            "utilization_percent": safe(lambda: metrics.GPUUsage())
        })

    return gpus


def read_adlx():
    from adlx import ADLX  # provided by the amd-adlx package

    with _adlx_lock:
        helper = ADLX.ADLXHelper()
        result = helper.Initialize()

        if result != ADLX.ADLX_RESULT.ADLX_OK:
            raise RuntimeError(f"ADLX initialization failed: {result}")

        try:
            gpus = collect_adlx(helper)
        finally:
            helper.Terminate()

    # Metrics can come back as floats or None.
    for gpu in gpus:
        for key in ("temperature_celsius", "memory_used_mb",
                    "memory_total_mb", "utilization_percent"):
            value = gpu[key]
            gpu[key] = None if value is None else round(value)

    return gpus


# ---------------------------------------------- Intel and everything else

def read_counters(wmi):
    """Windows GPU performance counters. Plain data only."""

    connection = wmi.WMI()

    names = [
        controller.Name
        for controller in connection.Win32_VideoController()
        if controller.Name and "basic" not in controller.Name.lower()
    ]

    busy = {}

    for engine in connection.Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine():
        match = re.search(r"luid_(\w+_\w+).*engtype_(\w+)", engine.Name or "")

        if match:
            per_type = busy.setdefault(match.group(1), {})
            per_type[match.group(2)] = (
                per_type.get(match.group(2), 0) + int(engine.UtilizationPercentage)
            )

    memory = {}

    for adapter in connection.Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory():
        match = re.search(r"luid_(\w+_\w+)", adapter.Name or "")

        if match:
            memory[match.group(1)] = int(adapter.DedicatedUsage)

    if not names:
        return []

    # Use the busiest adapter, as Task Manager does.
    usage = max(
        (min(100, max(types.values())) for types in busy.values()),
        default=None
    )

    used = max(memory.values(), default=None)

    return [{
        "vendor": "Other",
        "source": "windows_counters",
        "name": " + ".join(names),
        "temperature_celsius": None,
        "memory_used_mb": None if used is None else used // (1024 ** 2),
        "memory_total_mb": None,
        "utilization_percent": usage
    }]


# --------------------------------------------------------------- combine

def get_gpu_info():
    gpus = []
    errors = []

    providers = [
        ("NVIDIA NVML", read_nvml),
        ("nvidia-smi", read_nvidia_smi),
        ("AMD ADLX", read_adlx),
        ("Windows counters", lambda: run_wmi(read_counters))
    ]

    for label, provider in providers:
        # Stop at the first working source; the next ones are fallbacks.
        # nvidia-smi is only a fallback for NVML, not a second NVIDIA source.
        if gpus and label in ("nvidia-smi", "Windows counters"):
            continue

        try:
            gpus.extend(provider())
        except subprocess.TimeoutExpired:
            errors.append(f"{label}: timed out")
        except Exception as error:
            errors.append(f"{label}: {error or type(error).__name__}")

    # When NVML worked, a failed nvidia-smi attempt is not an error.
    if not gpus:
        return {
            "available": False,
            "error": "No supported GPU information found. " + "; ".join(errors)
        }

    # Prefer the card with the most video memory (the discrete GPU).
    primary = max(gpus, key=lambda gpu: gpu["memory_total_mb"] or 0)

    return {"available": True, **primary, "gpus": gpus}
