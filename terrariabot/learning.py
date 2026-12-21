"""Tiny persistent tabular learner; intentionally dependency-free."""
from __future__ import annotations

import json
from pathlib import Path


class QLearning:
    def __init__(self, path: str = "terrariabot_memory.json", alpha: float = 0.15,
                 gamma: float = 0.90, epsilon: float = 0.12) -> None:
        self.path = Path(path)
        self.alpha, self.gamma, self.epsilon = alpha, gamma, epsilon
        self.q: dict[str, dict[str, float]] = {}
        self.load()

    def load(self) -> None:
        try:
            self.q = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.q = {}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.q, ensure_ascii=False, indent=2), encoding="utf-8")

    def choose(self, state: str, actions: list[str]) -> str:
        import random
        row = self.q.setdefault(state, {})
        if random.random() < self.epsilon:
            return random.choice(actions)
        best = max(row.get(a, 0.0) for a in actions)
        tied = [a for a in actions if row.get(a, 0.0) == best]
        return random.choice(tied)

    def update(self, state: str, action: str, reward: float, next_state: str) -> None:
        current = self.q.setdefault(state, {}).get(action, 0.0)
        future = max(self.q.setdefault(next_state, {}).values(), default=0.0)
        self.q[state][action] = current + self.alpha * (reward + self.gamma * future - current)
