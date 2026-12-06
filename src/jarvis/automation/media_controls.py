"""Windows media playback controls using virtual media key events."""

from __future__ import annotations

import ctypes

_VK_MEDIA_NEXT_TRACK = 0xB0
_VK_MEDIA_PREV_TRACK = 0xB1
_VK_MEDIA_PLAY_PAUSE = 0xB3
_KEYEVENTF_KEYUP = 0x0002


def _send_vk(vk_code: int) -> None:
    user32 = ctypes.windll.user32
    user32.keybd_event(vk_code, 0, 0, 0)
    user32.keybd_event(vk_code, 0, _KEYEVENTF_KEYUP, 0)


def media_play_pause() -> str:
    _send_vk(_VK_MEDIA_PLAY_PAUSE)
    return "Toggled media play/pause."


def media_next_track() -> str:
    _send_vk(_VK_MEDIA_NEXT_TRACK)
    return "Skipped to the next track."


def media_previous_track() -> str:
    _send_vk(_VK_MEDIA_PREV_TRACK)
    return "Returned to the previous track."
