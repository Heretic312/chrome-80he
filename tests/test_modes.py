from unittest.mock import Mock

import pytest

from chrome80he.effects import MODES, load_mode
from chrome80he.live_test import SingleRunOutput
from chrome80he.renderer import Layout


@pytest.mark.parametrize("name", MODES)
def test_mode_mask_motion_and_repeatability(name):
    layout = Layout.verified()
    profile, effect = load_mode(name, layout, 80)
    _, repeat = load_mode(name, layout, 80)
    assert profile.fps == 30
    frames = [effect(t) for t in (0, 0.1, 0.75, 2, 8)]
    assert frames[2] == repeat(0.75)
    assert all(f.keys() == layout.labels.keys() for f in frames)
    assert all(type(v) is int and 0 <= v <= 255 for f in frames for rgb in f.values() for v in rgb)
    assert all(f != frames[0] for f in frames[1:])


def test_session_flush_and_unmapped_guard(monkeypatch):
    monkeypatch.setattr("chrome80he.live_test.cs2_active", lambda: False)
    sdk = Mock()
    out = SingleRunOutput(sdk, Layout.verified())
    out.connect()
    out.write({(3, 14): (0, 204, 52)})
    sdk.wooting_rgb_array_auto_update.assert_called_once_with(False)
    sdk.wooting_rgb_array_set_single.assert_called_once_with(3, 14, 0, 204, 52)
    sdk.wooting_rgb_array_update_keyboard.assert_called_once_with()
    with pytest.raises(ValueError):
        out.write({(3, 16): (0, 204, 52)})
    assert sdk.wooting_rgb_array_update_keyboard.call_count == 1


def test_cs2_stops_before_frame(monkeypatch):
    monkeypatch.setattr("chrome80he.live_test.cs2_active", lambda: True)
    sdk = Mock()
    with pytest.raises(RuntimeError, match="CS2"):
        SingleRunOutput(sdk, Layout.verified()).write({(0, 0): (0, 51, 0)})
    sdk.wooting_rgb_array_set_single.assert_not_called()
