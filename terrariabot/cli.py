from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .brain import Brain
from .client import ClientConfig, TerrariaBot
from .learning import QLearning

CONFIG_PATH = Path("config.json")


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("config.json is damaged; starting setup again.")
    print("\n=== TerrariaBot first-run setup ===")
    print("Бот подключается к мультиплеерному серверу. Для одиночного мира прямого подключения нет.")
    host = input("Server IP/host [127.0.0.1]: ").strip() or "127.0.0.1"
    raw_port = input("Port [7777]: ").strip() or "7777"
    name = input("Bot character name [TerrariaBot]: ").strip() or "TerrariaBot"
    password = input("Server password (можно пусто): ")
    version = input("Версия Terraria [1.4.5.5]: ").strip() or "1.4.5.5"
    cfg = {"host": host, "port": int(raw_port), "name": name, "password": password,
           "game_version": version, "observe": True, "tick_rate": 10, "starter_kit": True}
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Настройки сохранены. Первый запуск — наблюдение; для управления используй --control.")
    return cfg


def main() -> None:
    parser = argparse.ArgumentParser(description="TerrariaBot — Python AI client")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--name")
    parser.add_argument("--password")
    parser.add_argument("--game-version")
    parser.add_argument("--observe", action="store_true", help="observe only; do not send movement")
    parser.add_argument("--control", action="store_true", help="enable experimental AI movement")
    parser.add_argument("--tick-rate", type=int)
    args = parser.parse_args()

    cfg = load_config()
    overrides = {
        "host": args.host, "port": args.port, "name": args.name,
        "password": args.password, "game_version": args.game_version,
        "tick_rate": args.tick_rate,
    }
    for key, value in overrides.items():
        if value is not None:
            cfg[key] = value
    if args.observe:
        cfg["observe"] = True
    if args.control:
        cfg["observe"] = False

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    client_cfg = ClientConfig(**{k: cfg[k] for k in ClientConfig.__dataclass_fields__ if k in cfg})
    learner = QLearning()
    try:
        asyncio.run(TerrariaBot(client_cfg, Brain(learner)).run())
    except KeyboardInterrupt:
        print("\nStopped.")
    except (OSError, ValueError, asyncio.TimeoutError, RuntimeError) as exc:
        logging.error("%s", exc)
    finally:
        learner.save()


if __name__ == "__main__":
    main()
