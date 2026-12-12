import ctypes
import json
import struct
import sys
from ctypes import wintypes

IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
IOCTL_STORAGE_PREDICT_FAILURE = 0x002D1100
ATA_BUSES = {3, 11}  # ATA, SATA
NVME_BUS = 17


def ioctl(number, code, request, size):
    """Send one query to PhysicalDriveN and return the reply bytes."""

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    ]
    kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    # Access 0 = no admin needed. 3 = share read/write. 3 = open existing.
    handle = kernel32.CreateFileW(
        rf"\\.\PhysicalDrive{int(number)}", 0, 3, None, 3, 0, None
    )

    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        source = ctypes.create_string_buffer(request, len(request)) if request else None
        output = ctypes.create_string_buffer(size)
        returned = wintypes.DWORD()

        if not kernel32.DeviceIoControl(
            handle, code, source, len(request), output, size,
            ctypes.byref(returned), None
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        return output.raw[:returned.value]

    finally:
        kernel32.CloseHandle(handle)


def read_sata(number):
    reply = ioctl(number, IOCTL_STORAGE_PREDICT_FAILURE, b"", 516)

    if len(reply) < 516:
        raise OSError("The drive returned an incomplete reply.")

    predicted_failure = struct.unpack_from("<I", reply)[0]
    table = []

    # SMART data: 2-byte revision, then 30 entries of 12 bytes each.
    for index in range(30):
        entry = reply[4 + 2 + index * 12: 4 + 2 + (index + 1) * 12]

        if entry[0]:
            table.append({
                "id": entry[0],
                "value": entry[3],
                "raw": {"value": int.from_bytes(entry[5:11], "little")}
            })

    raw = {item["id"]: item["raw"]["value"] for item in table}
    temperature = raw.get(194, raw.get(190))

    return {
        "smart_status": {"passed": predicted_failure == 0},
        "ata_smart_attributes": {"table": table},
        "temperature": {} if temperature is None else {"current": temperature & 0xFF},
        "power_on_time": {} if 9 not in raw else {"hours": raw[9] & 0xFFFFFFFF}
    }


def read_nvme(number):
    # Property 50 = protocol data; NVMe (3), log page (2), health log (2).
    request = struct.pack("<2I10I", 50, 0, 3, 2, 2, 0, 40, 512, 0, 0, 0, 0)
    reply = ioctl(number, IOCTL_STORAGE_QUERY_PROPERTY, request + bytes(512), 560)

    if len(reply) < 560:
        raise OSError("The drive returned an incomplete reply.")

    log = reply[48:]
    kelvin = int.from_bytes(log[1:3], "little")
    health = {"percentage_used": log[5]}

    if kelvin:
        health["temperature"] = kelvin - 273

    return {
        "smart_status": {"passed": log[0] == 0},
        "nvme_smart_health_information_log": health,
        "temperature": {} if not kelvin else {"current": kelvin - 273},
        "power_on_time": {"hours": int.from_bytes(log[128:144], "little")}
    }


def read_smart(number):
    """Return data shaped like smartctl's JSON, or raise OSError."""

    # Property 0 = device description. The bus type is at byte 28.
    reply = ioctl(number, IOCTL_STORAGE_QUERY_PROPERTY, bytes(12), 1024)

    if len(reply) < 32:
        raise OSError("Could not identify the drive's connection type.")

    bus = struct.unpack_from("<I", reply, 28)[0]

    if bus in ATA_BUSES:
        return read_sata(number)

    if bus == NVME_BUS:
        return read_nvme(number)

    raise OSError("This connection type (such as USB or RAID) is not supported.")


if __name__ == "__main__":
    try:
        print(json.dumps(read_smart(int(sys.argv[1])), indent=2))
    except (IndexError, ValueError):
        print("Usage: python windows_smart.py <drive number, e.g. 0>")
    except OSError as error:
        print(f"Could not read the drive: {error}")
