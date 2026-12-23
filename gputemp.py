"""
How hot the graphics card (GPU) is.

Windows already knows this (it's what Task Manager shows), so there's nothing to install. On Linux the
temperature comes from the system's own sensors, or from NVIDIA's nvidia-smi program. Macs don't share it.
"""
import ctypes
import platform
import shutil
import subprocess


def read() -> list:
    """The temperature of every graphics card that shares one, in Celsius. Empty if none does."""
    system = platform.system()
    temps = []
    if system == "Windows":
        try:
            temps = _windows()
        except (OSError, AttributeError):
            pass  # an older Windows without this
    elif system == "Linux":
        temps = _linux()
    if not temps and system != "Darwin":
        temps = _nvidia_smi()
    return [t for t in temps if 0 < t < 125]


def _windows() -> list:
    """Ask Windows the way Task Manager does. Needs no administrator rights."""
    class AdapterInfo(ctypes.Structure):  # D3DKMT_ADAPTERINFO
        _fields_ = [("handle", ctypes.c_uint32), ("luid_low", ctypes.c_uint32), ("luid_high", ctypes.c_int32),
                    ("sources", ctypes.c_uint32), ("precise", ctypes.c_int32)]

    class EnumAdapters(ctypes.Structure):  # D3DKMT_ENUMADAPTERS2
        _fields_ = [("count", ctypes.c_uint32), ("adapters", ctypes.POINTER(AdapterInfo))]

    class PerfData(ctypes.Structure):  # D3DKMT_ADAPTER_PERFDATA
        _fields_ = [("index", ctypes.c_uint32), ("memory_frequency", ctypes.c_uint64),
                    ("max_memory_frequency", ctypes.c_uint64), ("max_memory_frequency_oc", ctypes.c_uint64),
                    ("memory_bandwidth", ctypes.c_uint64), ("pcie_bandwidth", ctypes.c_uint64),
                    ("fan_rpm", ctypes.c_uint32), ("power", ctypes.c_uint32),
                    ("temperature", ctypes.c_uint32),  # in tenths of a degree
                    ("power_state_override", ctypes.c_uint8)]

    class Query(ctypes.Structure):  # D3DKMT_QUERYADAPTERINFO
        _fields_ = [("handle", ctypes.c_uint32), ("type", ctypes.c_int32), ("data", ctypes.c_void_p),
                    ("size", ctypes.c_uint32)]

    class Close(ctypes.Structure):  # D3DKMT_CLOSEADAPTER
        _fields_ = [("handle", ctypes.c_uint32)]

    ADAPTER_PERFDATA = 62  # KMTQAITYPE_ADAPTERPERFDATA
    gdi32 = ctypes.WinDLL("gdi32")
    found = EnumAdapters()
    if gdi32.D3DKMTEnumAdapters2(ctypes.byref(found)) != 0 or not found.count:  # first: how many?
        return []
    adapters = (AdapterInfo * found.count)()
    found.adapters = adapters
    if gdi32.D3DKMTEnumAdapters2(ctypes.byref(found)) != 0:
        return []
    temps = []
    for adapter in adapters[:found.count]:
        data = PerfData()
        query = Query(adapter.handle, ADAPTER_PERFDATA, ctypes.addressof(data), ctypes.sizeof(data))
        if gdi32.D3DKMTQueryAdapterInfo(ctypes.byref(query)) == 0:
            temps.append(data.temperature / 10)
        gdi32.D3DKMTCloseAdapter(ctypes.byref(Close(adapter.handle)))
    return temps


def _linux() -> list:
    try:
        import psutil
        groups = psutil.sensors_temperatures()
    except (ImportError, AttributeError, OSError):
        return []
    return [entries[0].current for group, entries in groups.items()
            if group.lower() in ("amdgpu", "radeon", "nouveau") and entries]


def _nvidia_smi() -> list:
    program = shutil.which("nvidia-smi")
    if not program:
        return []
    try:
        out = subprocess.run([program, "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [float(line) for line in out.split() if line.strip().isdigit()]
