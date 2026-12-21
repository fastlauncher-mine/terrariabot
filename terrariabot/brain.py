"""Exploration and threat-aware controller backed by persistent Q-learning."""
from __future__ import annotations

from dataclasses import dataclass, field

from .learning import QLearning


@dataclass
class WorldState:
    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    hp: int = 100
    max_hp: int = 100
    world_width: int = 0
    world_height: int = 0
    npcs: dict[int, tuple[float, float, int]] = field(default_factory=dict)
    loaded_tiles: int = 0
    grounded: bool = False


class Brain:
    ACTIONS = ("idle", "left", "right", "jump_left", "jump_right", "attack")

    def __init__(self, learner: QLearning) -> None:
        self.learner = learner
        self.last_state: str | None = None
        self.last_action = "idle"
        self.last_hp = 100
        self.last_position: tuple[float, float] | None = None
        self.last_region: tuple[int, int] | None = None
        self.visited_regions: set[tuple[int, int]] = set()
        self.ticks = 0
        self.patrol_direction = 1
        self.last_npc_count = 0
        self.last_tiles = 0

    @staticmethod
    def _region(x: float, y: float) -> tuple[int, int]:
        # 320 px = 20 tiles; coarse enough to generalize between nearby screens.
        return int(x // 320), int(y // 320)

    def _state_key(self, state: WorldState) -> str:
        hp_ratio = state.hp / max(1, state.max_hp)
        health = "critical" if hp_ratio < 0.25 else "hurt" if hp_ratio < 0.60 else "healthy"
        nearby = []
        for nx, ny, _target in state.npcs.values():
            dx, dy = nx - state.x, ny - state.y
            if dx * dx + dy * dy < 420 * 420:
                nearby.append((dx, dy))
        threat = "none" if not nearby else "close" if min(x*x+y*y for x,y in nearby) < 180*180 else "near"
        layer = "sky" if state.y < 1200 else "surface" if state.y < 4000 else "cavern"
        motion = "moving" if abs(state.vx) > 0.4 else "still"
        region = self._region(state.x, state.y)
        return f"{health}|{threat}|{layer}|{motion}|r{region[0]}:{region[1]}"

    def decide(self, state: WorldState) -> str:
        self.ticks += 1
        key = self._state_key(state)
        region = self._region(state.x, state.y)
        region_key = f"{region[0]}:{region[1]}"
        is_new_region = region_key not in self.learner.explored_regions
        self.learner.explored_regions.add(region_key)

        if self.last_state is not None:
            reward = 0.02
            # Survival is more important than wandering into a crowd.
            reward += max(-30.0, min(30.0, float(state.hp - self.last_hp) * 2.0))
            if state.hp <= 0 < self.last_hp:
                reward -= 100.0
                self.learner.end_episode()
            if region != self.last_region:
                reward += 2.0 if is_new_region else 0.25
            if state.loaded_tiles > self.last_tiles:
                reward += min(2.0, (state.loaded_tiles - self.last_tiles) / 250.0)
            if self.last_position is not None:
                dx = state.x - self.last_position[0]
                dy = state.y - self.last_position[1]
                # Small reward for actual movement; penalize repeated wall-sticking.
                moved = abs(dx) + abs(dy)
                reward += 0.03 if moved > 8 else -0.02
            if state.hp < max(20, state.max_hp // 5):
                reward -= 0.15
            self.learner.update(self.last_state, self.last_action, reward, key)

        self.last_state = key
        self.last_hp = state.hp
        self.last_position = (state.x, state.y)
        self.last_region = region
        self.last_tiles = state.loaded_tiles

        threats = []
        for npc_id, (nx, ny, target) in state.npcs.items():
            dx, dy = nx - state.x, ny - state.y
            distance_sq = dx * dx + dy * dy
            if distance_sq < 500 * 500:
                threats.append((distance_sq, dx, dy, target))

        if threats:
            distance_sq, dx, dy, target = min(threats, key=lambda item: item[0])
            # Avoid walking into enemies at critical health.
            if state.hp < max(20, state.max_hp // 5) and distance_sq < 260 * 260:
                action = "jump_left" if dx > 0 else "jump_right"
            elif distance_sq < 230 * 230:
                action = "attack"
            elif dx < -24:
                action = "left"
            elif dx > 24:
                action = "right"
            else:
                action = "attack"
        else:
            actions = ("idle", "left", "right", "jump_left", "jump_right")
            action = self.learner.choose(key, list(actions))
            if self.ticks % 80 == 0:
                self.patrol_direction *= -1
            if action == "idle" and self.ticks % 12 == 0:
                action = "right" if self.patrol_direction > 0 else "left"

        self.last_action = action
        return action
