try:
    from .wmi_worker import run_wmi  # imported as monitoring.*
except ImportError:
    from wmi_worker import run_wmi  # file run directly


def kelvin_tenths_to_celsius(value):
    return round((value / 10) - 273.15, 1)


def read_acpi_sensors(wmi):
    """Your original method. Usually needs admin rights."""

    computer = wmi.WMI(namespace="root\\wmi")

    return [
        kelvin_tenths_to_celsius(sensor.CurrentTemperature)
        for sensor in computer.MSAcpi_ThermalZoneTemperature()
    ]


def read_thermal_counters(wmi):
    """Windows performance counters; no admin needed where available."""

    computer = wmi.WMI(namespace="root\\cimv2")
    zones = computer.Win32_PerfFormattedData_Counters_ThermalZoneInformation()

    return [
        kelvin_tenths_to_celsius(int(zone.HighPrecisionTemperature))
        for zone in zones
    ]


def read_temperatures(wmi):
    """Runs on the WMI thread and returns plain Python data."""
    errors = []

    for source, reader in (
        ("thermal_counters", read_thermal_counters),
        ("acpi", read_acpi_sensors)
    ):
        try:
            # Drop impossible placeholder readings.
            temperatures = [t for t in reader(wmi) if 0 < t < 125]

            if temperatures:
                return {
                    "temperatures": temperatures,
                    "available": True,
                    "source": source
                }

            errors.append(f"{source}: no usable sensor")

        except Exception as error:
            errors.append(f"{source}: {error}")

    return {
        "temperatures": [],
        "available": False,
        "error": "; ".join(errors)
    }


def read_psutil_sensors():
    """Linux and some other systems expose CPU sensors through psutil."""

    import psutil

    if not hasattr(psutil, "sensors_temperatures"):
        return []

    sensors = psutil.sensors_temperatures()
    temperatures = []

    for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        for entry in sensors.get(name, []):
            if entry.current and 0 < entry.current < 125:
                temperatures.append(round(entry.current, 1))

        if temperatures:
            break

    return temperatures


def get_cpu_temperature():
    """
    Return thermal zone temperatures. These come from the motherboard
    firmware and are not guaranteed to be the CPU core temperature.
    """

    try:
        temperatures = read_psutil_sensors()

        if temperatures:
            return {
                "temperatures": temperatures,
                "available": True,
                "source": "psutil"
            }
    except Exception:
        pass

    try:
        result = run_wmi(read_temperatures)

    except Exception as error:
        result = {
            "temperatures": [],
            "available": False,
            "error": str(error) or type(error).__name__
        }

    if not result["available"]:
        # Many PCs do not publish a temperature sensor to normal users.
        # Reading CPU cores directly needs a kernel driver and admin rights.
        result["note"] = (
            "This device does not share a CPU temperature without "
            "admin rights."
        )

    return result
