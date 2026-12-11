
import subprocess
import csv
import io

NVIDIA_SMI = r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"


def get_gpu_info():
    try:
        result = subprocess.run(
            [
                NVIDIA_SMI,
                "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu",
                "--format=csv,noheader,nounits"
            ],
            capture_output=True,
            text=True,
            timeout=5
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())

        reader = csv.reader(io.StringIO(result.stdout))
        row = next(reader)

        return {
            "available": True,
            "name": row[0].strip(),
            "temperature_celsius": int(row[1].strip()),
            "memory_used_mb": int(row[2].strip().split()[0]),
            "memory_total_mb": int(row[3].strip().split()[0]),
            "utilization_percent": None
            if "Not Supported" in row[4]
            else int(row[4].strip().split()[0])
        }

    except Exception as error:
        return {
            "available": False,
            "error": str(error)
        }
