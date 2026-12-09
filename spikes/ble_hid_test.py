"""Feasibility test: can Windows publish a BLE HID (HOGP) service so an iPad sees it as a keyboard/mouse?"""
import asyncio
import uuid

from winrt.windows.devices.bluetooth import BluetoothAdapter, BluetoothError
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattServiceProvider,
    GattLocalCharacteristicParameters,
    GattCharacteristicProperties,
    GattProtectionLevel,
    GattServiceProviderAdvertisingParameters,
)


def ble_uuid(short: int) -> uuid.UUID:
    return uuid.UUID(f"0000{short:04x}-0000-1000-8000-00805f9b34fb")


HID_SERVICE = ble_uuid(0x1812)
REPORT_CHAR = ble_uuid(0x2A4D)
CUSTOM_SERVICE = uuid.UUID("6e400001-b5a3-f393-e0a9-e50e24dcca9e")


async def try_service(name: str, service_uuid: uuid.UUID) -> None:
    print(f"\n--- {name} ({service_uuid}) ---")
    try:
        result = await GattServiceProvider.create_async(service_uuid)
    except Exception as e:  # noqa: BLE001
        print(f"  create_async raised: {e!r}")
        return
    print(f"  create_async error: {BluetoothError(result.error).name}")
    if result.error != BluetoothError.SUCCESS:
        return
    provider = result.service_provider

    params = GattLocalCharacteristicParameters()
    params.characteristic_properties = (
        GattCharacteristicProperties.READ | GattCharacteristicProperties.NOTIFY
    )
    params.read_protection_level = GattProtectionLevel.ENCRYPTION_REQUIRED
    try:
        char_result = await provider.service.create_characteristic_async(REPORT_CHAR, params)
        print(f"  create_characteristic error: {BluetoothError(char_result.error).name}")
    except Exception as e:  # noqa: BLE001
        print(f"  create_characteristic raised: {e!r}")

    adv = GattServiceProviderAdvertisingParameters()
    adv.is_connectable = True
    adv.is_discoverable = True
    try:
        provider.start_advertising_with_parameters(adv)
        await asyncio.sleep(1.5)
        print(f"  advertisement status: {provider.advertisement_status}")
        provider.stop_advertising()
    except Exception as e:  # noqa: BLE001
        print(f"  start_advertising raised: {e!r}")


async def main() -> None:
    adapter = await BluetoothAdapter.get_default_async()
    if adapter is None:
        print("No Bluetooth adapter found")
        return
    print(f"Adapter: LE supported={adapter.is_low_energy_supported}, "
          f"peripheral role supported={adapter.is_peripheral_role_supported}")
    await try_service("Custom service (control)", CUSTOM_SERVICE)
    await try_service("HID service 0x1812", HID_SERVICE)


asyncio.run(main())
