import asyncio
from contextlib import contextmanager
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from chrome80he.control import Controller
from chrome80he.gamewatch import Games, scan_games
from chrome80he.renderer import MockBackend
from chrome80he.telemetry import Metrics, Telemetry, nvidia_usage
from chrome80he.tui import LightingApp


def process(root, pid, name, args, env=()):
    base = root / str(pid)
    base.mkdir()
    (base / "comm").write_text(name)
    (base / "cmdline").write_bytes(b"\0".join(x.encode() for x in args))
    (base / "environ").write_bytes(b"\0".join(x.encode() for x in env))


@pytest.mark.parametrize(("name", "args", "env", "expected"), [
    ("cs2", ["/steam/cs2"], [], Games((), True)),
    ("wine64", ["wine64", r"C:\Games\cs2.exe"], [], Games((), True)),
    ("python3", ["python3", "proton", "waitforexitandrun"], ["SteamAppId=730"], Games(("730",), True)),
    ("othergame", ["game"], ["SteamGameId=42", "SteamAppId=42"], Games(("42",))),
    ("editor", ["editor", "cs2.exe"], ["SteamAppId=0"], Games()),
])
def test_process_metadata(tmp_path, name, args, env, expected):
    process(tmp_path, 123, name, args, env)
    (tmp_path / "456").mkdir()  # process vanished mid-scan
    assert scan_games(tmp_path) == expected
    assert scan_games(tmp_path, uid=os.getuid()+1) == Games()


class OutputProbe:
    def __init__(self):
        self.events = []
        self.available = True

    @contextmanager
    def open(self, layout):
        self.events.append("discover")
        if not self.available:
            raise ConnectionError("unplugged")
        target = MockBackend(layout)
        original = target.write

        def write(frame):
            original(frame)
            self.events.append(("flush", len(frame)))

        target.write = write
        try:
            yield target
        finally:
            assert not target.connected
            self.events.append("release")


def test_ownership_lifecycle():
    clock = [0]
    probe = OutputProbe()
    c = Controller(probe.open, lambda: clock[0])
    c.tick()
    c.observe(Games(("730",), True), 0)
    c.tick()
    assert probe.events == []
    c.observe(Games(("123",)), 0)
    c.tick()
    assert probe.events == ["discover", ("flush", 88)]
    c.observe(Games(cs2=True), 0)
    assert probe.events[-1] == "release" and not c.frame
    before = list(probe.events)
    probe.available = False
    for clock[0] in (1, 2, 3, 5):
        c.observe(Games(cs2=True), clock[0])
        c.tick()
    assert probe.events == before
    c.observe(Games(), clock[0])
    c.tick()
    assert c.status.startswith("Output unavailable")
    attempts = list(probe.events)
    c.tick()
    assert probe.events == attempts
    clock[0] += 1
    probe.available = True
    c.tick()
    assert probe.events[-2:] == ["discover", ("flush", 88)]
    clock[0] += 4
    c.tick()
    assert probe.events[-1] == "release" and "Waiting" in c.status
    c.observe(None, clock[0])
    c.tick()
    assert c.stack is None


def test_failed_reset_blocks_reacquisition():
    @contextmanager
    def bad_reset(layout):
        yield MockBackend(layout)
        raise RuntimeError("reset failed")
    c = Controller(bad_reset)
    c.observe(Games(), c.clock())
    c.tick()
    c.observe(Games(cs2=True), c.clock())
    c.observe(Games(), c.clock())
    c.tick()
    assert c.stack is None and "reset failed" in c.status


def test_rates_warmup_reset_and_missing_providers(monkeypatch):
    import chrome80he.telemetry as t
    monkeypatch.setattr(t, "nvidia_usage", lambda: None)
    times = iter([1, 3, 5, 7])
    monkeypatch.setattr(t, "time", SimpleNamespace(monotonic=lambda: next(times)))
    net = iter([(10, 5), (30, 45), (2, 0), (22, 20)])
    def counters(nowrap):
        rx, tx = next(net)
        return SimpleNamespace(bytes_recv=rx, bytes_sent=tx)
    monkeypatch.setattr(t.psutil, "net_io_counters", counters)
    sampler = Telemetry()
    assert sampler.sample().rx is None
    sample = sampler.sample()
    assert (sample.rx, sample.tx, sample.gpu) == (10, 20, None)
    assert sampler.sample().rx is None
    assert sampler.sample().tx == 10


@pytest.mark.parametrize("output", ["42\n", "N/A\n", "195\n"])
def test_gpu_provider(monkeypatch, output):
    run = Mock(return_value=SimpleNamespace(stdout=output))
    monkeypatch.setattr("chrome80he.telemetry.subprocess.run", run)
    assert nvidia_usage() == (42 if output.startswith("42") else None)
    assert run.call_args.kwargs["timeout"] < 1
    run.side_effect = FileNotFoundError
    assert nvidia_usage() is None


def test_textual_pilot_start_suspend_resume_and_quit():
    async def scenario():
        games = [Games(cs2=True)]
        probe = OutputProbe()
        metrics = Mock()
        metrics.sample.return_value = Metrics(9, 40, 25, 2048, 1024)
        app = LightingApp(open_output=probe.open, games_reader=lambda: games[0], telemetry=metrics)
        async def until(check):
            async with asyncio.timeout(4):
                while not check():
                    await asyncio.sleep(.03)
        async with app.run_test(size=(80, 25)) as pilot:
            await until(lambda: "CS2" in app.controller.status)
            assert not probe.events and "40%" in str(app.query_one("#host").content)
            games[0] = Games(("42",))
            await until(lambda: bool(app.controller.frame))
            await pilot.press("down", "enter")
            assert app.controller.name == "relic-malfunction"
            await pilot.press("space")
            assert app.controller.paused and not app.controller.frame
            await pilot.press("space")
            await until(lambda: bool(app.controller.frame))
            games[0] = Games(("730",), True)
            await until(lambda: "CS2" in app.controller.status)
            assert probe.events[-1] == "release" and not app.controller.frame
            games[0] = Games()
            await until(lambda: bool(app.controller.frame))
            await pilot.resize_terminal(55, 22)
            assert app.screen.has_class("narrow")
            await pilot.press("q")
        assert probe.events[-1] == "release"
    asyncio.run(scenario())


def test_native_session_adapter_with_fake_sdk(monkeypatch):
    """Exercise the hardware route while substituting every device operation."""
    import ctypes
    import chrome80he.live_test as live
    from chrome80he.sdk import UsbMeta
    from chrome80he.tui import hardware_session

    owned = []
    sdk = Mock()
    def reset():
        assert owned == [True]
        return True
    @contextmanager
    def lock():
        owned.append(True)
        try:
            yield
        finally:
            owned.pop()
    meta = UsbMeta(True, b"Wooting 80HE", 6, 17, 116, 5, True, 0, False, False)
    sdk.wooting_usb_get_device_meta.return_value = ctypes.pointer(meta)
    sdk.wooting_usb_device_count.return_value = 1
    sdk.wooting_rgb_close.side_effect = reset
    loader = Mock(return_value=sdk)
    monkeypatch.setattr(live, "_ownership", lock)
    monkeypatch.setattr(live, "_single_target", lambda root: True)
    monkeypatch.setattr(live, "load_sdk", loader)
    monkeypatch.setattr(live.os, "geteuid", lambda: 1000)
    c = Controller(hardware_session)
    c.observe(Games(cs2=True), c.clock())
    c.tick()
    loader.assert_not_called()
    c.observe(Games(), c.clock())
    c.tick()
    assert sdk.wooting_rgb_array_set_single.call_count == 88 and owned
    c.observe(Games(cs2=True), c.clock())
    sdk.wooting_rgb_close.assert_called_once_with()
    assert not owned
    calls = sdk.mock_calls.copy()
    c.tick()
    assert sdk.mock_calls == calls
    c.observe(Games(), c.clock())
    c.tick()
    assert sdk.wooting_rgb_array_set_single.call_count == 176
    c.release()
    assert sdk.wooting_rgb_close.call_count == 2 and not owned
