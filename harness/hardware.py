"""Read local CPU topology and available memory without changing OS configuration."""
from __future__ import annotations

import ctypes
from dataclasses import asdict, dataclass
import hashlib
import json
import os
import platform
import struct
import subprocess
import time

import psutil

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass(frozen=True)
class Hardware:
    cpu_name: str
    physical_cores: int
    logical_cpus: int
    performance_cpus: tuple[int, ...]
    physical_cpus: tuple[int, ...]
    ram_total: int
    ram_available: int
    gpu_name: str = ""
    gpu_uuid: str = ""
    driver: str = ""
    vram_total: int = 0
    vram_available: int = 0
    compute_cap: str = ""

    def fingerprint(self) -> str:
        stable = asdict(self)
        stable.pop("ram_available")
        stable.pop("vram_available")
        return hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()


def compute_capability_major(compute_cap: str) -> int | None:
    """Return the major CUDA compute capability (e.g. 12 for '12.0'), or None."""
    text = str(compute_cap or "").strip()
    if not text:
        return None
    try:
        return int(text.split(".", 1)[0])
    except ValueError:
        return None


def driver_major(driver: str) -> int | None:
    """Return the major NVIDIA driver version (e.g. 591 for '591.44'), or None."""
    text = str(driver or "").strip()
    if not text:
        return None
    try:
        return int(text.split(".", 1)[0])
    except ValueError:
        return None


def is_blackwell(hw: Hardware | None = None) -> bool:
    """True when the first NVIDIA GPU is Blackwell architecture (compute capability >= 12.0)."""
    info = hw if hw is not None else detect_hardware()
    major = compute_capability_major(info.compute_cap)
    return major is not None and major >= 12


def is_ampere_or_newer(hw: Hardware | None = None) -> bool:
    """True when the first NVIDIA GPU is Ampere or newer (RTX 30/40/50, compute capability >= 8.0)."""
    info = hw if hw is not None else detect_hardware()
    major = compute_capability_major(info.compute_cap)
    return major is not None and major >= 8


def cpu_sets() -> tuple[tuple[int, ...], tuple[int, ...]]:
    if os.name != "nt":
        return (), ()
    try:
        fn = ctypes.windll.kernel32.GetSystemCpuSetInformation
        fn.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p, ctypes.c_ulong]
        fn.restype = ctypes.c_bool
        required = ctypes.c_ulong()
        fn(None, 0, ctypes.byref(required), None, 0)
        if not 0 < required.value < 4 * 1024 * 1024:
            return (), ()
        buffer = ctypes.create_string_buffer(required.value)
        if not fn(buffer, required.value, ctypes.byref(required), None, 0):
            return (), ()
        rows = {}
        offset = 0
        while offset < required.value:
            size, kind = struct.unpack_from("<II", buffer, offset)
            if size < 20 or offset + size > required.value:
                return (), ()
            if kind == 0:
                group, logical, core, _, _, efficiency, flags = struct.unpack_from("<HBBBBBB", buffer, offset + 12)
                # Avoid CPU sets allocated exclusively to another process.
                if not flags & 2 or flags & 4:
                    rows.setdefault((group, core), (efficiency, group * 64 + logical))
            offset += size
        if not rows:
            return (), ()
        top = max(efficiency for efficiency, _ in rows.values())
        performance = tuple(sorted(cpu for efficiency, cpu in rows.values() if efficiency == top))
        physical = tuple(sorted(cpu for _, cpu in rows.values()))
        return performance, physical
    except (AttributeError, OSError, ValueError, struct.error):
        return (), ()


_gpu_cache = {"time": 0, "row": None}


def detect_hardware(*, fresh=False) -> Hardware:
    performance, physical = cpu_sets()
    memory = psutil.virtual_memory()
    physical_count = len(physical) or psutil.cpu_count(logical=False) or 1
    logical_count = psutil.cpu_count() or physical_count
    if fresh or time.monotonic() - _gpu_cache["time"] > 2:
        gpu = ("", "", "", 0, 0, "")
        for query in ("name,uuid,driver_version,memory.total,memory.free,compute_cap",
                      "name,uuid,driver_version,memory.total,memory.free"):
            try:
                output = subprocess.run(["nvidia-smi", f"--query-gpu={query}",
                    "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                    creationflags=NO_WINDOW)
                if output.returncode != 0 or not output.stdout.strip():
                    continue
                row = [s.strip() for s in output.stdout.splitlines()[0].split(",")]
                cap = row[5] if len(row) > 5 and row[5] not in ("[N/A]", "N/A") else ""
                gpu = (row[0], row[1], row[2], int(row[3]) * 2**20, int(row[4]) * 2**20, cap)
                break
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                continue
        _gpu_cache.update(time=time.monotonic(), row=gpu)
    gpu = _gpu_cache["row"] or ("", "", "", 0, 0, "")
    return Hardware(platform.processor(), physical_count, logical_count, performance, physical,
                    memory.total, memory.available, *gpu)


def mask(cpus: tuple[int, ...]) -> str:
    return hex(sum(1 << cpu for cpu in cpus))


class _MemoryCounters(ctypes.Structure):
    """PROCESS_MEMORY_COUNTERS_EX2 (Windows 10 1809 and later)."""
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
        (name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            "PrivateUsage", "PrivateWorkingSetSize")] + [("SharedCommitUsage", ctypes.c_ulonglong)]


class _PerformanceInformation(ctypes.Structure):
    """PERFORMANCE_INFORMATION (psapi)."""
    _fields_ = [("cb", ctypes.c_ulong)] + [(name, ctypes.c_size_t) for name in (
        "CommitTotal", "CommitLimit", "CommitPeak", "PhysicalTotal", "PhysicalAvailable", "SystemCache",
        "KernelTotal", "KernelPaged", "KernelNonpaged", "PageSize")] + [
        (name, ctypes.c_ulong) for name in ("HandleCount", "ProcessCount", "ThreadCount")]


def commit_headroom() -> int | None:
    """Bytes Windows can still commit before its current commit limit (RAM plus page file), or None.

    While there is room, Windows can page memory out to make RAM available; when
    it is gone, allocations fail."""
    if os.name != "nt":
        return None
    info = _PerformanceInformation(cb=ctypes.sizeof(_PerformanceInformation))
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.K32GetPerformanceInfo(ctypes.byref(info), info.cb):
        return None
    return max(0, info.CommitLimit - info.CommitTotal) * info.PageSize


def shared_working_set(pids) -> int:
    """Bytes of these processes' working sets that are not private to them.

    These are mostly file pages the processes map, such as model weights read in
    place from their files. Windows drops them when memory runs short and reads
    them again on use, yet does not count them as available memory. Processes
    that cannot be read count as zero."""
    if os.name != "nt":
        return 0
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
    kernel32.K32GetProcessMemoryInfo.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)
    kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
    total = 0
    for pid in pids:
        handle = kernel32.OpenProcess(0x1000 | 0x0010, False, pid)  # limited query information, VM read
        if not handle:
            continue
        try:
            counters = _MemoryCounters(cb=ctypes.sizeof(_MemoryCounters))
            if kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                total += max(0, counters.WorkingSetSize - counters.PrivateWorkingSetSize)
        finally:
            kernel32.CloseHandle(handle)
    return total
