"""
Run all WMI work on one long-lived thread.

Flask handles requests on short-lived threads. Releasing a WMI (COM)
object after COM was shut down on its thread can crash Python, so this
thread initializes COM once and never shuts it down between requests.
"""

import gc
import sys
from concurrent.futures import ThreadPoolExecutor


_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wmi")


def _job(function):
    # Must be set before pythoncom is first imported (0 = multithreaded).
    sys.coinit_flags = 0

    import pythoncom
    pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)

    import wmi

    result = None
    failure = None

    try:
        result = function(wmi)
    except Exception as error:
        # Keep only the text: the error itself can hold COM objects.
        failure = str(error)

    # Release leftover COM objects here, on the thread that made them.
    gc.collect()

    if failure is not None:
        raise RuntimeError(failure)

    return result


def run_wmi(function, timeout=15):
    """
    Call function(wmi) on the WMI thread.
    The function must return plain Python data, not WMI objects.
    """

    return _executor.submit(_job, function).result(timeout=timeout)
