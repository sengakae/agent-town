"""Make approved commands stop when the town stops, even if it is killed."""
import contextlib
import ctypes
import os
import signal
import sys
import time
from ctypes import wintypes

KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMIT_INFORMATION = 9
PROCESS_ID_LIST = 3
ERROR_MORE_DATA = 234
ROUNDS = 20
ROUND_SECONDS = 0.05

_job = None  # our own job only: the process may also sit in one made by whatever started it


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _ProcessIds(ctypes.Structure):
    _fields_ = [
        ("NumberOfAssignedProcesses", wintypes.DWORD),
        ("NumberOfProcessIdsInList", wintypes.DWORD),
        ("ProcessIdList", ctypes.c_size_t * 1024),
    ]


def end_children_with_me() -> None:
    """Put this process in a Windows job that ends everything in it once this process is gone."""
    global _job
    if sys.platform != "win32":
        return  # shortcut: Windows only, add a process group if the town ever runs elsewhere
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
    job = kernel32.CreateJobObjectW(None, None)  # never closed here: Windows closes it when this process ends
    if not (
        job
        and kernel32.SetInformationJobObject(job, EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits))
        and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    _job = job


def end_children() -> None:
    """End every process this one has started, however deep. Does nothing before end_children_with_me()."""
    if _job is None:
        return
    for _ in range(ROUNDS):  # again, in case one was starting another
        others = [pid for pid in _pids_in_job() if pid != os.getpid()]
        if not others:
            return
        for pid in others:
            with contextlib.suppress(OSError):  # it ended by itself first
                os.kill(pid, signal.SIGTERM)  # on Windows this ends it at once
        time.sleep(ROUND_SECONDS)
    raise RuntimeError("Some of the town's processes would not stop.")


def _pids_in_job() -> list[int]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
    ]
    found = _ProcessIds()
    if not kernel32.QueryInformationJobObject(_job, PROCESS_ID_LIST, ctypes.byref(found), ctypes.sizeof(found), None):
        if ctypes.get_last_error() != ERROR_MORE_DATA:  # a full list is still a list; the next round gets the rest
            raise ctypes.WinError(ctypes.get_last_error())
    return list(found.ProcessIdList[: found.NumberOfProcessIdsInList])
