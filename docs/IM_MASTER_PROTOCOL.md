# iM.Master protocol notes

## Summary

This app does not use a normal BLE GATT connection for this robot family.
It uses:

- BLE advertising to send commands
- BLE scanning to receive a short discovery response from the robot

Relevant classes in the APK:

- `com.tyb.smartcontrol.ble.BleHandler`
- `com.tyb.smartcontrol.ble.BleToolHandler`
- `com.tyb.smartcontrol.ble.BluetoothServiceHandler`
- `com.tyb.smartcontrol.BaseActivity`

## Discovery flow

1. The app generates a local controller id on 3 bytes and stores it.
2. It starts BLE scanning.
3. It advertises a search frame.
4. It listens for manufacturer data with manufacturer id `0xF1FF`.
5. A valid robot response has:
   - 14 bytes of manufacturer data
   - byte `12 == 0xD2`
   - byte `13 == requested search type`
6. The robot id is extracted from response bytes `3..5`.

Search payload observed on the air:

```text
manufacturer_id = controller_id[0..1] as little-endian 16-bit value
payload =
controller_id[2]
00 00 00 00 00 00 00 00 00 00 00
E1
search_type[1]
```

## Command transport

Outgoing BLE advertising uses:

- `Type = peripheral` equivalent on Android (`setConnectable(true)`)
- manufacturer id derived from controller id:
  - `manufacturer_id = (controller_id[1] << 8) | controller_id[0]`
- payload stored as manufacturer data bytes

The app keeps re-advertising the same payload in a loop.

## 992 direction codes

For the common `992` control path used by the car activities, the app calls
`make991move(move, steer)` and then appends the resulting 4 control bits.

With the default flags `changeL = false` and `changeR = false`, the relevant
values are:

```text
stop        -> 0000
forward     -> 0010
backward    -> 0001
left        -> 1010
right       -> 0110
turn_left   -> 1000
turn_right  -> 0100
```

The app can flip these mappings per model with `changeL` and `changeR`.

## Forward command

For this robot and `control_type = 99`, the commands observed on the air from
the Android app are:

```text
stop      -> C0
forward   -> CA
backward  -> C5
left      -> C9
right     -> C6
```

The final payload built by the app is:

```text
controller_id[2]
robot_id[3]
00 00
apwd[1]
pwd(cmd)[1]
light[1]
00
pwd(cmd)[1]
pwd(crc)[1]
C3
control_type[1]
```

In this APK build:

- `apwd` is effectively `0x00`
- default `light` is `0x00`

So a default forward payload becomes:

```text
controller_id[2] robot_id[3] 00 00 00 CA 00 00 CA 04 C3 control_type
```

## Files in this repo

- `im_master_robot.py`: minimal Kubuntu/BlueZ script for discovery + forward
- `dex_introspect.py`: helper used to inspect selected DEX classes/methods
