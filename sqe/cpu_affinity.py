"""DCSAFFINITY (XO 2026-12-05, Experimental "DCS on Performance Cores Only"): the DCS that SQE starts runs on the CPU's performance cores only, as XO's
Start-menu shortcut does (`start /affinity FFFF`). On a hybrid Intel CPU (12th generation and later) the P-cores are the logical processors with the
highest EfficiencyClass in Windows' CPU set list; the E-cores have a lower one. Windows only; elsewhere, or on a CPU whose cores are all one class, there
is no mask and nothing is changed. The local dedicated server is never touched. Plain Python with ctypes (no psutil: it is not a dependency).

Like a C# P/Invoke: `ctypes.WinDLL("kernel32")` loads the DLL and each function gets its argument and return types before it is called.
"""
import struct
import sys

# SYSTEM_CPU_SET_INFORMATION (winnt.h): Size (DWORD) at 0, Type (DWORD) at 4, then the CpuSet member: Id (DWORD) at 8, Group (WORD) at 12,
# LogicalProcessorIndex (BYTE) at 14, CoreIndex 15, LastLevelCacheIndex 16, NumaNodeIndex 17, EfficiencyClass (BYTE) at 18.
CPU_SET_TYPE = 0                 # CpuSetInformation, the only type Windows returns today
GROUP_OFFSET = 12
INDEX_OFFSET = 14
EFFICIENCY_OFFSET = 18
MIN_RECORD_SIZE = 20


def mask_from_cpu_sets(records):
    """The affinity mask of the performance cores from [(group, logical processor index, efficiency class)]: group 0 only (a process's mask covers one
    group), the processors of the highest class, bit = index. -> int, or None when there is nothing to choose (no records, or every class equal)."""
    group_zero = []
    for group, index, efficiency_class in records:
        if group == 0:
            group_zero.append((index, efficiency_class))
    if not group_zero:
        return None
    classes = set()
    for _index, efficiency_class in group_zero:
        classes.add(efficiency_class)
    if len(classes) < 2:
        return None                                # not a hybrid CPU: every core is the same kind
    best_class = max(classes)
    mask = 0
    for index, efficiency_class in group_zero:
        if efficiency_class == best_class:
            mask = mask | (1 << index)
    return mask


def parse_cpu_set_buffer(data: bytes):
    """[(group, logical processor index, efficiency class)] from the raw buffer GetSystemCpuSetInformation fills (records of varying Size, one after the other)."""
    records = []
    offset = 0
    while offset + MIN_RECORD_SIZE <= len(data):
        size, record_type = struct.unpack_from("<II", data, offset)
        if size < MIN_RECORD_SIZE:
            break                                  # a broken record: stop rather than loop
        if record_type == CPU_SET_TYPE:
            group = struct.unpack_from("<H", data, offset + GROUP_OFFSET)[0]
            index = data[offset + INDEX_OFFSET]
            efficiency_class = data[offset + EFFICIENCY_OFFSET]
            records.append((group, index, efficiency_class))
        offset += size
    return records


def _kernel32():
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetSystemCpuSetInformation.argtypes = [ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG), wintypes.HANDLE, wintypes.ULONG]
    kernel32.GetSystemCpuSetInformation.restype = wintypes.BOOL
    kernel32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    kernel32.SetProcessAffinityMask.restype = wintypes.BOOL
    return kernel32


def performance_core_mask():
    """The P-cores' affinity mask on this PC (XO's i7-12700K: 0xFFFF, logical processors 0-15), or None (not Windows, not a hybrid CPU, or the call failed)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = _kernel32()
        needed = wintypes.ULONG(0)
        kernel32.GetSystemCpuSetInformation(None, 0, ctypes.byref(needed), None, 0)      # the first call only asks for the buffer size
        if needed.value <= 0:
            return None
        buffer = ctypes.create_string_buffer(needed.value)
        if not kernel32.GetSystemCpuSetInformation(buffer, needed.value, ctypes.byref(needed), None, 0):
            return None
        return mask_from_cpu_sets(parse_cpu_set_buffer(buffer.raw[:needed.value]))
    except (OSError, AttributeError, ValueError):
        return None


def apply_to_process(process, mask) -> str:
    """Sets `process`'s (a subprocess.Popen) affinity to `mask`. -> "" when done, else why not (for the log). Never raises."""
    if sys.platform != "win32":
        return "not Windows"
    if not mask:
        return "no E-cores on this CPU"
    try:
        import ctypes
        handle = getattr(process, "_handle", None)        # Popen's process handle on Windows
        if handle is None:
            return "no process handle"
        kernel32 = _kernel32()
        if not kernel32.SetProcessAffinityMask(int(handle), int(mask)):
            return "SetProcessAffinityMask failed (Windows error %d)" % ctypes.get_last_error()
        return ""
    except (OSError, AttributeError, ValueError) as error:
        return "error: %s" % error


def mask_text(mask) -> str:
    """What the Settings window shows beside the box: "P-cores: FFFF", or "no E-cores on this CPU"."""
    if not mask:
        return "no E-cores on this CPU"
    return "P-cores: %X" % mask
