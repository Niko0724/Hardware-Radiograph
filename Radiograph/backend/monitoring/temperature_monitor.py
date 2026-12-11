
import wmi
import pythoncom

def get_cpu_temperature():
    pythoncom.CoInitialize()

    try:
        computer = wmi.WMI(namespace="root\\wmi")
        sensors = computer.MSAcpi_ThermalZoneTemperature()

        temperatures = []

        for sensor in sensors:
            temperature = (sensor.CurrentTemperature / 10) - 273.15
            temperatures.append(round(temperature, 1))

        return {
            "temperatures": temperatures,
            "available": len(temperatures) > 0
        }

    except Exception as error:
        return {
            "temperatures": [],
            "available": False,
            "error": str(error)
        }

    finally:
        pythoncom.CoUninitialize()