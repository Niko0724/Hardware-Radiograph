

def assess_cpu_health(cpu, temperature):
    warnings = []
    critical = []
    recommendations = []

    usage = cpu.get("usage_percent") or 0

    # High CPU usage indicates workload pressure,
    # not necessarily a hardware health problem.
    if usage >= 95:
        recommendations.append(
            "CPU workload is very high. Consider closing unnecessary applications."
        )
    elif usage >= 85:
        recommendations.append(
            "CPU workload is elevated. Continue monitoring resource usage."
        )

    # Temperature is assessed separately as a health indicator.
    if temperature is not None:
        if temperature >= 90:
            critical.append("CPU temperature is very high.")
            recommendations.append(
                "Reduce CPU workload and check the cooling system."
            )
        elif temperature >= 80:
            warnings.append("CPU temperature is elevated.")
            recommendations.append(
                "Check ventilation and CPU cooling."
            )

    status = (
        "CRITICAL" if critical
        else "WARNING" if warnings
        else "GOOD"
    )

    if not recommendations:
        recommendations.append(
            "No issues detected by the current checks. Continue monitoring."
        )

    return {
        "status": status,
        "warnings": warnings,
        "critical": critical,
        "recommendations": recommendations
    }


def assess_memory_health(memory):
    warnings = []
    critical = []
    recommendations = []

    if memory.get("usage_percent") is None:
        return {
            "status": "UNKNOWN",
            "warnings": [],
            "critical": [],
            "recommendations": [
                "Memory information is unavailable. Check system monitoring."
            ]
        }

    usage = memory.get("usage_percent") or 0
    available = memory.get("available_gb") or 0

    # Low available memory indicates resource pressure,
    # not necessarily defective RAM hardware.
    if usage >= 95 or available < 0.5:
        critical.append("Available memory is critically low.")
        recommendations.append(
            "Available system memory is very low. Close memory-intensive applications if possible."
        )
    elif usage >= 85 or available < 1.0:
        warnings.append("Memory usage is elevated.")
        recommendations.append(
            "System memory usage is elevated. Monitor available RAM."
        )

    # Windows cannot test RAM for physical faults while running, and the
    # Windows Memory Diagnostic needs a restart and admin approval. This
    # status therefore reflects memory pressure only.
    swap = memory.get("swap") or {}

    if (swap.get("usage_percent") or 0) >= 90:
        warnings.append("Page file usage is very high.")
        recommendations.append(
            "The page file is almost full. Close applications or add RAM."
        )

    if not recommendations:
        recommendations.append(
            "No memory pressure detected by the current checks. Continue monitoring."
        )

    return {
        "status": (
            "CRITICAL" if critical
            else "WARNING" if warnings
            else "GOOD"
        ),
        "warnings": warnings,
        "critical": critical,
        "recommendations": recommendations
    }


def assess_gpu_health(gpu):
    warnings = []
    critical = []
    recommendations = []

    if not gpu.get("available", False):
        return {
            "status": "UNKNOWN",
            "warnings": [],
            "critical": [],
            "recommendations": [
                "GPU information is unavailable. Check GPU monitoring support."
            ]
        }

    temperature = gpu.get("temperature_celsius")

    # Assess GPU temperature.
    if temperature is not None:
        if temperature >= 90:
            critical.append("GPU temperature is very high.")
            recommendations.append(
                "Reduce GPU workload and check graphics card cooling."
            )
        elif temperature >= 80:
            warnings.append("GPU temperature is elevated.")
            recommendations.append(
                "Check GPU airflow and cooling."
            )

    # High VRAM usage indicates resource pressure,
    # not necessarily defective graphics memory.
    used = gpu.get("memory_used_mb") or 0
    total = gpu.get("memory_total_mb") or 0

    if total > 0:
        memory_usage = (used / total) * 100

        if memory_usage >= 95:
            recommendations.append(
                "GPU memory usage is very high. Close applications using excessive graphics memory."
            )
        elif memory_usage >= 85:
            recommendations.append(
                "GPU memory usage is elevated. Continue monitoring VRAM usage."
            )

    status = (
        "CRITICAL" if critical
        else "WARNING" if warnings
        else "GOOD" if temperature is not None
        else "UNKNOWN"
    )

    if not recommendations:
        recommendations.append(
            "No thermal issues detected by the current checks. Continue monitoring."
        )

    return {
        "status": status,
        "warnings": warnings,
        "critical": critical,
        "recommendations": recommendations
    }
