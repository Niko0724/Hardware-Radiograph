import psutil
import time
import socket

_previous_counters = None
_previous_time = None


def get_network_info():
    global _previous_counters, _previous_time

    current_time = time.monotonic()
    counters = psutil.net_io_counters()

    current_counters = {
        "bytes_sent": counters.bytes_sent,
        "bytes_received": counters.bytes_recv
    }

    upload_speed = 0
    download_speed = 0

    if _previous_counters is not None and _previous_time is not None:
        elapsed = current_time - _previous_time

        if elapsed > 0:
            upload_speed = (
                current_counters["bytes_sent"] -
                _previous_counters["bytes_sent"]
            ) / elapsed

            download_speed = (
                current_counters["bytes_received"] -
                _previous_counters["bytes_received"]
            ) / elapsed

    _previous_counters = current_counters
    _previous_time = current_time

    interfaces = psutil.net_if_stats()
    addresses = psutil.net_if_addrs()

    connected = any(
        stats.isup
        and any(
            address.family == socket.AF_INET
            and not address.address.startswith("127.")
            for address in addresses.get(name, [])
        )
        for name, stats in interfaces.items()
    )

    return {
        "connected": connected,
        "download_speed_mbps": round(download_speed * 8 / 1_000_000, 2),
        "upload_speed_mbps": round(upload_speed * 8 / 1_000_000, 2),
        "total_downloaded_mb": round(counters.bytes_recv / (1024 ** 2), 2),
        "total_uploaded_mb": round(counters.bytes_sent / (1024 ** 2), 2)
    }
