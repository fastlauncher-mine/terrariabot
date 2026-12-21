import json
import tempfile
import unittest
from pathlib import Path

from terrariabot.learning import QLearning


class LearningTests(unittest.TestCase):
    def test_q_table_and_stats_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            learner = QLearning(str(path), epsilon=0.1)
            learner.update("surface|safe", "right", 2.0, "surface|moving")
            learner.visits["surface|safe"] = 3
            learner.explored_regions.add("2:4")
            learner.end_episode()
            learner.save()

            restored = QLearning(str(path))
            self.assertGreater(restored.q["surface|safe"]["right"], 0)
            self.assertEqual(restored.visits["surface|safe"], 3)
            self.assertIn("2:4", restored.explored_regions)
            self.assertEqual(restored.episodes, 1)
            self.assertEqual(restored.steps, 1)

    def test_loads_legacy_q_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.json"
            path.write_text(json.dumps({"state": {"left": 1.5}}), encoding="utf-8")
            learner = QLearning(str(path))
            self.assertEqual(learner.q["state"]["left"], 1.5)


if __name__ == "__main__":
    unittest.main()
