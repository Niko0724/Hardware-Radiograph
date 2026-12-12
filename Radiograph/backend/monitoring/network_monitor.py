import psutil
import time
import socket
import threading

_lock = threading.Lock()

_previous_counters = None
_previous_time = None
_last_speeds = (0.0, 0.0)  # (upload, download) in bytes per second


def get_network_info():
    global _previous_counters, _previous_time, _last_speeds

    # Several browser tabs can poll at once; share one baseline safely.
    with _lock:
        current_time = time.monotonic()
        counters = psutil.net_io_counters()

        current = (counters.bytes_sent, counters.bytes_recv)

        if _previous_counters is not None:
            elapsed = current_time - _previous_time

            # Ignore calls that arrive too quickly to measure a speed.
            if elapsed >= 0.5:
                # max(0, ...) guards against counters resetting.
                _last_speeds = (
                    max(0, current[0] - _previous_counters[0]) / elapsed,
                    max(0, current[1] - _previous_counters[1]) / elapsed
                )
                _previous_counters = current
                _previous_time = current_time
        else:
            _previous_counters = current
            _previous_time = current_time

        upload_speed, download_speed = _last_speeds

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
