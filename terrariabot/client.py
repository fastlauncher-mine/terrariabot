"""AI wrapper around the Terrex vanilla Terraria protocol client."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

try:
    from terrex import Terrex as ProtocolClient
    from terrex import packet as terraria_packets
    from terrex.net.structure.vec2 import Vec2
    from terrex.net.structure.tile import tile_data
    from terrex.player.player import Player
except ImportError as exc:  # pragma: no cover - depends on installed package
    raise RuntimeError("Missing dependency: install requirements.txt (terrex==2.0.1).") from exc

from .brain import Brain, WorldState

log = logging.getLogger("terrariabot")


@dataclass
class ClientConfig:
    host: str
    port: int = 7777
    name: str = "TerrariaBot"
    password: str = ""
    game_version: str = "1.4.5.5"
    observe: bool = True
    tick_rate: int = 10
    starter_kit: bool = True


class TerrariaBot:
    """Connects as a real Terraria multiplayer client, without keyboard/mouse emulation."""

    def __init__(self, config: ClientConfig, brain: Brain) -> None:
        self.config = config
        self.brain = brain
        self.player = Player(name=config.name[:20])
        self.client = ProtocolClient(
            config.host,
            config.port,
            server_password=config.password,
            version=self._parse_version(config.game_version),
            player=self.player,
        )
        self.position = Vec2(0.0, 0.0)
        self.velocity = Vec2(0.0, 0.0)
        self.npcs: dict[int, tuple[float, float, int]] = {}
        self._packet_task: asyncio.Task | None = None
        self._ticks = 0

    @staticmethod
    def _parse_version(value: str) -> tuple[int, ...]:
        try:
            parts = tuple(int(part) for part in value.strip().split("."))
        except ValueError as exc:
            raise ValueError("Game version must look like 1.4.5.5") from exc
        if len(parts) != 4:
            raise ValueError("Game version must have 4 numeric parts, e.g. 1.4.5.5")
        return parts

    async def run(self) -> None:
        log.info("Connecting to %s:%s using Terraria %s ...",
                 self.config.host, self.config.port, self.config.game_version)
        async with self.client:
            current_pos = getattr(self.player, "position", None)
            if current_pos is not None:
                self.position = current_pos
            elif self.client.world.max_tiles_x and self.client.world.max_tiles_y:
                self.position = Vec2.from_tile_pos(
                    self.client.world.spawn_x, self.client.world.spawn_y
                )
            log.info("Connected. Player slot: %s", self.player.id)
            if self.config.starter_kit:
                await self._send_starter_kit()
            self._packet_task = asyncio.create_task(self._read_server_packets())
            try:
                while self.client.client.running:
                    if self.player.logged_in and not self.config.observe:
                        await self.control_tick()
                    else:
                        await asyncio.sleep(0.1)
            finally:
                if self._packet_task:
                    self._packet_task.cancel()
                    try:
                        await self._packet_task
                    except asyncio.CancelledError:
                        pass
        log.info("Disconnected.")

    async def _send_starter_kit(self) -> None:
        """Give the bot a basic vanilla-style starting loadout if the server accepts it."""
        starter_items = (
            (0, 3507, 1),   # Copper Shortsword
            (1, 3509, 1),   # Copper Pickaxe
            (2, 3506, 1),   # Copper Axe
            (3, 8, 99),     # Torches
        )
        for slot_id, item_netid, stack in starter_items:
            await self.client.client.send(
                terraria_packets.SyncEquipment(
                    player_id=self.player.id,
                    slot_id=slot_id,
                    stack=stack,
                    prefix=0,
                    item_netid=item_netid,
                )
            )
        log.info("Sent basic starter equipment (if allowed by the server).")

    async def _read_server_packets(self) -> None:
        while self.client.client.running:
            pkt = await self.client.client.recv()
            if pkt is None:
                continue
            if isinstance(pkt, terraria_packets.PlayerControls):
                if pkt.player_id == self.player.id:
                    self.position = pkt.world_position
                    if pkt.velocity is not None:
                        self.velocity = pkt.velocity
            elif isinstance(pkt, terraria_packets.SyncNPC):
                if pkt.life is None or pkt.life > 0:
                    self.npcs[pkt.npc_id] = (pkt.pos.x, pkt.pos.y, pkt.target)
                else:
                    self.npcs.pop(pkt.npc_id, None)
            elif isinstance(pkt, terraria_packets.PlayerLifeMana):
                if pkt.player_id == self.player.id:
                    self.player.currHP = pkt.hp
                    self.player.maxHP = pkt.max_hp

    def _solid_at(self, pixel_x: float, pixel_y: float) -> bool:
        tx, ty = int(pixel_x // 16), int(pixel_y // 16)
        tile = self.client.world.tiles.get(tx, ty)
        if tile is None or not tile.active:
            return False
        try:
            return bool(tile_data.tileSolid[tile.type])
        except (IndexError, TypeError):
            return False

    def _grounded(self, x: float, y: float) -> bool:
        height = float(getattr(self.player, "height", 42))
        width = float(getattr(self.player, "width", 20))
        foot_y = y + height + 1
        return (
            self._solid_at(x + 3, foot_y)
            or self._solid_at(x + width / 2, foot_y)
            or self._solid_at(x + width - 3, foot_y)
        )

    def _step_physics(self, action: str) -> tuple[int, Vec2, Vec2]:
        """Approximate Terraria movement between server corrections."""
        rate = max(1, min(self.config.tick_rate, 20))
        frames = max(1, round(60 / rate))
        x, y = self.position.x, self.position.y
        vx, vy = self.velocity.x, self.velocity.y
        width = float(getattr(self.player, "width", 20))
        height = float(getattr(self.player, "height", 42))

        direction = (
            -1 if action in ("left", "jump_left")
            else 1 if action in ("right", "jump_right")
            else 0
        )
        if action == "attack" and self.npcs:
            nearest = min(
                self.npcs.values(),
                key=lambda n: (n[0] - x) ** 2 + (n[1] - y) ** 2,
            )
            direction = 1 if nearest[0] >= x else -1

        jump_requested = action in ("jump_left", "jump_right")
        for _ in range(frames):
            if direction:
                vx = direction * 3.2 if action != "attack" else 0.0
            else:
                vx *= 0.82

            grounded = self._grounded(x, y)
            if jump_requested and grounded:
                vy = -6.2
                jump_requested = False

            if direction and action != "attack":
                edge_x = x + width + 2 if direction > 0 else x - 2
                if self._solid_at(edge_x, y + height * 0.55) and grounded:
                    vy = -6.2

            candidate_x = x + vx
            side_x = candidate_x + width if vx > 0 else candidate_x
            if vx and (
                self._solid_at(side_x, y + 5)
                or self._solid_at(side_x, y + height - 5)
            ):
                vx = 0.0
            else:
                x = candidate_x

            vy = min(10.0, vy + 0.32)
            candidate_y = y + vy
            if vy >= 0 and (
                self._solid_at(x + 3, candidate_y + height)
                or self._solid_at(x + width - 3, candidate_y + height)
            ):
                tile_y = int((candidate_y + height) // 16)
                y = tile_y * 16 - height
                vy = 0.0
            elif vy < 0 and (
                self._solid_at(x + 3, candidate_y)
                or self._solid_at(x + width - 3, candidate_y)
            ):
                y = (int(candidate_y // 16) + 1) * 16
                vy = 0.0
            else:
                y = candidate_y

        keys = 0
        if action in ("left", "jump_left"):
            keys |= 1 << 2
        if action in ("right", "jump_right"):
            keys |= 1 << 3
        if action in ("jump_left", "jump_right") or vy < 0:
            keys |= 1 << 4
        if action == "attack":
            keys |= 1 << 5
        if direction > 0:
            keys |= 1 << 6

        return keys, Vec2(x, y), Vec2(vx, vy)

    async def control_tick(self) -> None:
        state = WorldState(
            x=self.position.x,
            y=self.position.y,
            vx=self.velocity.x,
            vy=self.velocity.y,
            hp=int(self.player.currHP),
            max_hp=int(self.player.maxHP),
            world_width=int(self.client.world.max_tiles_x),
            world_height=int(self.client.world.max_tiles_y),
            npcs=self.npcs.copy(),
        )
        action = self.brain.decide(state)
        keys, pos, vel = self._step_physics(action)
        await self.client.client.send(
            terraria_packets.PlayerControls(
                player_id=self.player.id,
                keys=keys,
                pos=pos,
                vel=vel,
                selected_item=0,
            )
        )
        self.position, self.velocity = pos, vel
        self.player.position, self.player.velocity = pos, vel
        self._ticks += 1
        if self._ticks % 50 == 0:
            log.info(
                "AI tick %d | HP %d/%d | position %.1f, %.1f | action %s",
                self._ticks, state.hp, state.max_hp, pos.x, pos.y, action,
            )
        await asyncio.sleep(1 / max(1, min(self.config.tick_rate, 20)))
