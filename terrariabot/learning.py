"""Persistent tabular Q-learning with exploration statistics."""
from __future__ import annotations

import json
import random
from pathlib import Path


class QLearning:
    def __init__(
        self,
        path: str = "terrariabot_memory.json",
        alpha: float = 0.18,
        gamma: float = 0.92,
        epsilon: float = 0.18,
        epsilon_min: float = 0.04,
        epsilon_decay: float = 0.9995,
    ) -> None:
        self.path = Path(path)
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.q: dict[str, dict[str, float]] = {}
        self.visits: dict[str, int] = {}
        self.explored_regions: set[str] = set()
        self.episodes = 0
        self.steps = 0
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            # Backward compatibility with the first Q-table-only format.
            if isinstance(data, dict) and "q" not in data:
                self.q = data
                return
            self.q = data.get("q", {})
            self.visits = data.get("visits", {})
            self.explored_regions = set(data.get("explored_regions", []))
            self.episodes = int(data.get("episodes", 0))
            self.steps = int(data.get("steps", 0))
            self.epsilon = max(self.epsilon_min, float(data.get("epsilon", self.epsilon)))
        except (OSError, ValueError, TypeError, AttributeError):
            self.q = {}
            self.visits = {}
            self.explored_regions = set()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 2,
            "q": self.q,
            "visits": self.visits,
            "explored_regions": sorted(self.explored_regions),
            "episodes": self.episodes,
            "steps": self.steps,
            "epsilon": self.epsilon,
        }
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)

    def choose(self, state: str, actions: list[str]) -> str:
        row = self.q.setdefault(state, {})
        self.visits[state] = self.visits.get(state, 0) + 1
        if random.random() < self.epsilon:
            return random.choice(actions)
        best = max(row.get(action, 0.0) for action in actions)
        return random.choice([a for a in actions if row.get(a, 0.0) == best])

    def update(self, state: str, action: str, reward: float, next_state: str) -> None:
        row = self.q.setdefault(state, {})
        current = row.get(action, 0.0)
        future = max(self.q.setdefault(next_state, {}).values(), default=0.0)
        row[action] = current + self.alpha * (reward + self.gamma * future - current)
        self.steps += 1
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def end_episode(self) -> None:
        self.episodes += 1
