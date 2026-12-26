"""Make approved commands stop when the town stops, even if it is killed."""
import contextlib
import ctypes
import os
import select
import signal
import subprocess
import sys
import time
from ctypes import wintypes

KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMIT_INFORMATION = 9
PROCESS_ID_LIST = 3
ERROR_MORE_DATA = 234
ROUNDS = 20
ROUND_SECONDS = 0.05

WATCH_SECONDS = 1

_job = None  # our own job only: the process may also sit in one made by whatever started it
_pipe_to_watcher = None  # macOS: never written to; it closes when this process ends, however it ends
_seen = {}  # macOS: when each process below this one started, by pid. An orphan can only be found by having been seen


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
    """Make sure everything this process starts ends once it is gone. Call it before starting any thread."""
    global _job
    if sys.platform != "win32":
        _start_watcher()
        return
    # A Windows job ends everything in it once the last handle to it is closed.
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


def note_children() -> None:
    """Call before ending an agent: on macOS, its commands can no longer be traced to the town afterwards."""
    if _pipe_to_watcher is not None:
        _look(os.getpid())


def end_children() -> None:
    """End every process this one has started, however deep. Does nothing before end_children_with_me()."""
    if _job is not None:
        _end_all(lambda: [pid for pid in _pids_in_job() if pid != os.getpid()], signal.SIGTERM)  # ends it at once
    elif _pipe_to_watcher is not None:
        _end_all(lambda: _look(os.getpid()), signal.SIGKILL)


def _end_all(find, how: int) -> None:
    for _ in range(ROUNDS):  # again, in case one was starting another
        others = find()
        if not others:
            return
        for pid in others:
            with contextlib.suppress(OSError):  # it ended by itself first
                os.kill(pid, how)
        time.sleep(ROUND_SECONDS)
    raise RuntimeError("Some of the town's processes would not stop.")


def _start_watcher() -> None:
    """Leave a small process behind that outlives this one just long enough to end what it started."""
    global _pipe_to_watcher
    town = os.getpid()
    # What the town starts joins its process group, so it can be found even if the watcher never saw it. Leading a
    # new group would cost a terminal its Ctrl+C, but a shell has already made the town the leader of one there.
    if os.getpgrp() != town and not os.isatty(0):
        os.setpgid(0, 0)
    closed_with_town, _pipe_to_watcher = os.pipe()
    if child := os.fork():
        os.waitpid(child, 0)
        os.close(closed_with_town)
        return
    try:
        os.setsid()  # Ctrl+C in the town's terminal must not stop it
        if os.fork() == 0:  # a grandchild is not below the town, so it does not find itself
            _watch(town, closed_with_town)
    finally:
        os._exit(0)  # never run the town's own code or clean-up here


def _watch(town: int, closed_with_town: int) -> None:
    nowhere = os.open(os.devnull, os.O_RDWR)
    for stream in range(3):
        os.dup2(nowhere, stream)
    # Let go of everything else the town had open, above all its port and its own end of the pipe.
    os.closerange(3, closed_with_town)
    os.closerange(closed_with_town + 1, 256)
    # shortcut: a command in a group of its own that also loses its agent within a second of starting is missed
    while not select.select([closed_with_town], [], [], WATCH_SECONDS)[0]:
        _look(town)
    _end_all(lambda: _look(town), signal.SIGKILL)


def _look(town: int) -> list[int]:
    """The processes below the town now, including those whose parent has ended since the last look."""
    global _seen
    with subprocess.Popen(["ps", "-axo", "pid=,ppid=,pgid=,stat=,lstart="], stdout=subprocess.PIPE) as ps:
        listing = ps.stdout.read().decode(errors="replace")
    if ps.returncode:
        raise RuntimeError("The list of running processes is not available.")
    _seen = below(town, listing, _seen)
    _seen.pop(ps.pid, None)  # it lists itself
    return list(_seen)


def below(town: int, listing: str, seen: dict[int, str]) -> dict[int, str]:
    """Pids and start times of everything in a ps listing that is below the town, in its group, or below one seen."""
    children, started, group = {}, {}, []
    for line in listing.splitlines():
        pid, parent, leader, state, start = line.split(None, 4)
        if state.startswith("Z"):
            continue  # already ended, only not collected yet
        started[int(pid)] = start
        children.setdefault(int(parent), []).append(int(pid))
        if int(leader) == town:
            group.append(int(pid))
    # A pid gets reused, so one seen before only counts if it also started at the same time.
    to_visit = [town, *group, *(pid for pid, start in seen.items() if started.get(pid) == start)]
    found = {}
    while to_visit:
        pid = to_visit.pop()
        if pid not in found:
            found[pid] = started.get(pid)  # the town itself may be gone
            to_visit.extend(children.get(pid, []))
    del found[town]
    return found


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
