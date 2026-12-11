import json
import shutil
import subprocess
from typing import Any


SMARTCTL = shutil.which("smartctl")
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


def detect_drives():
    """
    Discover available devices.

    This performs device discovery only.
    It does not retrieve SMART attributes.
    """

    data = run_smartctl(["--scan", "-j"])

    devices = data.get("devices", [])

    detected = []

    for device in devices:
        detected.append({
            "name": device.get("name"),
            "type": device.get("type"),
            "description": device.get("info_name", "Unknown device")
        })

    return detected


def get_temperature(data):
    """Retrieve temperature when reported by the drive."""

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
                    remaining = max(0, min(100, raw))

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

    name = device.get("name")
    device_type = device.get("type")

    if not name:
        raise DriveMonitorError("Invalid device selection.")

    # Explicitly selected device only.
    arguments = ["-a", "-j"]

    if device_type:
        arguments.extend(["-d", device_type])

    arguments.append(name)

    data = run_smartctl(arguments)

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
        