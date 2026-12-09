import asyncio

from kmshare import ble_hid


def make_hid(interval=0.02):
    hid = ble_hid.BleHid()
    hid.status = ble_hid.CONNECTED
    hid._kb, hid._mouse = "kb", "mouse"
    hid.interval = interval
    sent = []

    async def fake_notify(char, data):
        sent.append((char, bytes(data)))

    hid._notify = fake_notify
    return hid, sent


def run(coro):
    asyncio.run(coro)


def test_keys_build_reports_and_ignore_autorepeat():
    hid, sent = make_hid()

    async def go():
        await hid._key(0xA0, True, False)      # LShift
        await hid._key(0x41, True, False)      # A
        await hid._key(0x41, True, False)      # auto-repeat -> nothing
        await hid._key(0x41, False, False)
        await hid._key(0xA0, False, False)
        await hid._key(0xFF, True, False)      # unknown key -> nothing
    run(go())
    assert sent == [
        ("kb", bytes([0x02, 0, 0, 0, 0, 0, 0, 0])),
        ("kb", bytes([0x02, 0, 0x04, 0, 0, 0, 0, 0])),
        ("kb", bytes([0x02, 0, 0, 0, 0, 0, 0, 0])),
        ("kb", bytes(8)),
    ]


def test_wheel_accumulates_partial_notches():
    hid, sent = make_hid()

    async def go():
        hid._pend = [0, 0, 60, 0]               # half a notch: nothing yet
        await hid._send_motion()
        hid._pend[2] += 60                      # completes one notch up
        await hid._send_motion()
        hid._pend = [0, 0, -240, 120]
        await hid._send_motion()
    run(go())
    assert sent == [
        ("mouse", bytes([0, 0, 0, 1, 0])),
        ("mouse", bytes([0, 0, 0, 0xFE, 1])),
    ]


def test_large_motion_is_split_and_capped_per_tick():
    hid, sent = make_hid()
    hid._pend = [500, 0, 0, 0]
    run(hid._send_motion())
    assert [r[1][1] for r in sent] == [127, 127, 127]
    assert hid._pend[0] == 500 - 381            # rest waits for the next tick


def test_nothing_sent_when_not_connected():
    hid, sent = make_hid()
    hid.status = ble_hid.ADVERTISING
    hid._notify = ble_hid.BleHid._notify.__get__(hid)
    run(hid._key(0x41, True, False))
    assert sent == []


def _drive(hid, script):
    """Run the sender loop while `script` posts events; ticks are posted explicitly."""
    async def go():
        hid._init_runtime()
        task = asyncio.create_task(hid._sender())
        await script()
        await asyncio.sleep(0.02)
        task.cancel()
    run(go())


def test_motion_only_goes_out_on_ticks():
    """A 1000 Hz mouse must not produce more reports than the BLE link can carry,
    otherwise Windows queues them and the iPad pointer lags behind (keeps moving)."""
    hid, sent = make_hid()

    async def script():
        for i in range(100):
            hid.move(1, 0)
            if i % 25 == 24:
                hid._tick()                     # 4 link intervals during the burst
            await asyncio.sleep(0)
    _drive(hid, script)
    motion = [r for r in sent if r[0] == "mouse"]
    assert len(motion) == 4
    assert sum(r[1][1] for r in motion) == 100  # nothing lost


def test_button_flushes_pending_motion_first():
    hid, sent = make_hid()

    async def script():
        hid.move(5, 0)
        hid.button(1, True)
    _drive(hid, script)
    assert [r[1] for r in sent] == [bytes([0, 5, 0, 0, 0]), bytes([1, 0, 0, 0, 0])]


def test_ticker_thread_keeps_the_interval():
    import time
    hid, _ = make_hid(interval=0.015)
    ticks = []
    hid._tick = lambda: ticks.append(time.perf_counter())
    hid._start_ticker()
    time.sleep(0.5)
    hid._stop_ticker()
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    assert 25 <= len(ticks) <= 40               # ~33 expected in 0.5 s
    assert sum(gaps) / len(gaps) < 0.02
