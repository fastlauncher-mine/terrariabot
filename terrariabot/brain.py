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

    def decide(self, state: WorldState) -> str:
        npc_count = len(state.npcs or {})
        health_band = "low" if state.hp < max(20, state.max_hp // 4) else "ok"
        motion = "moving" if abs(state.vx) > 0.4 else "still"
        key = f"{health_band}:{motion}:n{min(npc_count, 3)}"
        # Until tile collision data is decoded, the controller deliberately
        # prefers short, reversible actions and avoids aggressive exploration.
        action = self.learner.choose(key, list(self.ACTIONS))
        self.last_state, self.last_action = key, action
        return action

    def reward(self, hp_before: int, hp_after: int) -> float:
        return float(hp_after - hp_before)
