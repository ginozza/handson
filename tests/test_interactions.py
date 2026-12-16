"""Tests for the cloud overlay and expanded mouse/keyboard/window/UIA interactions."""

from __future__ import annotations

import pytest

from handson import overlay, tools
from handson.actions import keyboard, mouse, uia, windows


def test_overlay_gif_asset_present():
    path = overlay._find_gif_path()
    assert path is not None and path.is_file()
    assert path.name == "handson-halo.gif"


def test_overlay_strip_outer_bg_preserves_center():
    from PIL import Image

    img = Image.new("RGB", (20, 20), (17, 18, 28))
    for x in range(6, 14):
        for y in range(6, 14):
            img.putpixel((x, y), (255, 255, 255))
    for x in range(8, 12):
        for y in range(8, 12):
            img.putpixel((x, y), (78, 76, 230))

    cleaned = overlay._strip_outer_bg(img)
    assert cleaned.getpixel((0, 0)) == overlay._TRANSPARENT_RGB
    assert cleaned.getpixel((7, 7)) == (255, 255, 255)
    assert cleaned.getpixel((10, 10)) == (78, 76, 230)


def test_overlay_magnet_position():
    # Far outside magnet radius -> no pull, not in trash
    cx, cy, in_trash = overlay._magnet_position(100, 100, 500, 900)
    assert (cx, cy, in_trash) == (100, 100, False)

    # Inside magnet radius -> pulled toward target, in_trash=True
    cx, cy, in_trash = overlay._magnet_position(500, 810, 500, 900)
    assert in_trash is True
    assert cy > 810 and cy <= 900

    # Inside snap radius -> snapped directly to target center
    cx, cy, in_trash = overlay._magnet_position(510, 880, 500, 900)
    assert (cx, cy, in_trash) == (500, 900, True)


def test_select_box_and_modifiers(monkeypatch):
    events: list[tuple] = []
    monkeypatch.setattr(mouse.pyautogui, "moveTo", lambda x, y, duration=0: events.append(("move", x, y)))
    monkeypatch.setattr(mouse.pyautogui, "mouseDown", lambda button="left": events.append(("down", button)))
    monkeypatch.setattr(mouse.pyautogui, "mouseUp", lambda button="left": events.append(("up", button)))
    monkeypatch.setattr(mouse.pyautogui, "keyDown", lambda k: events.append(("kdown", k)))
    monkeypatch.setattr(mouse.pyautogui, "keyUp", lambda k: events.append(("kup", k)))

    res = mouse.select_box(100, 200, 50, 80, modifiers=["ctrl"])
    assert res["selected_box"] == {
        "left": 50,
        "top": 80,
        "right": 100,
        "bottom": 200,
        "width": 50,
        "height": 120,
    }
    assert res["modifiers"] == ["ctrl"]
    assert events == [
        ("move", 100, 200),
        ("kdown", "ctrl"),
        ("down", "left"),
        ("move", 50, 80),
        ("up", "left"),
        ("kup", "ctrl"),
    ]


def test_mouse_scroll_horizontal(monkeypatch):
    called: list[tuple] = []
    monkeypatch.setattr(mouse.pyautogui, "hscroll", lambda amt: called.append(("h", amt)))
    monkeypatch.setattr(mouse.pyautogui, "scroll", lambda amt: called.append(("v", amt)))
    monkeypatch.setattr(mouse.pyautogui, "position", lambda: (10, 20))

    res = mouse.scroll(-5, direction="horizontal")
    assert res["direction"] == "horizontal"
    assert called == [("h", -5)]

    with pytest.raises(ValueError, match="vertical"):
        mouse.scroll(3, direction="diagonal")


def test_mouse_triple_click_and_down_up(monkeypatch):
    calls: list[tuple] = []
    monkeypatch.setattr(mouse.pyautogui, "moveTo", lambda x, y, duration=0: calls.append(("move", x, y)))
    monkeypatch.setattr(mouse.pyautogui, "click", lambda **kw: calls.append(("click", kw["clicks"], kw["button"])))
    monkeypatch.setattr(mouse.pyautogui, "mouseDown", lambda button="left": calls.append(("down", button)))
    monkeypatch.setattr(mouse.pyautogui, "mouseUp", lambda button="left": calls.append(("up", button)))
    monkeypatch.setattr(mouse.pyautogui, "position", lambda: (30, 40))

    r1 = mouse.mouse_triple_click(30, 40)
    assert r1["clicks"] == 3
    r2 = mouse.mouse_down("right", 30, 40)
    assert r2["down"] == "right"
    r3 = mouse.mouse_up("right")
    assert r3["up"] == "right"


def test_keyboard_hold_and_release(monkeypatch):
    events: list[tuple] = []
    monkeypatch.setattr(keyboard.pyautogui, "keyDown", lambda k: events.append(("down", k)))
    monkeypatch.setattr(keyboard.pyautogui, "keyUp", lambda k: events.append(("up", k)))
    monkeypatch.setattr(keyboard.time, "sleep", lambda s: events.append(("sleep", s)))

    assert keyboard.key_down("shift") == {"down": "shift"}
    assert keyboard.key_up("shift") == {"up": "shift"}
    res = keyboard.press_and_hold("space", duration=0.25)
    assert res == {"key": "space", "held_seconds": 0.25}
    assert events == [
        ("down", "shift"),
        ("up", "shift"),
        ("down", "space"),
        ("sleep", 0.25),
        ("up", "space"),
    ]


def test_snap_window(monkeypatch):
    class FakeWin:
        title = "Editor"
        left = 0
        top = 0
        width = 800
        height = 600
        isActive = True

        def restore(self):
            pass

        def moveTo(self, x, y):
            self.left, self.top = x, y

        def resizeTo(self, w, h):
            self.width, self.height = w, h

    fake = FakeWin()
    monkeypatch.setattr(windows, "_find_window", lambda title: fake)
    monkeypatch.setattr(windows, "_work_area", lambda: (0, 0, 1920, 1040))

    res = windows.snap_window("Editor", "right")
    assert res["snapped"] == "right"
    assert (fake.left, fake.top, fake.width, fake.height) == (960, 0, 960, 1040)

    with pytest.raises(ValueError, match="snap position"):
        windows.snap_window("Editor", "center")


def test_uia_find_and_click(monkeypatch):
    sample = {
        "window": "MyApp",
        "count": 1,
        "elements": [
            {
                "name": "Save",
                "control_type": "Button",
                "automation_id": "btnSave",
                "left": 100,
                "top": 200,
                "width": 80,
                "height": 30,
                "x": 140,
                "y": 215,
                "enabled": True,
            }
        ],
    }
    monkeypatch.setattr(uia, "_run_uia", lambda **kw: sample)
    clicked: list[tuple] = []
    monkeypatch.setattr(
        uia.mouse,
        "mouse_click",
        lambda **kw: clicked.append(kw) or {"clicked": kw.get("button", "left"), "clicks": kw.get("clicks", 1), "at": [kw["x"], kw["y"]]},
    )

    res = uia.ui_click("Save", window_title="MyApp")
    assert res["window"] == "MyApp"
    assert res["at"] == [140, 215]
    assert clicked[0]["x"] == 140 and clicked[0]["y"] == 215


def test_new_tools_registered():
    expected = {
        "select_box",
        "mouse_triple_click",
        "mouse_down",
        "mouse_up",
        "key_down",
        "key_up",
        "press_and_hold",
        "minimize_window",
        "maximize_window",
        "restore_window",
        "snap_window",
        "ui_tree",
        "ui_find",
        "ui_click",
        "ui_set_value",
    }
    assert expected.issubset(tools.TOOLS.keys())
