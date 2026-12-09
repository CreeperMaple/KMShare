"""Prototype: make this Windows PC act as a BLE (HOGP) keyboard + mouse for an iPad.

Run it, then on the iPad: Settings > Bluetooth, and pair with this PC's name.
Once the iPad subscribes, the demo moves the pointer in a square and types "hello ".
Ctrl+C to stop.
"""
import asyncio
import uuid

from winrt.windows.devices.bluetooth import BluetoothAdapter, BluetoothError
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattCharacteristicProperties as Props,
    GattLocalCharacteristicParameters,
    GattLocalDescriptorParameters,
    GattProtectionLevel,
    GattServiceProvider,
    GattServiceProviderAdvertisingParameters,
    GattWriteOption,
)
from winrt.windows.storage.streams import DataWriter


def ble_uuid(short: int) -> uuid.UUID:
    return uuid.UUID(f"0000{short:04x}-0000-1000-8000-00805f9b34fb")


def buf(data: bytes):
    w = DataWriter()
    w.write_bytes(data)
    return w.detach_buffer()


# Report ID 1: keyboard (8 bytes in, 1 byte LED out); Report ID 2: mouse (buttons, x, y, wheel)
REPORT_MAP = bytes.fromhex(
    # keyboard
    "05010906a101"
    "8501"
    "050719e029e715002501750195088102"
    "950175088101"
    "95057501050819012905910295017503 9101"
    "950675081500256505071900296581 00"
    "c0"
    # mouse
    "05010902a101"
    "8502"
    "0901a100"
    "05091901290315002501950375018102"
    "950175058101"
    "0501093009310938 1581257f 750895038106"
    "c0c0".replace(" ", "")
    .replace(" ", "")
)

ENC = GattProtectionLevel.ENCRYPTION_REQUIRED

# HID usage codes for the demo text
KEYS = {c: 0x04 + i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")}
KEYS[" "] = 0x2C


class HidPeripheral:
    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.ready = asyncio.Event()
        self.kb_char = None
        self.mouse_char = None
        self.providers = []

    async def _char(self, service, short, props, static=None, read_enc=True, write_enc=True):
        p = GattLocalCharacteristicParameters()
        p.characteristic_properties = props
        if static is not None:
            p.static_value = buf(static)
        if read_enc:
            p.read_protection_level = ENC
        if write_enc:
            p.write_protection_level = ENC
        r = await service.create_characteristic_async(ble_uuid(short), p)
        if r.error != BluetoothError.SUCCESS:
            raise RuntimeError(f"characteristic {short:04x}: {BluetoothError(r.error).name}")
        return r.characteristic

    async def _report_ref(self, char, report_id, report_type):
        d = GattLocalDescriptorParameters()
        d.static_value = buf(bytes([report_id, report_type]))
        d.read_protection_level = ENC
        r = await char.create_descriptor_async(ble_uuid(0x2908), d)
        if r.error != BluetoothError.SUCCESS:
            raise RuntimeError(f"report ref: {BluetoothError(r.error).name}")

    def _on_write(self, name):
        def handler(sender, args):
            deferral = args.get_deferral()

            async def work():
                try:
                    req = await args.get_request_async()
                    print(f"[write] {name}")
                    if req.option == GattWriteOption.WRITE_WITH_RESPONSE:
                        req.respond()
                finally:
                    deferral.complete()

            asyncio.run_coroutine_threadsafe(work(), self.loop)
        return handler

    def _on_subscribers(self, name):
        def handler(sender, args):
            n = len(sender.subscribed_clients)
            print(f"[subscribe] {name}: {n} client(s)")
            if self.kb_char and self.mouse_char and \
               len(self.kb_char.subscribed_clients) and len(self.mouse_char.subscribed_clients):
                self.loop.call_soon_threadsafe(self.ready.set)
        return handler

    async def setup(self):
        # Battery service (iOS likes to see it on HID accessories)
        r = await GattServiceProvider.create_async(ble_uuid(0x180F))
        if r.error == BluetoothError.SUCCESS:
            await self._char(r.service_provider.service, 0x2A19, Props.READ | Props.NOTIFY,
                             static=bytes([100]), read_enc=False, write_enc=False)
            self.providers.append(r.service_provider)
        else:
            print(f"battery service skipped: {BluetoothError(r.error).name}")

        r = await GattServiceProvider.create_async(ble_uuid(0x1812))
        if r.error != BluetoothError.SUCCESS:
            raise RuntimeError(f"HID service: {BluetoothError(r.error).name}")
        hid = r.service_provider
        s = hid.service

        await self._char(s, 0x2A4A, Props.READ, static=bytes([0x11, 0x01, 0x00, 0x02]))  # HID Info
        await self._char(s, 0x2A4B, Props.READ, static=REPORT_MAP)                        # Report Map
        cp = await self._char(s, 0x2A4C, Props.WRITE_WITHOUT_RESPONSE)                     # Control Point
        cp.add_write_requested(self._on_write("control point"))
        pm = await self._char(s, 0x2A4E, Props.READ | Props.WRITE_WITHOUT_RESPONSE,
                              static=bytes([0x01]))                                         # Protocol Mode
        pm.add_write_requested(self._on_write("protocol mode"))

        self.kb_char = await self._char(s, 0x2A4D, Props.READ | Props.NOTIFY, static=bytes(8))
        await self._report_ref(self.kb_char, 1, 1)
        self.kb_char.add_subscribed_clients_changed(self._on_subscribers("keyboard"))

        led = await self._char(s, 0x2A4D, Props.READ | Props.WRITE | Props.WRITE_WITHOUT_RESPONSE,
                               static=bytes(1))
        await self._report_ref(led, 1, 2)
        led.add_write_requested(self._on_write("keyboard LED"))

        self.mouse_char = await self._char(s, 0x2A4D, Props.READ | Props.NOTIFY, static=bytes(4))
        await self._report_ref(self.mouse_char, 2, 1)
        self.mouse_char.add_subscribed_clients_changed(self._on_subscribers("mouse"))

        self.providers.append(hid)

        adv = GattServiceProviderAdvertisingParameters()
        adv.is_connectable = True
        adv.is_discoverable = True
        for p in self.providers:
            p.start_advertising_with_parameters(adv)
        await asyncio.sleep(1)
        print(f"Advertising HID, status={hid.advertisement_status} (2 = started)")

    async def key(self, usage, modifiers=0):
        await self.kb_char.notify_value_async(buf(bytes([modifiers, 0, usage, 0, 0, 0, 0, 0])))
        await asyncio.sleep(0.02)
        await self.kb_char.notify_value_async(buf(bytes(8)))
        await asyncio.sleep(0.02)

    async def mouse(self, dx=0, dy=0, buttons=0, wheel=0):
        b = bytes([buttons, dx & 0xFF, dy & 0xFF, wheel & 0xFF])
        await self.mouse_char.notify_value_async(buf(b))


async def main():
    adapter = await BluetoothAdapter.get_default_async()
    print(f"peripheral role supported={adapter.is_peripheral_role_supported}")
    hid = HidPeripheral()
    await hid.setup()
    print("Now pair from the iPad: Settings > Bluetooth. Waiting for subscriptions...")
    await hid.ready.wait()
    print("iPad subscribed! Running demo every 5 s (Ctrl+C to stop).")
    while True:
        for dx, dy in [(10, 0), (0, 10), (-10, 0), (0, -10)]:
            for _ in range(20):
                await hid.mouse(dx, dy)
                await asyncio.sleep(0.01)
        for c in "hello ":
            await hid.key(KEYS[c])
        await asyncio.sleep(5)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
