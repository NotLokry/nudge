import time

import pytest

pytest.importorskip("winreg")  # Windows-only module

from nudge.system import start_instance_server
from nudge.winsys import covers_monitor, is_fullscreen_anywhere, primary_work_area


def test_desktop_is_not_fullscreen():
    m = (0, 0, 1920, 1080)
    assert not covers_monitor(m, m, "Progman")
    assert not covers_monitor(m, m, "WorkerW")


def test_game_window_is_fullscreen():
    assert covers_monitor((0, 0, 1920, 1080), (0, 0, 1920, 1080), "UnityWndClass")
    assert covers_monitor((-1680, 0, 0, 1050), (-1680, 0, 0, 1050), "Chrome_WidgetWin_1")


def test_normal_window_is_not():
    assert not covers_monitor((0, 0, 1920, 1040), (0, 0, 1920, 1080), "Notepad")


def test_single_instance():
    hits = []
    assert start_instance_server(lambda: hits.append(1), port=47999)
    assert start_instance_server(lambda: None, port=47999) is False
    end = time.time() + 1
    while not hits and time.time() < end:
        time.sleep(0.02)
    assert hits == [1]


def test_live_calls_dont_crash():
    assert isinstance(is_fullscreen_anywhere(), bool)
    l, t, r, b = primary_work_area()
    assert r > l and b > t


def test_maximized_captioned_window_is_not_fullscreen():
    mon = (1920, 0, 3520, 900)
    assert not covers_monitor((1912, -8, 3528, 908), mon, "Chrome_WidgetWin_1", has_caption=True)
