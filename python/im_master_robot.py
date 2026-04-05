#!/usr/bin/env python3

import argparse
import asyncio
import secrets
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dbus_next import BusType, Variant
from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.errors import DBusError
from dbus_next.service import ServiceInterface, dbus_property, method


RESPONSE_MANUFACTURER_IDS = (0xF1FF, 0xFFF1)
DEFAULT_SEARCH_TYPES = (0x99, 0x98)
CONTROLLER_ID_FILE = Path(__file__).with_name(".im_master_controller_id")


def parse_hex_byte(value: str) -> int:
    return int(value.strip().lower().removeprefix("0x"), 16)


def parse_hex_bytes(value: str) -> bytes:
    chunks = [chunk for chunk in value.replace(",", " ").split() if chunk]
    return bytes(parse_hex_byte(chunk) for chunk in chunks)


def format_hex_bytes(data: bytes) -> str:
    return " ".join(f"{byte:02x}" for byte in data)


def load_or_create_controller_id(path: Path) -> bytes:
    if path.exists():
        data = parse_hex_bytes(path.read_text(encoding="utf-8").strip())
        if len(data) != 3:
            raise ValueError(f"{path} must contain exactly 3 bytes")
        return data
    data = bytes(secrets.randbelow(0xFE) + 1 for _ in range(3))
    path.write_text(format_hex_bytes(data) + "\n", encoding="utf-8")
    return data


def make_pwd_val(value: int, apwd: int = 0) -> int:
    if value < apwd:
        value += 0x100
    return (value - apwd) & 0xFF


def make_crc(bits: str, apwd: int = 0) -> int:
    ones = bits.count("1")
    if ones < apwd:
        ones += 0x100
    return ones - apwd


def outgoing_manufacturer_id(controller_id: bytes) -> int:
    return (controller_id[1] << 8) | controller_id[0]


def build_search_payload(controller_id: bytes, search_type: int) -> bytes:
    if len(controller_id) != 3:
        raise ValueError("controller_id must be 3 bytes")
    return controller_id[2:3] + (b"\x00" * 11) + bytes((0xE1, search_type & 0xFF))


def make_991_bits(move: int, steer: int, *, change_l: bool, change_r: bool) -> str:
    if change_l:
        if change_r:
            if move == 1:
                if steer == 1:
                    return "0101"
                if steer == -1:
                    return "1001"
                return "0001"
            if move == -1:
                if steer == 1:
                    return "0110"
                if steer == -1:
                    return "1010"
                return "0010"
            if steer == 1:
                return "0100"
            if steer == -1:
                return "1000"
            return "0000"
        if move == 1:
            if steer == 1:
                return "1001"
            if steer == -1:
                return "0101"
            return "0001"
        if move == -1:
            if steer == 1:
                return "1010"
            if steer == -1:
                return "0110"
            return "0010"
        if steer == 1:
            return "1000"
        if steer == -1:
            return "0100"
        return "0000"

    if change_r:
        if move == 1:
            if steer == 1:
                return "0110"
            if steer == -1:
                return "1010"
            return "0010"
        if move == -1:
            if steer == 1:
                return "0101"
            if steer == -1:
                return "1001"
            return "0001"
        if steer == 1:
            return "0100"
        if steer == -1:
            return "1000"
        return "0000"

    if move == 1:
        if steer == 1:
            return "1010"
        if steer == -1:
            return "0110"
        return "0010"
    if move == -1:
        if steer == 1:
            return "1001"
        if steer == -1:
            return "0101"
        return "0001"
    if steer == 1:
        return "1000"
    if steer == -1:
        return "0100"
    return "0000"


def live99_command_byte(action: str) -> int:
    mapping = {
        "stop": 0xC0,
        "forward": 0xCA,
        "backward": 0xC5,
        "left": 0xC9,
        "right": 0xC6,
        "turn_left": 0xC9,
        "turn_right": 0xC6,
    }
    return mapping[action]


def control_bits(protocol: str, action: str, *, change_l: bool, change_r: bool) -> str:
    if protocol == "992":
        moves = {
            "stop": (0, 0),
            "forward": (1, 0),
            "backward": (-1, 0),
            "left": (1, 1),
            "right": (1, -1),
            "turn_left": (0, 1),
            "turn_right": (0, -1),
        }
        move, steer = moves[action]
        return make_991_bits(move, steer, change_l=change_l, change_r=change_r)

    mapping = {
        "stop": "0000",
        "forward": "1010",
    }
    return mapping[action]


def build_control_payload(
    controller_id: bytes,
    robot_id: bytes,
    control_type: int,
    *,
    protocol: str,
    action: str,
    speed: int = 0,
    apwd: int = 0,
    light: int = 0,
    change_l: bool = False,
    change_r: bool = False,
    raw_command_byte: int | None = None,
) -> bytes:
    if len(controller_id) != 3:
        raise ValueError("controller_id must be 3 bytes")
    if len(robot_id) != 3:
        raise ValueError("robot_id must be 3 bytes")

    if raw_command_byte is None:
        if protocol == "99live":
            command_byte = live99_command_byte(action)
            bit_string = f"{command_byte:08b}"
        else:
            speed_bits = {1: "01", 2: "10"}.get(speed, "11")
            bit_string = speed_bits + "00" + control_bits(
                protocol,
                action,
                change_l=change_l,
                change_r=change_r,
            )
            command_byte = int(bit_string, 2)
    else:
        command_byte = raw_command_byte & 0xFF
        bit_string = f"{command_byte:08b}"

    pwd = make_pwd_val(command_byte, apwd)
    crc = make_pwd_val(make_crc(bit_string, apwd), apwd)

    return (
        controller_id[2:3]
        + robot_id
        + bytes(
            (
                0x00,
                0x00,
                apwd & 0xFF,
                pwd,
                light & 0xFF,
                0x00,
                pwd,
                crc,
                0xC3,
                control_type & 0xFF,
            )
        )
    )


def build_action_payload(
    controller_id: bytes,
    robot_id: bytes,
    control_type: int,
    *,
    protocol: str,
    action: str,
    change_l: bool,
    change_r: bool,
    raw_command_byte: int | None = None,
) -> bytes:
    return build_control_payload(
        controller_id,
        robot_id,
        control_type,
        protocol=protocol,
        action=action,
        change_l=change_l,
        change_r=change_r,
        raw_command_byte=raw_command_byte,
    )


def unwrap_variant(value: Any) -> Any:
    if isinstance(value, Variant):
        return unwrap_variant(value.value)
    if isinstance(value, dict):
        return {unwrap_variant(key): unwrap_variant(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [unwrap_variant(item) for item in value]
    return value


@dataclass
class RobotInfo:
    robot_id: bytes
    response_type: int
    payload: bytes
    manufacturer_id: int
    device_path: str


@dataclass(frozen=True)
class ScanObservation:
    device_path: str
    manufacturer_id: int
    payload: bytes
    address: str | None
    name: str | None
    rssi: int | None


class Advertisement(ServiceInterface):
    def __init__(self, path: str, manufacturer_id: int, payload: bytes):
        super().__init__("org.bluez.LEAdvertisement1")
        self.path = path
        self._manufacturer_id = manufacturer_id
        self._payload = payload

    @method()
    def Release(self) -> None:
        return None

    @dbus_property(access=PropertyAccess.READ)
    def Type(self) -> "s":
        return "peripheral"

    @dbus_property(access=PropertyAccess.READ)
    def ManufacturerData(self) -> "a{qv}":
        return {self._manufacturer_id: Variant("ay", self._payload)}


class BlueZSession:
    def __init__(self, adapter_name: str):
        self.adapter_name = adapter_name
        self.bus: MessageBus | None = None
        self.object_manager = None
        self.adapter = None
        self.adapter_props = None
        self.advertising_manager = None
        self.adapter_path: str | None = None
        self._advertisement: Advertisement | None = None
        self._advertisement_counter = 0

    async def connect(self) -> None:
        self.bus = await MessageBus(bus_type=BusType.SYSTEM).connect()

        root_introspection = await self.bus.introspect("org.bluez", "/")
        root = self.bus.get_proxy_object("org.bluez", "/", root_introspection)
        self.object_manager = root.get_interface("org.freedesktop.DBus.ObjectManager")

        managed = await self.object_manager.call_get_managed_objects()
        self.adapter_path = self._find_adapter_path(managed)

        adapter_introspection = await self.bus.introspect("org.bluez", self.adapter_path)
        adapter_object = self.bus.get_proxy_object("org.bluez", self.adapter_path, adapter_introspection)
        self.adapter = adapter_object.get_interface("org.bluez.Adapter1")
        self.adapter_props = adapter_object.get_interface("org.freedesktop.DBus.Properties")
        self.advertising_manager = adapter_object.get_interface("org.bluez.LEAdvertisingManager1")

    def _find_adapter_path(self, managed: dict[str, Any]) -> str:
        wanted = f"/org/bluez/{self.adapter_name}"
        for path, ifaces in managed.items():
            if path == wanted and "org.bluez.Adapter1" in ifaces:
                return path
        raise RuntimeError(f"Bluetooth adapter {self.adapter_name!r} not found on BlueZ")

    async def set_discovery(self, enabled: bool) -> None:
        if enabled:
            await self.adapter.call_set_discovery_filter(
                {
                    "Transport": Variant("s", "le"),
                    "DuplicateData": Variant("b", True),
                }
            )
            await self.adapter.call_start_discovery()
        else:
            try:
                await self.adapter.call_stop_discovery()
            except DBusError:
                pass

    async def start_advertising(self, payload: bytes, manufacturer_id: int) -> None:
        await self.stop_advertising()
        self._advertisement_counter += 1
        path = f"/org/example/immaster/advertisement{self._advertisement_counter}"
        advertisement = Advertisement(path, manufacturer_id, payload)
        self.bus.export(path, advertisement)
        await self.advertising_manager.call_register_advertisement(path, {})
        self._advertisement = advertisement

    async def stop_advertising(self) -> None:
        if self._advertisement is None:
            return
        try:
            await self.advertising_manager.call_unregister_advertisement(self._advertisement.path)
        except DBusError:
            pass
        self.bus.unexport(self._advertisement.path)
        self._advertisement = None

    async def get_managed_objects(self) -> dict[str, Any]:
        return await self.object_manager.call_get_managed_objects()


def iter_scan_observations(managed: dict[str, Any]) -> list[ScanObservation]:
    observations: list[ScanObservation] = []
    for path, ifaces in managed.items():
        device = ifaces.get("org.bluez.Device1")
        if not device:
            continue
        manufacturer_data = unwrap_variant(device.get("ManufacturerData"))
        if not manufacturer_data:
            continue
        address = unwrap_variant(device.get("Address"))
        name = unwrap_variant(device.get("Name"))
        rssi = unwrap_variant(device.get("RSSI"))
        if not isinstance(manufacturer_data, dict):
            continue
        for manufacturer_id, payload in manufacturer_data.items():
            if isinstance(payload, list):
                payload = bytes(payload)
            if not isinstance(payload, (bytes, bytearray)):
                continue
            observations.append(
                ScanObservation(
                    device_path=path,
                    manufacturer_id=int(manufacturer_id),
                    payload=bytes(payload),
                    address=address if isinstance(address, str) else None,
                    name=name if isinstance(name, str) else None,
                    rssi=rssi if isinstance(rssi, int) else None,
                )
            )
    return observations


async def discover_robot(
    session: BlueZSession,
    controller_id: bytes,
    search_types: list[int],
    timeout_seconds: float,
    *,
    verbose: bool,
) -> RobotInfo:
    manufacturer_id = outgoing_manufacturer_id(controller_id)
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    seen_payloads: set[tuple[str, int, bytes]] = set()

    try:
        while asyncio.get_running_loop().time() < deadline:
            for search_type in search_types:
                payload = build_search_payload(controller_id, search_type)
                await session.start_advertising(payload, manufacturer_id)
                if verbose:
                    print(
                        f"search_type=0x{search_type:02x} "
                        f"manufacturer_id=0x{manufacturer_id:04x} "
                        f"payload={format_hex_bytes(payload)}"
                    )

                # Match the Android app more closely: advertise the search frame
                # before enabling scanning.
                await asyncio.sleep(1.0)
                await session.set_discovery(True)

                slice_deadline = min(deadline, asyncio.get_running_loop().time() + 1.2)
                try:
                    while asyncio.get_running_loop().time() < slice_deadline:
                        managed = await session.get_managed_objects()
                        for observation in iter_scan_observations(managed):
                            for response_manufacturer_id in RESPONSE_MANUFACTURER_IDS:
                                if observation.manufacturer_id != response_manufacturer_id:
                                    continue
                                payload_bytes = observation.payload

                                if verbose:
                                    debug_key = (
                                        observation.device_path,
                                        response_manufacturer_id,
                                        payload_bytes,
                                    )
                                    if debug_key not in seen_payloads:
                                        seen_payloads.add(debug_key)
                                        print(
                                            f"candidate path={observation.device_path} "
                                            f"address={observation.address or '-'} "
                                            f"name={observation.name or '-'} "
                                            f"rssi={observation.rssi if observation.rssi is not None else '-'} "
                                            f"manufacturer=0x{response_manufacturer_id:04x} "
                                            f"payload={format_hex_bytes(payload_bytes)}"
                                        )

                                if len(payload_bytes) != 14:
                                    continue
                                if payload_bytes[12] != 0xD2:
                                    continue
                                return RobotInfo(
                                    robot_id=payload_bytes[3:6],
                                    response_type=payload_bytes[13],
                                    payload=payload_bytes,
                                    manufacturer_id=response_manufacturer_id,
                                    device_path=observation.device_path,
                                )
                        await asyncio.sleep(0.2)
                finally:
                    await session.set_discovery(False)
    finally:
        await session.stop_advertising()
        try:
            await session.set_discovery(False)
        except DBusError:
            pass

    raise TimeoutError("Robot not discovered before timeout")


async def listen_only(
    session: BlueZSession,
    timeout_seconds: float,
    *,
    manufacturer_ids: set[int] | None,
) -> int:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    seen: set[tuple[str, int, bytes]] = set()

    await session.set_discovery(True)
    try:
        while asyncio.get_running_loop().time() < deadline:
            managed = await session.get_managed_objects()
            for observation in iter_scan_observations(managed):
                if manufacturer_ids is not None and observation.manufacturer_id not in manufacturer_ids:
                    continue
                key = (observation.device_path, observation.manufacturer_id, observation.payload)
                if key in seen:
                    continue
                seen.add(key)
                print(
                    f"path={observation.device_path} "
                    f"address={observation.address or '-'} "
                    f"name={observation.name or '-'} "
                    f"rssi={observation.rssi if observation.rssi is not None else '-'} "
                    f"manufacturer=0x{observation.manufacturer_id:04x} "
                    f"payload={format_hex_bytes(observation.payload)}"
                )
            await asyncio.sleep(0.2)
    finally:
        await session.set_discovery(False)

    return 0


async def drive_action(
    session: BlueZSession,
    controller_id: bytes,
    robot_id: bytes,
    control_type: int,
    *,
    action: str,
    protocol: str,
    duration_seconds: float,
    change_l: bool,
    change_r: bool,
    verbose: bool,
    raw_command_byte: int | None,
    idle_stop_seconds: float,
) -> None:
    manufacturer_id = outgoing_manufacturer_id(controller_id)
    forward = build_action_payload(
        controller_id,
        robot_id,
        control_type,
        protocol=protocol,
        action=action,
        change_l=change_l,
        change_r=change_r,
        raw_command_byte=raw_command_byte,
    )
    stop = build_action_payload(
        controller_id,
        robot_id,
        control_type,
        protocol=protocol,
        action="stop",
        change_l=change_l,
        change_r=change_r,
    )

    if verbose:
        print(f"action:          {action}")
        print(f"forward_payload: {format_hex_bytes(forward)}")
        print(f"stop_payload:    {format_hex_bytes(stop)}")
        print(f"drive_seconds:   {duration_seconds:g}")

    await session.start_advertising(forward, manufacturer_id)
    await asyncio.sleep(duration_seconds)
    await session.start_advertising(stop, manufacturer_id)
    await asyncio.sleep(idle_stop_seconds)
    await session.stop_advertising()


def parse_interactive_line(line: str) -> tuple[str, float | None, int | None]:
    parts = shlex.split(line)
    if not parts:
        raise ValueError("empty command")

    action = parts[0].lower()
    if action in {"quit", "exit"}:
        return action, None, None
    if action == "help":
        return action, None, None
    if action == "stop":
        if len(parts) != 1:
            raise ValueError("stop takes no argument")
        return action, 0.0, None
    if action == "raw":
        if len(parts) not in {2, 3}:
            raise ValueError("raw expects: raw <byte> [seconds]")
        duration = float(parts[2]) if len(parts) == 3 else None
        return "raw", duration, parse_hex_byte(parts[1])
    if action not in {"forward", "backward", "left", "right"}:
        raise ValueError(f"unknown command: {action}")
    duration = float(parts[1]) if len(parts) == 2 else None
    return action, duration, None


async def interactive_control_loop(
    session: BlueZSession,
    controller_id: bytes,
    robot_id: bytes,
    control_type: int,
    *,
    protocol: str,
    default_duration: float,
    change_l: bool,
    change_r: bool,
    verbose: bool,
) -> None:
    manufacturer_id = outgoing_manufacturer_id(controller_id)
    stop_payload = build_action_payload(
        controller_id,
        robot_id,
        control_type,
        protocol=protocol,
        action="stop",
        change_l=change_l,
        change_r=change_r,
    )

    await session.start_advertising(stop_payload, manufacturer_id)
    print("interactive_mode: on")
    print("commands: forward [s], backward [s], left [s], right [s], stop, raw <byte> [s], help, quit")

    try:
        while True:
            try:
                line = await asyncio.to_thread(input, "robot> ")
            except EOFError:
                break
            stripped = line.strip()
            if not stripped:
                continue

            try:
                action, duration_override, raw_command_byte = parse_interactive_line(stripped)
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                continue

            if action in {"quit", "exit"}:
                break
            if action == "help":
                print("commands: forward [s], backward [s], left [s], right [s], stop, raw <byte> [s], help, quit")
                continue
            if action == "stop":
                if verbose:
                    print(f"stop_payload:    {format_hex_bytes(stop_payload)}")
                await session.start_advertising(stop_payload, manufacturer_id)
                continue

            duration = duration_override if duration_override is not None else default_duration
            payload = build_action_payload(
                controller_id,
                robot_id,
                control_type,
                protocol=protocol,
                action="forward" if action == "raw" else action,
                change_l=change_l,
                change_r=change_r,
                raw_command_byte=raw_command_byte,
            )
            label = f"raw 0x{raw_command_byte:02x}" if action == "raw" else action
            if verbose:
                print(f"action:          {label}")
                print(f"command_payload: {format_hex_bytes(payload)}")
                print(f"stop_payload:    {format_hex_bytes(stop_payload)}")
                print(f"drive_seconds:   {duration:g}")
            await session.start_advertising(payload, manufacturer_id)
            await asyncio.sleep(duration)
            await session.start_advertising(stop_payload, manufacturer_id)
    finally:
        await session.start_advertising(stop_payload, manufacturer_id)
        await asyncio.sleep(0.5)
        await session.stop_advertising()


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Contrôle minimal du robot iM.Master depuis Kubuntu via BlueZ.",
    )
    parser.add_argument("--adapter", default="hci0", help="Adaptateur BlueZ à utiliser")
    parser.add_argument(
        "--protocol",
        choices=("99live", "992", "classic"),
        default="99live",
        help="Format de commande à utiliser",
    )
    parser.add_argument(
        "--action",
        choices=("forward", "backward", "left", "right"),
        default="forward",
        help="Action de mouvement à envoyer",
    )
    parser.add_argument(
        "--search-types",
        default="99,98",
        help="Liste hexadécimale des types à essayer pour la découverte, ex: 99,98",
    )
    parser.add_argument(
        "--control-type",
        help="Type hexadécimal à utiliser pour les commandes, sinon le type de réponse découvert",
    )
    parser.add_argument(
        "--change-l",
        action="store_true",
        help="Active le flag changeL vu dans l'application Android",
    )
    parser.add_argument(
        "--change-r",
        action="store_true",
        help="Active le flag changeR vu dans l'application Android",
    )
    parser.add_argument(
        "--raw-command-byte",
        help="Octet de commande brut hexadécimal pour remplacer le calcul de l'action, ex: c5",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Garde une session BLE ouverte et permet plusieurs commandes successives dans le meme processus",
    )
    parser.add_argument(
        "--robot-id",
        help="Id du robot sur 3 octets, ex: '12 34 56'; si absent, le script lance la découverte",
    )
    parser.add_argument(
        "--controller-id",
        help="Id contrôleur local sur 3 octets, ex: 'aa bb cc'; sinon un id persistant est créé",
    )
    parser.add_argument("--drive-seconds", type=float, default=3.0, help="Durée de mouvement")
    parser.add_argument(
        "--idle-stop-seconds",
        type=float,
        default=2.0,
        help="Temps de maintien de la trame stop avant fermeture en mode non interactif",
    )
    parser.add_argument("--timeout", type=float, default=20.0, help="Timeout de découverte")
    parser.add_argument(
        "--listen-only",
        action="store_true",
        help="Scan passif uniquement; n'envoie aucune publicité et affiche les manufacturer data vus",
    )
    parser.add_argument(
        "--listen-manufacturer-ids",
        help="Filtre optionnel sur les manufacturer ids hexadécimaux, ex: f1ff,fff1",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Affiche les trames de recherche et les réponses constructeur vues pendant la découverte",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Affiche les trames calculées sans parler à BlueZ",
    )
    return parser


async def async_main(args: argparse.Namespace) -> int:
    controller_id = (
        parse_hex_bytes(args.controller_id)
        if args.controller_id
        else load_or_create_controller_id(CONTROLLER_ID_FILE)
    )
    if len(controller_id) != 3:
        raise ValueError("controller-id must be exactly 3 bytes")

    search_types = [parse_hex_byte(item) for item in args.search_types.split(",") if item.strip()]
    if not search_types:
        search_types = list(DEFAULT_SEARCH_TYPES)

    manufacturer_id = outgoing_manufacturer_id(controller_id)
    listen_manufacturer_ids = None
    if args.listen_manufacturer_ids:
        listen_manufacturer_ids = {
            parse_hex_byte(item)
            for item in args.listen_manufacturer_ids.split(",")
            if item.strip()
        }

    robot_id = parse_hex_bytes(args.robot_id) if args.robot_id else None
    if robot_id is not None and len(robot_id) != 3:
        raise ValueError("robot-id must be exactly 3 bytes")
    raw_command_byte = parse_hex_byte(args.raw_command_byte) if args.raw_command_byte else None

    discovered_type = search_types[0]
    if args.dry_run:
        if robot_id is None:
            robot_id = bytes.fromhex("12 34 56")
        control_type = parse_hex_byte(args.control_type) if args.control_type else discovered_type
        search_payload = build_search_payload(controller_id, discovered_type)
        forward_payload = build_control_payload(
            controller_id,
            robot_id,
            control_type,
            protocol=args.protocol,
            action=args.action,
            change_l=args.change_l,
            change_r=args.change_r,
            raw_command_byte=raw_command_byte,
        )
        stop_payload = build_control_payload(
            controller_id,
            robot_id,
            control_type,
            protocol=args.protocol,
            action="stop",
            change_l=args.change_l,
            change_r=args.change_r,
        )
        print(f"controller_id:  {format_hex_bytes(controller_id)}")
        print(f"manufacturer_id: 0x{manufacturer_id:04x}")
        print(f"search_payload:  {format_hex_bytes(search_payload)}")
        print(f"forward_payload: {format_hex_bytes(forward_payload)}")
        print(f"stop_payload:    {format_hex_bytes(stop_payload)}")
        return 0

    session = BlueZSession(args.adapter)
    await session.connect()

    if args.listen_only:
        return await listen_only(
            session,
            args.timeout,
            manufacturer_ids=listen_manufacturer_ids,
        )

    try:
        if robot_id is None:
            info = await discover_robot(
                session,
                controller_id,
                search_types,
                args.timeout,
                verbose=args.verbose,
            )
            robot_id = info.robot_id
            discovered_type = info.response_type
            print(f"robot_id:        {format_hex_bytes(robot_id)}")
            print(f"response_type:   0x{discovered_type:02x}")
            print(f"response_mfr:    0x{info.manufacturer_id:04x}")
            print(f"response_path:   {info.device_path}")
            print(f"response_payload:{format_hex_bytes(info.payload)}")
        control_type = parse_hex_byte(args.control_type) if args.control_type else discovered_type
        print(f"control_type:    0x{control_type:02x}")
        if args.interactive:
            await interactive_control_loop(
                session,
                controller_id,
                robot_id,
                control_type,
                protocol=args.protocol,
                default_duration=args.drive_seconds,
                change_l=args.change_l,
                change_r=args.change_r,
                verbose=args.verbose,
            )
            return 0
        await drive_action(
            session,
            controller_id,
            robot_id,
            control_type,
            action=args.action,
            protocol=args.protocol,
            duration_seconds=args.drive_seconds,
            change_l=args.change_l,
            change_r=args.change_r,
            verbose=args.verbose,
            raw_command_byte=raw_command_byte,
            idle_stop_seconds=args.idle_stop_seconds,
        )
    finally:
        await session.stop_advertising()
        try:
            await session.set_discovery(False)
        except Exception:
            pass

    return 0


def main() -> int:
    parser = build_argument_parser()
    args = parser.parse_args()
    try:
        return asyncio.run(async_main(args))
    except KeyboardInterrupt:
        return 130
    except TimeoutError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (DBusError, RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
