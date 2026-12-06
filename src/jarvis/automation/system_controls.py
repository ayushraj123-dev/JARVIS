"""Windows system controls: volume, mute, screen brightness, lock, battery, and uptime."""

from __future__ import annotations

import ctypes
from ctypes import POINTER, c_float, c_int, c_uint, c_void_p
from typing import Optional

import comtypes
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, HRESULT


class UnsupportedHardwareError(RuntimeError):
    """Raised when the host hardware does not support a requested control (e.g. brightness)."""


class _IAudioEndpointVolume(comtypes.IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint), "pnChannelCount")),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float, "fLevelDB"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float), "pfLevelDB")),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint, "nChannel"), (["in"], c_float, "fLevelDB"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint, "nChannel"), (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pfLevelDB")),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD([], HRESULT, "SetMute", (["in"], c_int, "bMute"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(c_int), "pbMute")),
    ]


class _IMMDevice(comtypes.IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], c_uint, "dwClsCtx"), (["in"], c_void_p, "pActivationParams"), (["out"], POINTER(c_void_p), "ppInterface")),
    ]


class _IMMDeviceEnumerator(comtypes.IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "dataFlow"), (["in"], c_uint, "dwStateMask"), (["out"], POINTER(c_void_p), "ppDevices")),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "dataFlow"), (["in"], c_int, "role"), (["out"], POINTER(POINTER(_IMMDevice)), "ppEndpoint")),
    ]


_CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")


def _with_endpoint_volume(fn):
    comtypes.CoInitialize()
    try:
        enum = comtypes.CoCreateInstance(_CLSID_MMDeviceEnumerator, _IMMDeviceEnumerator, CLSCTX_ALL)
        dev = enum.GetDefaultAudioEndpoint(0, 1)
        iface = dev.Activate(ctypes.byref(_IAudioEndpointVolume._iid_), CLSCTX_ALL, None)
        vol = ctypes.cast(iface, POINTER(_IAudioEndpointVolume))
        return fn(vol)
    finally:
        comtypes.CoUninitialize()


def get_volume() -> tuple[int, bool]:
    """Return (volume_percent, is_muted)."""
    def _read(vol):
        pct = int(round(float(vol.GetMasterVolumeLevelScalar()) * 100))
        muted = bool(vol.GetMute())
        return pct, muted

    return _with_endpoint_volume(_read)


def set_volume(percent: int) -> int:
    """Set master volume (0..100) and return new percentage."""
    if not 0 <= percent <= 100:
        raise ValueError("Volume percentage must be between 0 and 100.")

    def _write(vol):
        vol.SetMasterVolumeLevelScalar(float(percent) / 100.0, None)
        return int(round(float(vol.GetMasterVolumeLevelScalar()) * 100))

    return _with_endpoint_volume(_write)


def change_volume(delta: int) -> int:
    """Adjust master volume by delta (-100..100) and return new percentage."""
    current, _muted = get_volume()
    target = max(0, min(100, current + delta))
    return set_volume(target)


def set_mute(muted: bool) -> bool:
    """Mute or unmute master audio output."""
    def _write(vol):
        vol.SetMute(1 if muted else 0, None)
        return bool(vol.GetMute())

    return _with_endpoint_volume(_write)


def get_brightness() -> int:
    """Return current screen brightness (0..100) via WMI, or raise UnsupportedHardwareError."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        wmi = win32com.client.GetObject(r"winmgmts:\\.\root\WMI")
        instances = list(wmi.InstancesOf("WmiMonitorBrightness"))
        if not instances:
            raise UnsupportedHardwareError("This display does not support WMI brightness control.")
        return int(instances[0].CurrentBrightness)
    except UnsupportedHardwareError:
        raise
    except Exception as exc:
        raise UnsupportedHardwareError(f"Brightness control is unsupported on this display: {exc}") from exc
    finally:
        pythoncom.CoUninitialize()


def set_brightness(percent: int) -> int:
    """Set screen brightness (0..100) via WMI."""
    if not 0 <= percent <= 100:
        raise ValueError("Brightness percentage must be between 0 and 100.")
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        wmi = win32com.client.GetObject(r"winmgmts:\\.\root\WMI")
        methods = list(wmi.InstancesOf("WmiMonitorBrightnessMethods"))
        if not methods:
            raise UnsupportedHardwareError("This display does not support WMI brightness control.")
        methods[0].WmiSetBrightness(1, int(percent))
        return int(percent)
    except UnsupportedHardwareError:
        raise
    except Exception as exc:
        raise UnsupportedHardwareError(f"Unable to set screen brightness: {exc}") from exc
    finally:
        pythoncom.CoUninitialize()


def change_brightness(delta: int) -> int:
    """Adjust screen brightness by delta."""
    current = get_brightness()
    target = max(0, min(100, current + delta))
    return set_brightness(target)


def lock_workstation() -> bool:
    """Lock the active Windows session."""
    return bool(ctypes.windll.user32.LockWorkStation())


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def get_battery_status() -> str:
    """Return human-readable battery percentage and AC power state."""
    sps = _SystemPowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
        raise RuntimeError("Unable to query Windows power status.")
    pct = int(sps.BatteryLifePercent)
    if pct == 255 or (sps.BatteryFlag & 128):
        return "No system battery detected (running on AC power)."
    ac = "plugged in" if sps.ACLineStatus == 1 else "on battery"
    return f"Battery is at {pct}% and {ac}."


def get_system_uptime() -> str:
    """Return formatted Windows system uptime."""
    ms = int(ctypes.windll.kernel32.GetTickCount64())
    total_sec = ms // 1000
    days, rem = divmod(total_sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _sec = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    return f"System uptime is {', '.join(parts)}."
