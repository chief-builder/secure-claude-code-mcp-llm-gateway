"""What the broker does differently on Windows, apart from private files.

Three things a Mac does with process groups, signals and the terminal's settings:
ending Claude Code together with everything it started, hearing that the broker is
to stop, and putting the console back as it was. Nothing here runs on a Mac.
"""

import asyncio
import ctypes
import os
import threading
import time

_END_WITH_THE_HANDLE = 0x2000
# Given when Claude Code is started: it exists, and does nothing until `Job.add` lets it run.
START_SUSPENDED = 0x00000004
_INPUT, _OUTPUT = -10, -11
# Ctrl-C is 0 and is left to Python. These are Ctrl-Break and the window being closed,
# and the two Windows sends for a sign-out and a shutdown. Windows documents the last
# two as reaching services only, so the broker may never hear them; only the first two
# were tried.
_STOP_REQUESTS = (1, 2, 5, 6)


class _BasicLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32),
                ("smallest_set", ctypes.c_size_t), ("largest_set", ctypes.c_size_t),
                ("processes", ctypes.c_uint32), ("affinity", ctypes.c_size_t),
                ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32)]


class _Limits(ctypes.Structure):
    _fields_ = [("basic", _BasicLimits), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


class _Accounting(ctypes.Structure):
    _fields_ = [("user_time", ctypes.c_int64), ("kernel_time", ctypes.c_int64),
                ("period_user_time", ctypes.c_int64), ("period_kernel_time", ctypes.c_int64),
                ("page_faults", ctypes.c_uint32), ("total", ctypes.c_uint32), ("active", ctypes.c_uint32),
                ("ended", ctypes.c_uint32)]


_HANDLER = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_uint32) if hasattr(ctypes, "WINFUNCTYPE") else None
_KERNEL = None


def _kernel():
    global _KERNEL
    if _KERNEL is None:
        void, u32, flag = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, arguments in (
            ("CreateJobObjectW", void, [void, ctypes.c_wchar_p]),
            ("SetInformationJobObject", flag, [void, u32, void, u32]),
            ("QueryInformationJobObject", flag, [void, u32, void, u32, void]),
            ("AssignProcessToJobObject", flag, [void, void]),
            ("TerminateJobObject", flag, [void, u32]),
            ("OpenProcess", void, [u32, flag, u32]),
            ("TerminateProcess", flag, [void, u32]),
            ("CloseHandle", flag, [void]),
            ("GetStdHandle", void, [u32]),
            ("GetConsoleMode", flag, [void, ctypes.POINTER(u32)]),
            ("SetConsoleMode", flag, [void, u32]),
            ("SetConsoleCtrlHandler", flag, [_HANDLER, flag]),
        ):
            function = getattr(kernel, name)
            function.restype, function.argtypes = result, arguments
        # Lets a process started suspended run. Not in Windows' documented set, and long stable.
        kernel.resume = ctypes.WinDLL("ntdll").NtResumeProcess
        kernel.resume.restype, kernel.resume.argtypes = ctypes.c_int32, [void]
        _KERNEL = kernel
    return _KERNEL


def _failed():
    return ctypes.WinError(ctypes.get_last_error())


class Job:
    """A set of processes that Windows ends together.

    Claude Code is put in one, and so is everything it starts. The set is ended when
    the broker says so, and by Windows itself when the broker is gone, however it went.
    """

    def __init__(self):
        kernel = _kernel()
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise _failed()
        limits = _Limits()
        limits.basic.flags = _END_WITH_THE_HANDLE
        if not kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = _failed()
            kernel.CloseHandle(self.handle)
            raise error

    def add(self, pid):
        """Put a process that was started suspended in the set, then let it run.

        A set holds only what its members start after they join, so the process must
        not have run before. If it cannot be added it is ended, never left running.
        """
        kernel = _kernel()
        # The rights to put a process in a job, to end it and to let it run.
        process = kernel.OpenProcess(0x0100 | 0x0001 | 0x0800, 0, pid)
        if not process:
            raise _failed()
        try:
            if not kernel.AssignProcessToJobObject(self.handle, process):
                error = _failed()
                kernel.TerminateProcess(process, 1)
                raise error
            if kernel.resume(process) < 0:
                kernel.TerminateProcess(process, 1)
                raise OSError("Claude Code could not be let run")
        finally:
            kernel.CloseHandle(process)

    def running(self):
        counted = _Accounting()
        if not _kernel().QueryInformationJobObject(self.handle, 1, ctypes.byref(counted),
                                                   ctypes.sizeof(counted), None):
            raise _failed()
        return counted.active

    def end(self, wait=2):
        """End every process in the set, and wait a moment until Windows says none is left."""
        _kernel().TerminateJobObject(self.handle, 1)
        until = time.monotonic() + wait
        while self.running() and time.monotonic() < until:
            time.sleep(0.01)

    def close(self):
        if self.handle:
            _kernel().CloseHandle(self.handle)
            self.handle = None


class StopRequests:
    """Hears Ctrl-Break and the window being closed.

    `stop` is called, on a thread of Windows' own, when one arrives. Windows ends the
    program soon after such a request is answered, so the answer waits, for at most
    `patience` seconds, until `finished` has been called: the broker's clearing-up.
    """

    def __init__(self, stop, patience=4):
        self.done = threading.Event()

        def heard(request):
            if request not in _STOP_REQUESTS:
                return 0
            stop()
            self.done.wait(patience)
            return 1
        self.handler = _HANDLER(heard)
        if not _kernel().SetConsoleCtrlHandler(self.handler, 1):
            raise _failed()

    def finished(self):
        self.done.set()
        _kernel().SetConsoleCtrlHandler(self.handler, 0)


def report_pipe(loop, limit):
    """A pipe for Claude Code's report that the broker owns: (what to read from, the end to give the child).

    Windows' event loop cannot read a pipe made this way, and with a pipe of its own
    it does not report the child's exit, in some Python versions, while anything the
    child started still holds the pipe. So a thread reads, and hands on what it reads.
    It ends when every writer has gone, which ending the job makes sure of.
    """
    read_end, write_end = os.pipe()
    reader = asyncio.StreamReader(limit=limit, loop=loop)

    def pump():
        try:
            while chunk := os.read(read_end, 65536):
                loop.call_soon_threadsafe(reader.feed_data, chunk)
        except (OSError, RuntimeError):
            # RuntimeError: the event loop has closed, so nobody is reading any more.
            pass
        finally:
            os.close(read_end)
            try:
                loop.call_soon_threadsafe(reader.feed_eof)
            except RuntimeError:
                pass
    threading.Thread(target=pump, daemon=True).start()
    return reader, write_end


def console_modes():
    """How the console's input and output are set, to be put back later; None for one that is not a console."""
    kernel = _kernel()
    modes = []
    for which in (_INPUT, _OUTPUT):
        mode = ctypes.c_uint32()
        modes.append(mode.value if kernel.GetConsoleMode(kernel.GetStdHandle(which & 0xFFFFFFFF),
                                                         ctypes.byref(mode)) else None)
    return modes


def restore_console(modes):
    kernel = _kernel()
    for which, mode in zip((_INPUT, _OUTPUT), modes):
        if mode is not None:
            kernel.SetConsoleMode(kernel.GetStdHandle(which & 0xFFFFFFFF), mode)
