from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .brain import Brain
from .client import ClientConfig, TerrariaClient
from .learning import QLearning

CONFIG_PATH = Path("config.json")


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("config.json is damaged; starting setup again.")
    print("\n=== TerrariaBot first-run setup ===")
    print("Нужен адрес мультиплеерного Terraria-сервера. В одиночный мир бот напрямую не входит.")
    host = input("Server IP/host [127.0.0.1]: ").strip() or "127.0.0.1"
    raw_port = input("Port [7777]: ").strip() or "7777"
    name = input("Bot character name [TerrariaBot]: ").strip() or "TerrariaBot"
    password = input("Server password (можно пусто): ")
    version = input("Protocol version (точная строка, например Terraria279): ").strip()
    if not version:
        raise SystemExit("Protocol version is required; check the server's Terraria release.")
    cfg = {"host": host, "port": int(raw_port), "name": name, "password": password,
           "protocol_version": version, "observe": True, "tick_rate": 10}
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved config.json. Запуск в режиме наблюдения; чтобы включить управление, укажи --control.")
    return cfg


def main() -> None:
    parser = argparse.ArgumentParser(description="TerrariaBot headless Python core")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--name")
    parser.add_argument("--password")
    parser.add_argument("--version", dest="protocol_version")
    parser.add_argument("--observe", action="store_true", help="observe only; do not send movement")
    parser.add_argument("--control", action="store_true", help="enable experimental movement controller")
    parser.add_argument("--tick-rate", type=int)
    args = parser.parse_args()

    cfg = load_config()
    for key in ("host", "port", "name", "password", "protocol_version", "tick_rate"):
        value = getattr(args, key, None)
        if value is not None:
            cfg[key] = value
    if args.observe:
        cfg["observe"] = True
    if args.control:
        cfg["observe"] = False
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    client_cfg = ClientConfig(**{k: cfg[k] for k in ClientConfig.__dataclass_fields__ if k in cfg})
    learner = QLearning()
    brain = Brain(learner)
    try:
        asyncio.run(TerrariaClient(client_cfg, brain).run())
    except KeyboardInterrupt:
        print("\nStopped.")
    except (OSError, ValueError, asyncio.TimeoutError) as exc:
        logging.error("%s", exc)
    finally:
        learner.save()


if __name__ == "__main__":
    main()
