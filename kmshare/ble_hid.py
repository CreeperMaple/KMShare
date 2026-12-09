"""Windows as a Bluetooth LE HID (HOGP) keyboard + mouse, on its own asyncio thread.

Implements the Switcher's Sink interface; every Sink method is safe to call from any thread.
"""
import asyncio
import ctypes
import logging
import threading
import time
import uuid
from typing import Callable, Optional

from winrt.windows.devices.bluetooth import BluetoothError, BluetoothLEDevice
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattCharacteristicProperties as Props,
    GattCommunicationStatus,
    GattLocalCharacteristicParameters,
    GattLocalDescriptorParameters,
    GattProtectionLevel,
    GattServiceProvider,
    GattServiceProviderAdvertisingParameters,
    GattWriteOption,
)
from winrt.windows.storage.streams import DataWriter

from . import hid_reports as hr
from . import keymap

log = logging.getLogger(__name__)

RADIO_OFF, ADVERTISING, CONNECTED, ERROR = "radio_off", "advertising", "connected", "error"
WHEEL_DELTA = 120
DEFAULT_INTERVAL = 0.015                 # iPad's usual HID connection interval (measured)
MIN_INTERVAL, MAX_INTERVAL = 0.0075, 0.05
MAX_REPORTS_PER_TICK = 3                 # 3 x 127 px per tick before carrying over
ENC = GattProtectionLevel.ENCRYPTION_REQUIRED


def ble_uuid(short: int) -> uuid.UUID:
    return uuid.UUID(f"0000{short:04x}-0000-1000-8000-00805f9b34fb")


def _buf(data: bytes):
    w = DataWriter()
    w.write_bytes(data)
    return w.detach_buffer()


class _BleError(Exception):
    def __init__(self, what, err):
        super().__init__(f"{what}: {BluetoothError(err).name}")
        self.err = err


class BleHid:
    def __init__(self, on_status: Optional[Callable[[str], None]] = None,
                 on_device: Optional[Callable[[str], None]] = None):
        self._on_status = on_status
        self._on_device = on_device     # called with the connected device's name
        self.device_name = ""
        self.status = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._queue: Optional[asyncio.Queue] = None
        self._thread: Optional[threading.Thread] = None
        self._started = threading.Event()
        self._providers = []
        self._kb = self._mouse = None
        # report state, owned by the BLE thread
        self._mods = 0
        self._keys: list = []
        self._buttons = 0
        # Motion is accumulated and sent at most once per BLE connection interval.
        # notify_value_async completes as soon as Windows has *queued* the packet, so
        # sending faster than the link builds a backlog and the iPad pointer lags.
        self.interval = DEFAULT_INTERVAL
        self.notify_failures = 0
        # The pacing clock is a separate thread: asyncio's clock on Python 3.10/Windows is
        # GetTickCount64 (15.6 ms resolution), as coarse as the interval itself.
        self._pend = [0, 0, 0, 0]          # dx, dy, wheel, pan (raw units)
        self._ticker: Optional[threading.Thread] = None
        self._ticker_stop = threading.Event()

    # ---- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="ble-hid", daemon=True)
        self._thread.start()
        self._started.wait(5)

    def stop(self) -> None:
        if not self._loop:
            return
        self._stop_ticker()
        fut = asyncio.run_coroutine_threadsafe(self._shutdown(), self._loop)
        try:
            fut.result(3)
        except Exception:
            log.exception("BLE shutdown")
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(3)

    def _init_runtime(self) -> None:
        """Create loop-bound objects; must run on the BLE event loop."""
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self._boot())
        loop.run_forever()

    async def _boot(self) -> None:
        self._init_runtime()
        self._started.set()
        asyncio.get_running_loop().create_task(self._main())

    async def _main(self) -> None:
        while True:
            try:
                await self._setup()
                break
            except _BleError as e:
                self._providers.clear()
                if e.err == BluetoothError.RADIO_NOT_AVAILABLE:
                    self._set_status(RADIO_OFF)
                else:
                    log.error("BLE setup failed: %s", e)
                    self._set_status(ERROR)
                await asyncio.sleep(3)
        self._set_status(ADVERTISING)
        self._start_ticker()
        await self._sender()

    async def _shutdown(self) -> None:
        for p in self._providers:
            try:
                p.stop_advertising()
            except Exception:
                pass

    def _set_status(self, status: str) -> None:
        if status != self.status:
            self.status = status
            log.info("BLE status: %s", status)
            if self._on_status:
                self._on_status(status)

    # ---- GATT setup ---------------------------------------------------------
    async def _char(self, service, short, props, static=None, secure=True):
        p = GattLocalCharacteristicParameters()
        p.characteristic_properties = props
        if static is not None:
            p.static_value = _buf(static)
        if secure:
            p.read_protection_level = ENC
            p.write_protection_level = ENC
        r = await service.create_characteristic_async(ble_uuid(short), p)
        if r.error != BluetoothError.SUCCESS:
            raise _BleError(f"characteristic {short:04x}", r.error)
        return r.characteristic

    async def _report_ref(self, char, report_id, report_type):
        d = GattLocalDescriptorParameters()
        d.static_value = _buf(bytes([report_id, report_type]))
        d.read_protection_level = ENC
        r = await char.create_descriptor_async(ble_uuid(0x2908), d)
        if r.error != BluetoothError.SUCCESS:
            raise _BleError("report reference", r.error)

    async def _provider(self, short):
        r = await GattServiceProvider.create_async(ble_uuid(short))
        if r.error != BluetoothError.SUCCESS:
            raise _BleError(f"service {short:04x}", r.error)
        return r.service_provider

    async def _setup(self) -> None:
        hid = await self._provider(0x1812)       # first: fails fast when the radio is off
        providers = [hid]
        try:  # optional; iOS is happier with it but HID works without
            battery = await self._provider(0x180F)
            await self._char(battery.service, 0x2A19, Props.READ | Props.NOTIFY,
                             static=bytes([100]), secure=False)
            providers.append(battery)
        except _BleError as e:
            log.warning("battery service skipped: %s", e)

        s = hid.service
        await self._char(s, 0x2A4A, Props.READ, static=bytes([0x11, 0x01, 0x00, 0x02]))
        await self._char(s, 0x2A4B, Props.READ, static=hr.REPORT_MAP)
        cp = await self._char(s, 0x2A4C, Props.WRITE_WITHOUT_RESPONSE)
        cp.add_write_requested(self._ack_write)
        pm = await self._char(s, 0x2A4E, Props.READ | Props.WRITE_WITHOUT_RESPONSE, static=bytes([1]))
        pm.add_write_requested(self._ack_write)

        self._kb = await self._char(s, 0x2A4D, Props.READ | Props.NOTIFY,
                                    static=hr.KEYBOARD_RELEASED)
        await self._report_ref(self._kb, hr.KEYBOARD_REPORT_ID, 1)
        led = await self._char(s, 0x2A4D, Props.READ | Props.WRITE | Props.WRITE_WITHOUT_RESPONSE,
                               static=bytes(1))
        await self._report_ref(led, hr.KEYBOARD_REPORT_ID, 2)
        led.add_write_requested(self._ack_write)
        self._mouse = await self._char(s, 0x2A4D, Props.READ | Props.NOTIFY,
                                       static=hr.MOUSE_RELEASED)
        await self._report_ref(self._mouse, hr.MOUSE_REPORT_ID, 1)
        for c in (self._kb, self._mouse):
            c.add_subscribed_clients_changed(self._subscriptions_changed)

        self._providers = providers
        adv = GattServiceProviderAdvertisingParameters()
        adv.is_connectable = True
        adv.is_discoverable = True
        for p in self._providers:
            p.start_advertising_with_parameters(adv)

    def _ack_write(self, sender, args):
        deferral = args.get_deferral()

        async def work():
            try:
                req = await args.get_request_async()
                if req is not None and req.option == GattWriteOption.WRITE_WITH_RESPONSE:
                    req.respond()
            except Exception:
                log.exception("write request")
            finally:
                deferral.complete()

        asyncio.run_coroutine_threadsafe(work(), self._loop)

    def _subscriptions_changed(self, sender, args):
        clients = list(self._kb.subscribed_clients) or list(self._mouse.subscribed_clients)
        self._loop.call_soon_threadsafe(self._set_status, CONNECTED if clients else ADVERTISING)
        if clients:
            asyncio.run_coroutine_threadsafe(self._on_client(clients[0]), self._loop)

    async def _on_client(self, client) -> None:
        """Learn who connected: their name (for the UI) and the connection interval."""
        try:
            dev = await BluetoothLEDevice.from_id_async(client.session.device_id.id)
        except Exception as e:
            log.info("could not look up the connected device (%s)", e)
            return
        name = (dev.name or "").strip()
        if name and name != self.device_name:
            self.device_name = name
            log.info("connected device: %s", name)
            if self._on_device:
                self._on_device(name)
        self._update_interval(dev)

    def _update_interval(self, dev) -> None:
        """Pace motion to the real connection interval (Windows 11 API; else keep default)."""
        try:
            ms = dev.get_connection_parameters().connection_interval * 1.25
            self.interval = min(MAX_INTERVAL, max(MIN_INTERVAL, ms / 1000))
            log.info("connection interval %.2f ms -> motion every %.1f ms", ms, self.interval * 1000)
        except Exception as e:
            log.info("connection interval unavailable (%s); using %.1f ms", e, self.interval * 1000)

    # ---- Sink interface (any thread) ---------------------------------------
    def _post(self, *event) -> None:
        if self._loop:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, event)

    def key(self, vk, down, extended):
        self._post("key", vk, down, extended)

    def move(self, dx, dy):
        self._post("move", dx, dy)

    def button(self, mask, down):
        self._post("button", mask, down)

    def wheel(self, vertical, horizontal):
        self._post("wheel", vertical, horizontal)

    def release_all(self):
        self._post("release",)

    # ---- pacing (ticker thread) --------------------------------------------
    def _tick(self) -> None:
        self._post("tick",)

    def _start_ticker(self) -> None:
        self._ticker_stop.clear()
        self._ticker = threading.Thread(target=self._tick_loop, name="ble-ticker", daemon=True)
        self._ticker.start()

    def _stop_ticker(self) -> None:
        self._ticker_stop.set()
        if self._ticker:
            self._ticker.join(1)

    def _tick_loop(self) -> None:
        winmm = ctypes.windll.winmm
        winmm.timeBeginPeriod(1)               # 1 ms sleep granularity
        try:
            deadline = time.perf_counter()
            while not self._ticker_stop.is_set():
                deadline += self.interval
                wait = deadline - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                else:
                    deadline = time.perf_counter()   # fell behind: don't burst to catch up
                self._tick()
        finally:
            winmm.timeEndPeriod(1)

    # ---- sending (BLE thread) ----------------------------------------------
    async def _notify(self, char, data: bytes) -> None:
        if self.status != CONNECTED:
            return
        try:
            results = await char.notify_value_async(_buf(data))
        except Exception:
            log.exception("notify failed")
            return
        for r in results or ():
            if r.status != GattCommunicationStatus.SUCCESS:
                self.notify_failures += 1
                if self.notify_failures in (1, 10, 100, 1000):
                    log.warning("notify not delivered: %s (%d failures so far)",
                                GattCommunicationStatus(r.status).name, self.notify_failures)

    async def _sender(self) -> None:
        """Keys and buttons go out immediately; motion accumulates until the next tick."""
        while True:
            ev = await self._queue.get()
            kind = ev[0]
            if kind == "move" or kind == "wheel":
                self._pend[0 if kind == "move" else 2] += ev[1]
                self._pend[1 if kind == "move" else 3] += ev[2]
            elif kind == "tick":
                await self._send_motion()
            elif kind == "key":
                await self._key(*ev[1:])
            elif kind == "button":
                await self._send_motion(limit=None)    # keep motion/click order
                self._buttons = self._buttons | ev[1] if ev[2] else self._buttons & ~ev[1]
                await self._notify(self._mouse, hr.mouse_report(self._buttons))
            elif kind == "release":
                self._mods, self._keys, self._buttons = 0, [], 0
                self._pend = [0, 0, 0, 0]
                await self._notify(self._kb, hr.KEYBOARD_RELEASED)
                await self._notify(self._mouse, hr.MOUSE_RELEASED)

    async def _send_motion(self, limit=MAX_REPORTS_PER_TICK) -> None:
        dx, dy, wv, wh = self._pend
        nv, nh = int(wv / WHEEL_DELTA), int(wh / WHEEL_DELTA)   # whole notches only
        steps = hr.split_motion(dx, dy)
        if limit is not None:
            steps = steps[:limit]
        sx_total = sum(s[0] for s in steps)
        sy_total = sum(s[1] for s in steps)
        self._pend = [dx - sx_total, dy - sy_total, wv - nv * WHEEL_DELTA, wh - nh * WHEEL_DELTA]
        if nv or nh:
            steps = steps or [(0, 0)]
            steps[-1] = (*steps[-1], nv, nh)
        if not steps:
            return
        for step in steps:
            await self._notify(self._mouse, hr.mouse_report(self._buttons, *step))

    async def _key(self, vk, down, extended) -> None:
        bit = keymap.modifier_bit(vk)
        if bit:
            self._mods = self._mods | bit if down else self._mods & ~bit
        else:
            usage = keymap.hid_usage(vk, extended)
            if not usage:
                return
            if down and usage not in self._keys:
                if len(self._keys) >= hr.MAX_KEYS:
                    return
                self._keys.append(usage)
            elif not down and usage in self._keys:
                self._keys.remove(usage)
            elif down:
                return                          # auto-repeat: iPad repeats on its own
        await self._notify(self._kb, hr.keyboard_report(self._mods, self._keys))
