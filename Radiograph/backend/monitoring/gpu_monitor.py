
import subprocess
import csv
import io
import os
import shutil


def find_nvidia_smi():
    """Newer drivers use System32; older ones use the NVSMI folder."""

    candidates = [
        shutil.which("nvidia-smi"),
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                     "System32", "nvidia-smi.exe"),
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"
    ]

    return next((path for path in candidates if path and os.path.isfile(path)), None)


def to_int(value):
    """nvidia-smi prints [N/A] or [Not Supported] for missing readings."""

    try:
        return int(float(value.strip().split()[0]))
    except (ValueError, IndexError):
        return None


def get_gpu_info():
    try:
        nvidia_smi = find_nvidia_smi()

        if not nvidia_smi:
            raise RuntimeError(
                "nvidia-smi was not found. Only NVIDIA GPUs with "
                "installed drivers are supported."
            )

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
            # nvidia-smi often prints its errors to stdout.
            raise RuntimeError(
                result.stderr.strip() or result.stdout.strip()
                or "nvidia-smi failed."
            )

        reader = csv.reader(io.StringIO(result.stdout))
        row = next(reader, None)

        if not row or len(row) < 5:
            raise RuntimeError("Unexpected output from nvidia-smi.")

        return {
            "available": True,
            "name": row[0].strip(),
            "temperature_celsius": to_int(row[1]),
            "memory_used_mb": to_int(row[2]),
            "memory_total_mb": to_int(row[3]),
            "utilization_percent": to_int(row[4])
        }

    except subprocess.TimeoutExpired:
        return {
            "available": False,
            "error": "nvidia-smi timed out."
        }

    except Exception as error:
        return {
            "available": False,
            "error": str(error)
        }
