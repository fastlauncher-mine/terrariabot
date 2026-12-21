"""Experimental Terraria multiplayer protocol client.

This implements a limited vanilla login path and basic player updates.
It is not yet a full game client: world tile sections and collision physics
are not decoded, so autonomous movement must be treated as experimental.
"""
from __future__ import annotations

import asyncio
import logging
import struct
import uuid
from dataclasses import dataclass, field

from .brain import Brain, WorldState
from .protocol import packet, read_packet, read_string, write_string

log = logging.getLogger("terrariabot")


@dataclass
class ClientConfig:
    host: str
    port: int = 7777
    name: str = "TerrariaBot"
    password: str = ""
    protocol_version: str = ""
    observe: bool = True
    tick_rate: int = 10


@dataclass
class Session:
    player_id: int | None = None
    connected: bool = False
    spawned: bool = False
    world_name: str = ""
    world_width: int = 0
    world_height: int = 0
    spawn_x: int = 0
    spawn_y: int = 0
    state: WorldState = field(default_factory=WorldState)


class TerrariaClient:
    def __init__(self, config: ClientConfig, brain: Brain) -> None:
        self.config, self.brain = config, brain
        self.session = Session()
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.stop_event = asyncio.Event()
        self.client_uuid = uuid.uuid4().bytes
        self._last_control = 0

    async def send(self, packet_id: int, payload: bytes = b"") -> None:
        if not self.writer:
            raise ConnectionError("Not connected")
        self.writer.write(packet(packet_id, payload))
        await self.writer.drain()

    async def connect(self) -> None:
        if not self.config.protocol_version:
            raise ValueError("Protocol version is required. Set it to the server's exact Terraria release string.")
        log.info("Connecting to %s:%s ...", self.config.host, self.config.port)
        self.reader, self.writer = await asyncio.wait_for(
            asyncio.open_connection(self.config.host, self.config.port), timeout=12
        )
        await self.send(1, write_string(self.config.protocol_version))
        log.info("Connect request sent (%s).", self.config.protocol_version)

    async def run(self) -> None:
        await self.connect()
        try:
            while not self.stop_event.is_set():
                try:
                    pkt = await asyncio.wait_for(read_packet(self.reader), timeout=0.25)
                except asyncio.TimeoutError:
                    if self.session.spawned and not self.config.observe:
                        await self.control_tick()
                    continue
                await self.handle(pkt.packet_id, pkt.payload)
                if self.session.spawned and not self.config.observe:
                    await self.control_tick()
        finally:
            await self.close()

    async def handle(self, pid: int, data: bytes) -> None:
        if pid == 2:
            reason = data.decode("utf-8", errors="replace")
            log.error("Server disconnected: %s", reason)
            self.stop_event.set()
        elif pid == 3:
            if not data:
                raise ValueError("Malformed Set User Slot packet")
            self.session.player_id = data[0]
            log.info("Server assigned player slot %d.", data[0])
            await self.send_player_profile()
        elif pid == 37:
            await self.send(38, write_string(self.config.password))
        elif pid == 7:
            self._parse_world_info(data)
            log.info("World: %s (%dx%d), spawn %d,%d",
                     self.session.world_name, self.session.world_width,
                     self.session.world_height, self.session.spawn_x, self.session.spawn_y)
            await self.send(8, struct.pack("<ii", self.session.spawn_x, self.session.spawn_y))
        elif pid == 49:
            if not self.session.spawned:
                x, y = self.session.spawn_x * 16.0, self.session.spawn_y * 16.0
                await self.send(12, struct.pack("<Bhhhh i B", self.session.player_id or 0,
                                                self.session.spawn_x, self.session.spawn_y,
                                                0, 0, 0, 1))
                self.session.spawned = True
                self.session.connected = True
                self.session.state.x, self.session.state.y = x, y
                log.info("Spawn handshake sent. Bot session is active.")
        elif pid == 13:
            self._parse_player_update(data)
        elif pid == 16 and len(data) >= 5:
            _, hp, max_hp = struct.unpack_from("<Bhh", data)
            self.session.state.hp, self.session.state.max_hp = hp, max_hp
        elif pid == 23:
            self._parse_npc(data)
        elif pid == 9:
            log.info("Server: %s", data.hex(" "))
        elif pid == 10:
            # Tile sections are currently skipped safely; they are length-framed.
            log.debug("Received tile section (%d bytes; map decoder pending).", len(data))
        elif pid == 50:
            log.debug("Received player buffs.")

    async def send_player_profile(self) -> None:
        slot = self.session.player_id or 0
        # Default softcore character, neutral colours and appearance.
        info = bytearray((slot, 0, 0))
        info += write_string(self.config.name[:20])
        info += bytes((0, 0, 0, 0))
        info += bytes((180, 180, 180, 220, 180, 150, 100, 100, 80, 120, 80, 60, 120, 80, 60, 80, 60, 40, 100, 80, 60))
        info += bytes((1, 0, 0))
        await self.send(4, bytes(info))
        await self.send(68, self.client_uuid)
        await self.send(16, struct.pack("<Bhh", slot, 100, 100))
        await self.send(42, struct.pack("<Bhh", slot, 20, 20))
        await self.send(50, struct.pack("<B", slot) + bytes(88))
        # Send a conservative empty inventory for the initial sync.
        for index in range(59):
            await self.send(5, struct.pack("<BhhBh", slot, index, 0, 0, 0))
        await self.send(6)

    def _parse_world_info(self, data: bytes) -> None:
        # The stable prefix contains world time/flags/moon, dimensions and spawn.
        if len(data) < 21:
            log.warning("World info packet is shorter than expected (%d bytes).", len(data))
            return
        try:
            width, height, sx, sy = struct.unpack_from("<hhhh", data, 6)
            self.session.world_width, self.session.world_height = width, height
            self.session.spawn_x, self.session.spawn_y = sx, sy
            world_id = struct.unpack_from("<i", data, 14)[0]
            name, _ = read_string(data, 18)
            self.session.world_name = name
            self.session.state.world_width, self.session.state.world_height = width, height
            log.debug("World ID: %d", world_id)
        except (ValueError, struct.error) as exc:
            log.warning("Could not parse world info: %s", exc)

    def _parse_player_update(self, data: bytes) -> None:
        # Packet 13's stable prefix: player, flags, pulley/misc/sleep flags,
        # selected item, position X/Y, and optional velocity.
        if len(data) < 19:
            return
        slot = data[0]
        if self.session.player_id is not None and slot != self.session.player_id:
            return
        try:
            x, y = struct.unpack_from("<ff", data, 5)
            self.session.state.x, self.session.state.y = x, y
            if len(data) >= 27:
                self.session.state.vx, self.session.state.vy = struct.unpack_from("<ff", data, 13)
        except struct.error:
            pass

    def _parse_npc(self, data: bytes) -> None:
        # Partial Entity Update parser; AI flags make the full structure variable.
        if len(data) < 22:
            return
        try:
            npc_id = struct.unpack_from("<h", data, 0)[0]
            x, y, vx, vy = struct.unpack_from("<ffff", data, 2)
            target = struct.unpack_from("<H", data, 18)[0]
            if self.session.state.npcs is None:
                self.session.state.npcs = {}
            self.session.state.npcs[npc_id] = (x, y, target)
        except struct.error:
            return

    async def control_tick(self) -> None:
        if self.config.observe or not self.session.spawned:
            return
        action = self.brain.decide(self.session.state)
        flags = 0
        if action in ("left", "jump_left"):
            flags |= 1 << 2
        if action in ("right", "jump_right"):
            flags |= 1 << 3
        if action in ("jump_left", "jump_right"):
            flags |= 1 << 4
        if action == "attack":
            flags |= 1 << 5
        direction = 1 if flags & (1 << 3) else 0
        flags |= direction << 6
        # This is a conservative input packet. The server remains authoritative;
        # precise client-side physics and tile collision are not implemented yet.
        pulley_flags = 1 << 2  # include velocity fields
        payload = struct.pack("<BBBBB Bffff", self.session.player_id or 0,
                              flags, pulley_flags, 0, 0, 0,
                              self.session.state.x, self.session.state.y,
                              self.session.state.vx, self.session.state.vy)
        await self.send(13, payload)
        self._last_control += 1
        await asyncio.sleep(1 / max(1, min(self.config.tick_rate, 20)))

    async def close(self) -> None:
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass
            self.writer = None
