"""Simple conservative controller over the network-observed state."""
from __future__ import annotations

from dataclasses import dataclass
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
    npcs: dict[int, tuple[float, float, int]] | None = None


class Brain:
    ACTIONS = ("idle", "left", "right", "jump_left", "jump_right", "attack")

    def __init__(self, learner: QLearning) -> None:
        self.learner = learner
        self.last_state = "unknown"
        self.last_action = "idle"
        self.last_hp = 100
        self.ticks = 0
        self.patrol_direction = 1

    def decide(self, state: WorldState) -> str:
        npc_count = len(state.npcs or {})
        health_band = "low" if state.hp < max(20, state.max_hp // 4) else "ok"
        motion = "moving" if abs(state.vx) > 0.4 else "still"
        key = f"{health_band}:{motion}:n{min(npc_count, 3)}"
        # Learn from the observed health delta between consecutive decisions.
        reward = float(state.hp - self.last_hp)
        self.learner.update(self.last_state, self.last_action, reward, key)
        self.last_hp = state.hp
        self.last_state = key
        self.ticks += 1

        # Prefer nearby NPCs; tile collision/pathfinding is not available yet.
        candidates = []
        for npc_id, npc in (state.npcs or {}).items():
            nx, ny, _target = npc
            dx, dy = nx - state.x, ny - state.y
            candidates.append((dx * dx + dy * dy, dx, dy))
        if candidates:
            distance_sq, dx, dy = min(candidates, key=lambda item: item[0])
            if distance_sq < 230 * 230:
                action = "attack"
            elif dx < -24:
                action = "left"
            elif dx > 24:
                action = "right"
            else:
                action = "attack"
        else:
            # Slow reversible patrol while no threat is visible.
            if self.ticks % 50 == 0:
                self.patrol_direction *= -1
            action = "right" if self.patrol_direction > 0 else "left"

        self.last_action = action
        return action

    def reward(self, hp_before: int, hp_after: int) -> float:
        return float(hp_after - hp_before)
