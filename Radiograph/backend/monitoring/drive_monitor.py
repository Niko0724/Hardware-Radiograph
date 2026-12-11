import json
import os
import re
import shutil
import subprocess
from typing import Any

try:
    from .wmi_worker import run_wmi  # imported as monitoring.*
except ImportError:
    from wmi_worker import run_wmi  # file run directly

try:
    from .windows_smart import read_smart
except ImportError:
    from windows_smart import read_smart


def find_smartctl():
    """Look on PATH first, then in the default Windows install folder."""

    found = shutil.which("smartctl")

    if found:
        return found

    default = os.path.join(
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        "smartmontools", "bin", "smartctl.exe"
    )

    return default if os.path.isfile(default) else None


SMARTCTL = find_smartctl()
TIMEOUT = 15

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


class DriveMonitorError(Exception):
    """Base error for drive monitoring."""


def run_smartctl(arguments):
    """
    Execute smartctl without using a shell.

    Only read-only commands are used by this application.
    No administrator elevation is attempted.
    """

    if not SMARTCTL:
        raise DriveMonitorError(
            "smartctl.exe was not found. Install smartmontools "
            "and add it to your PATH."
        )

    try:
        result = subprocess.run(
            [SMARTCTL] + arguments,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            shell=False
        )

        # smartctl uses a bitmask exit status.
        # Nonzero does not always mean the command failed.
        output = result.stdout.strip()

        if not output:
            error = result.stderr.strip()

            if "permission" in error.lower() or "access denied" in error.lower():
                raise DriveMonitorError(
                    "Access denied. SMART information may require "
                    "additional OS permissions."
                )

            raise DriveMonitorError(
                error or "No information returned by smartctl."
            )

        try:
            data = json.loads(output)
        except json.JSONDecodeError:
            raise DriveMonitorError(
                "Could not interpret smartctl JSON output."
            )

        # Check whether smartctl returned an actual execution error.
        if data.get("smartctl", {}).get("exit_status", 0) & 3:
            messages = data.get("smartctl", {}).get("messages", [])
            details = "; ".join(
                msg.get("string", "") for msg in messages
            )
            raise DriveMonitorError(
                details or "Unable to access the selected drive."
            )

        return data

    except subprocess.TimeoutExpired:
        raise DriveMonitorError(
            "Drive monitoring timed out. The device may be "
            "unresponsive or inaccessible."
        )

    except PermissionError:
        raise DriveMonitorError(
            "Operating system denied access to smartctl."
        )

    except OSError as error:
        raise DriveMonitorError(str(error))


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
            "name": f"/dev/pd{number}",
            "type": None,
            "description": disk.Model or "Unknown device",
            "serial": (disk.SerialNumber or "").strip() or "Unavailable",
            "firmware": (disk.FirmwareRevision or "").strip() or "Unknown",
            "capacity": int(disk.Size) if disk.Size else None,
            "media_type": media.get(number),
            "windows_status": disk.Status,
            "windows_health": health.get(number)
        })

    return sorted(drives, key=lambda item: item["name"])


def list_windows_drives():
    """
    List physical drives through WMI. This normally works
    without admin rights, but gives only basic information.
    """

    try:
        return run_wmi(read_windows_drives)
    except Exception as error:
        raise DriveMonitorError(
            f"Windows drive detection failed: {error or type(error).__name__}"
        )


def windows_drive_number(name):
    """smartctl's /dev/sda is PhysicalDrive0, /dev/sdb is 1, and so on."""

    match = re.fullmatch(r"/dev/(?:pd(\d+)|sd([a-z]))", name or "")

    if not match:
        return None

    if match.group(1) is not None:
        return int(match.group(1))

    return ord(match.group(2)) - ord("a")


def detect_drives():
    """
    Discover available devices.

    This performs device discovery only.
    It does not retrieve SMART attributes.
    """

    detected = []
    smartctl_error = None

    try:
        data = run_smartctl(["--scan", "-j"])

        for device in data.get("devices", []):
            detected.append({
                "name": device.get("name"),
                "type": device.get("type"),
                "description": device.get("info_name", "Unknown device")
            })

    except DriveMonitorError as error:
        smartctl_error = error

    if os.name != "nt":
        if smartctl_error:
            raise smartctl_error

        return detected

    # smartctl can miss drives without admin, so also ask Windows.
    try:
        windows_drives = list_windows_drives()
    except DriveMonitorError:
        if detected:
            return detected

        raise

    found = {windows_drive_number(item["name"]): item for item in detected}
    merged = []

    for drive in windows_drives:
        number = windows_drive_number(drive["name"])
        merged.append(found.pop(number, drive))

    # Keep anything only smartctl knows about (such as RAID members).
    return merged + list(found.values())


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


def windows_drive_report(name, reason):
    """Basic, honest report for when SMART data cannot be read."""

    number = windows_drive_number(name)

    if number is None:
        raise DriveMonitorError(reason)

    drive = next(
        (item for item in list_windows_drives()
         if item["name"] == f"/dev/pd{number}"),
        None
    )

    if not drive:
        raise DriveMonitorError(reason)

    # Try to read SMART directly; this does not need admin rights.
    try:
        data = read_smart(number)
    except Exception as error:
        reason = f"{reason} | Direct reading also failed: {error}"
    else:
        return smart_report(name, drive, data)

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
        advice = "Detailed health could not be read with the current permissions."

    return {
        "device": name,
        "model": drive["description"],
        "serial": drive["serial"],
        "firmware": drive["firmware"],
        "capacity": drive["capacity"],
        "media_type": drive["media_type"],
        "temperature_celsius": None,
        "power_on_hours": None,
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



# Drive inspect
def inspect_drive(device):
    """
    Retrieve read-only SMART information from
    one explicitly selected device.
    """

    if not isinstance(device, dict):
        raise DriveMonitorError("Invalid device selection.")

    name = device.get("name")
    device_type = device.get("type")

    # These values may come from the web page, so never let them
    # be read by smartctl as extra command options.
    if not isinstance(name, str) or not re.fullmatch(r"/dev/[A-Za-z0-9,/]+", name):
        raise DriveMonitorError("Invalid device selection.")

    if device_type and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9,+/]*", str(device_type)):
        raise DriveMonitorError("Invalid device type.")

    # Explicitly selected device only.
    arguments = ["-a", "-j"]

    if device_type:
        arguments.extend(["-d", device_type])

    arguments.append(name)

    try:
        data = run_smartctl(arguments)
    except DriveMonitorError as error:
        if os.name == "nt":
            return windows_drive_report(name, str(error))
        raise

    temperature = get_temperature(data)
    sectors = get_smart_attributes(data)
    wear = get_ssd_wear(data)

    assessment = assess_health(
        data,
        temperature,
        sectors,
        wear
    )

    return {
        "device": name,
        "model": data.get("model_name", "Unknown"),
        "serial": data.get("serial_number", "Unavailable"),
        "firmware": data.get("firmware_version", "Unknown"),
        "capacity": data.get("user_capacity", {}).get("bytes"),
        "temperature_celsius": temperature,
        "power_on_hours": data.get("power_on_time", {}).get("hours"),
        "smart_supported": data.get("smart_support", {}).get("available"),
        "smart_enabled": data.get("smart_support", {}).get("enabled"),
        "smart_passed": data.get("smart_status", {}).get("passed"),
        "sector_information": sectors,
        "ssd_wear": wear,
        "health_assessment": assessment,
        "limitations": [
            "SMART information is not a guarantee of drive health.",
            "Life expectancy cannot be accurately predicted from one reading.",
            "Some manufacturers use proprietary SMART attributes.",
            "Unsupported or hidden attributes may not be available."
        ]
    }


# Error handling
if __name__ == "__main__":

    try:
        print("\n=== OpenDisk Drive Detection ===\n")

        drives = detect_drives()

        if not drives:
            print("No supported drives detected.")
            raise SystemExit(0)

        for index, drive in enumerate(drives):
            print(
                f"[{index}] {drive['name']} | "
                f"{drive['description']} | "
                f"Type: {drive['type']}"
            )

        selection = input(
            "\nEnter the number of the drive to inspect: "
        )

        if not selection.isdigit():
            raise DriveMonitorError("Invalid selection.")

        index = int(selection)

        if index < 0 or index >= len(drives):
            raise DriveMonitorError("Drive selection out of range.")

        selected = drives[index]

        print(f"\nSelected device: {selected['name']}")
        confirmation = input(
            "Retrieve read-only SMART information? (yes/no): "
        )

        if confirmation.lower() != "yes":
            print("Monitoring cancelled.")
            raise SystemExit(0)

        result = inspect_drive(selected)

        print("\n=== Drive Information ===")
        print(json.dumps(result, indent=4))

    except DriveMonitorError as error:
        print(f"\n[MONITORING ERROR] {error}")

    except KeyboardInterrupt:
        print("\nMonitoring cancelled by user.")

    except Exception as error:
        print(f"\n[UNEXPECTED ERROR] {error}")