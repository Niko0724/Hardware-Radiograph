import json
import os
import threading
import time

try:
    from .wmi_worker import run_wmi  # imported as monitoring.*
except ImportError:
    from wmi_worker import run_wmi  # file run directly

try:
    from .windows_smart import read_smart
except ImportError:
    from windows_smart import read_smart


CACHE_SECONDS = 10

# Common ATA SMART attribute IDs
SECTOR_ATTRIBUTES = {
    5: "Reallocated Sectors",
    187: "Reported Uncorrectable Errors",
    197: "Current Pending Sectors",
    198: "Offline Uncorrectable Sectors",
    199: "UDMA CRC Errors"
}

# Common SSD wear attribute names.
SSD_WEAR_NAMES = {
    "percent_lifetime_remain",
    "media_wearout_indicator",
    "wear_leveling_count",
    "percentage_used",
    "remaining_lifetime"
}

_cache = {"time": 0.0, "drives": []}
_cache_lock = threading.Lock()


class DriveMonitorError(Exception):
    """Base error for drive monitoring."""


def read_windows_drives(wmi):
    """Runs on the WMI thread and returns plain Python data."""

    health = {}
    media = {}

    # Optional: Windows may deny this namespace to standard users.
    try:
        storage = wmi.WMI(namespace=r"root\Microsoft\Windows\Storage")

        for disk in storage.MSFT_PhysicalDisk():
            number = int(disk.DeviceId)
            health[number] = {0: "Healthy", 1: "Warning", 2: "Unhealthy"}.get(
                disk.HealthStatus
            )
            media[number] = {3: "HDD", 4: "SSD"}.get(disk.MediaType)
    except Exception:
        pass

    drives = []

    for disk in wmi.WMI().Win32_DiskDrive():
        number = int(disk.Index)
        drives.append({
            "number": number,
            "interface": disk.InterfaceType,
            "description": disk.Model or "Unknown device",
            "serial": (disk.SerialNumber or "").strip() or "Unavailable",
            "firmware": (disk.FirmwareRevision or "").strip() or "Unknown",
            "capacity": int(disk.Size) if disk.Size else None,
            "media_type": media.get(number),
            "windows_status": disk.Status,
            "windows_health": health.get(number)
        })

    return drives

def windows_drives():
    """Full drive list, cached briefly so polling does not hammer WMI."""

    if os.name != "nt":
        raise DriveMonitorError("Drive monitoring is supported on Windows only.")

    with _cache_lock:
        if _cache["drives"] and time.monotonic() - _cache["time"] < CACHE_SECONDS:
            return _cache["drives"]

        try:
            drives = run_wmi(read_windows_drives)
        except Exception as error:
            raise DriveMonitorError(
                f"Windows drive detection failed: {error or type(error).__name__}"
            )

        drives.sort(key=lambda item: item["number"])
        _cache.update(time=time.monotonic(), drives=drives)

        return drives


def detect_drives():
    """
    Discover available drives. Device discovery only; no health data,
    and nothing sensitive such as serial numbers.
    """

    return [
        {
            "name": f"PhysicalDrive{drive['number']}",
            "number": drive["number"],
            "type": drive["media_type"] or drive["interface"] or "Unknown",
            "description": drive["description"],
            "capacity": drive["capacity"]
        }
        for drive in windows_drives()
    ]


def smart_report(name, drive, data):
    """Build the usual report from a direct (no admin) SMART reading."""

    temperature = get_temperature(data)
    sectors = get_smart_attributes(data)
    wear = get_ssd_wear(data)

    # Samsung SATA SSDs report remaining wear life in attribute 177.
    if not wear and "samsung ssd" in drive["description"].lower():
        for item in data.get("ata_smart_attributes", {}).get("table", []):
            if item["id"] == 177 and 0 < item["value"] <= 100:
                wear = {
                    "wear_used_percent": 100 - item["value"],
                    "remaining_estimate_percent": item["value"],
                    "source": "Samsung Wear Leveling Count"
                }

    assessment = assess_health(data, temperature, sectors, wear)

    # Windows' own warnings still count.
    if drive["windows_health"] == "Unhealthy" or drive["windows_status"] == "Pred Fail":
        assessment["status"] = "CRITICAL"
        assessment["critical"].append("Windows reports that this drive may fail.")
        assessment["recommendations"] = ["Back up important files immediately."]

    return {
        "device": name,
        "model": drive["description"],
        "serial": drive["serial"],
        "firmware": drive["firmware"],
        "capacity": drive["capacity"],
        "media_type": drive["media_type"],
        "temperature_celsius": temperature,
        "power_on_hours": data.get("power_on_time", {}).get("hours"),
        "power_on_days": None,
        "smart_supported": True,
        "smart_enabled": True,
        "smart_passed": data["smart_status"]["passed"],
        "sector_information": sectors,
        "ssd_wear": wear,
        "health_assessment": assessment,
        "limitations": [
            "SMART information is not a guarantee of drive health.",
            "Read without admin rights, so some details may be missing."
        ]
    }


def get_temperature(data):
    """Retrieve temperature when reported by the drive."""

    current = data.get("temperature", {}).get("current")

    if current is not None:
        return current

    nvme = data.get("nvme_smart_health_information_log", {})

    if nvme.get("temperature") is not None:
        return nvme["temperature"]

    ata = data.get("ata_smart_attributes", {})

    for attribute in ata.get("table", []):
        if attribute.get("id") in (190, 194):
            raw = attribute.get("raw", {}).get("value")

            if raw is not None:
                return raw & 0xFF

    return None


def get_smart_attributes(data):
    """Retrieve common ATA SMART attributes."""

    attributes = {}

    ata = data.get("ata_smart_attributes", {})

    for attribute in ata.get("table", []):
        attribute_id = attribute.get("id")

        if attribute_id in SECTOR_ATTRIBUTES:
            raw = attribute.get("raw", {}).get("value")

            if raw is not None:
                attributes[SECTOR_ATTRIBUTES[attribute_id]] = raw

    return attributes


def get_ssd_wear(data):
    """
    Retrieve SSD wear information when available.

    Percentage Used is not necessarily the same as
    percentage of remaining lifespan.
    """

    nvme = data.get("nvme_smart_health_information_log", {})

    if nvme.get("percentage_used") is not None:
        used = nvme["percentage_used"]

        return {
            "wear_used_percent": used,
            "remaining_estimate_percent": max(0, 100 - used),
            "source": "NVMe Percentage Used"
        }

    ata = data.get("ata_smart_attributes", {})

    for attribute in ata.get("table", []):
        name = attribute.get("name", "").lower()

        if name in SSD_WEAR_NAMES:
            raw = attribute.get("raw", {}).get("value")

            if raw is not None:
                # Only treat explicitly remaining-life attributes
                # as remaining-life percentages.
                if name in {
                    "percent_lifetime_remain",
                    "remaining_lifetime"
                }:
                    # The normalized value is the remaining life. On some
                    # drives (e.g. Crucial) the raw value is life USED.
                    normalized = attribute.get("value")

                    if normalized is None:
                        return None

                    remaining = max(0, min(100, normalized))

                    return {
                        "wear_used_percent": 100 - remaining,
                        "remaining_estimate_percent": remaining,
                        "source": name
                    }

                if name == "percentage_used":
                    used = max(0, raw)

                    return {
                        "wear_used_percent": used,
                        "remaining_estimate_percent": max(0, 100 - used),
                        "source": name
                    }

                # Vendor-specific attributes are not necessarily
                # standardized percentages.
                return {
                    "wear_used_percent": None,
                    "remaining_estimate_percent": None,
                    "source": name,
                    "raw_value": raw,
                    "note": "Vendor-specific value; not interpreted."
                }

    return None



def assess_health(data, temperature, sectors, wear):
    warnings = []
    critical = []
    recommendations = []

    smart_status = data.get("smart_status", {})

    # Check overall SMART health
    if smart_status.get("passed") is False:
        critical.append("SMART overall health check failed.")
        recommendations.append(
            "Back up important files immediately and consider replacing the drive."
        )

    # Check bad-sector indicators
    pending = sectors.get("Current Pending Sectors", 0)
    uncorrectable = sectors.get("Offline Uncorrectable Sectors", 0)
    reallocated = sectors.get("Reallocated Sectors", 0)
    crc_errors = sectors.get("UDMA CRC Errors", 0)

    if pending > 0:
        critical.append("Drive reports pending sectors.")
        recommendations.append(
            "Back up important files and monitor the drive for further degradation."
        )

    if uncorrectable > 0:
        critical.append("Drive reports uncorrectable sectors.")
        recommendations.append(
            "Back up important files immediately and consider replacing the drive."
        )

    if reallocated > 0:
        warnings.append("Drive reports reallocated sectors.")
        recommendations.append(
            "Monitor reallocated sector counts. Increasing values may indicate drive deterioration."
        )
    if crc_errors > 0:
        recommendations.append(
            "UDMA CRC errors have been recorded. Monitor this value for increases and check the drive connection if errors continue."
        )

    # Check drive temperature
    if temperature is not None:
        if temperature >= 70:
            critical.append("Drive temperature is very high.")
            recommendations.append(
                "Reduce drive workload and improve cooling. Check the manufacturer's temperature limits."
            )
        elif temperature >= 60:
            warnings.append("Drive temperature is elevated.")
            recommendations.append(
                "Check airflow and cooling around the drive."
            )

    # Check SSD wear
    if wear:
        used = wear.get("wear_used_percent")

        if used is not None:
            if used >= 100:
                critical.append(
                    "SSD has reached or exceeded its rated wear indicator."
                )
                recommendations.append(
                    "Back up important files and plan to replace the SSD."
                )
            elif used >= 80:
                warnings.append(
                    "SSD wear indicator is approaching its rated limit."
                )
                recommendations.append(
                    "Monitor SSD wear and consider planning for a replacement."
                )

    # Determine overall health status
    if critical:
        status = "CRITICAL"
    elif warnings:
        status = "WARNING"
    elif smart_status.get("passed") is True:
        status = "GOOD"
    else:
        status = "UNKNOWN"

    # Avoid duplicate recommendations
    recommendations = list(dict.fromkeys(recommendations))

    # Provide a default recommendation when no problems are detected
    if not recommendations:
        if status == "GOOD":
            recommendations.append(
                "No issues detected by the current checks. Continue monitoring your drive."
            )
        else:
            recommendations.append(
                "Drive health could not be fully determined. Check SMART support and availability."
            )

    return {
        "status": status,
        "warnings": warnings,
        "critical": critical,
        "recommendations": recommendations
    }



def basic_report(name, drive, reason):
    """Windows' own health flag, used when SMART data cannot be read."""

    warnings = []
    critical = []

    if drive["windows_health"] == "Unhealthy" or drive["windows_status"] == "Pred Fail":
        status = "CRITICAL"
        critical.append("Windows reports that this drive is unhealthy or may fail.")
        advice = "Back up important files immediately and consider replacing the drive."
    elif drive["windows_health"] == "Warning":
        status = "WARNING"
        warnings.append("Windows reports a warning for this drive.")
        advice = "Back up important files and check the drive with the manufacturer's tool."
    elif drive["windows_health"] == "Healthy":
        status = "GOOD"
        advice = "Windows reports no problem. This is a basic check, not a SMART test."
    else:
        status = "UNKNOWN"
        advice = "Detailed health could not be read for this drive."

    return {
        "device": name,
        "model": drive["description"],
        "serial": drive["serial"],
        "firmware": drive["firmware"],
        "capacity": drive["capacity"],
        "media_type": drive["media_type"],
        "temperature_celsius": None,
        "power_on_hours": None,
        "power_on_days": None,
        "smart_supported": None,
        "smart_enabled": None,
        "smart_passed": None,
        "sector_information": {},
        "ssd_wear": None,
        "health_assessment": {
            "status": status,
            "warnings": warnings,
            "critical": critical,
            "recommendations": [advice]
        },
        "smart_error": reason,
        "limitations": [
            "SMART data was unavailable; only basic Windows information is shown.",
            "Temperature, power-on time, wear and sector counts are unknown."
        ]
    }


def inspect_drive(device):
    """
    Retrieve read-only health information for one drive from detect_drives().
    """

    if not isinstance(device, dict) or not isinstance(device.get("number"), int):
        raise DriveMonitorError("Invalid device selection.")

    drive = next(
        (item for item in windows_drives() if item["number"] == device["number"]),
        None
    )

    if not drive:
        raise DriveMonitorError("Drive not found.")

    name = f"PhysicalDrive{drive['number']}"

    try:
        data = read_smart(drive["number"])
    except Exception as error:
        return basic_report(name, drive, str(error) or type(error).__name__)

    report = smart_report(name, drive, data)

    hours = report["power_on_hours"]
    report["power_on_days"] = None if hours is None else round(hours / 24, 1)

    return report


if __name__ == "__main__":
    # Quick test: python drive_monitor.py
    try:
        for drive in detect_drives():
            print(f"[{drive['number']}] {drive['description']} ({drive['type']})")
            print(json.dumps(inspect_drive(drive), indent=2))
    except DriveMonitorError as error:
        print(f"[MONITORING ERROR] {error}")
