# TerrariaBot — Python Core

Экспериментальный headless-клиент Terraria на Python. Он не использует эмуляцию клавиатуры/мыши и не требует модификации игрового клиента: подключается к **мультиплеерному серверу** по сетевому протоколу Terraria.

> Важно: это ранняя версия сетевого ядра, а не готовый универсальный автоплеер. Поддержка протокола зависит от точной версии Terraria. Сейчас реализованы транспорт, начальная последовательность входа, модель игрока/NPC, отправка базовых команд движения и простая Q-learning память. Полная декодировка карты, коллизии, инвентарные действия, добыча, крафт и боссы ещё не реализованы. В одиночный мир напрямую подключиться нельзя — нужен сервер.

## Запуск

1. Скачай `TerrariaBot.exe` из GitHub → **Actions** → последний успешный запуск **Build Windows EXE** → **Artifacts**.
2. Запусти EXE. Мастер первого запуска спросит адрес сервера, порт, имя персонажа, пароль (если есть) и строку версии протокола.
3. Оставь сервер доступным и разрешающим подключение ботов.

Можно запустить из исходников:

```powershell
py -3.11 main.py
```

Без аргументов запускается мастер настройки. Для проверки только соединения:

```powershell
py main.py --host 127.0.0.1 --port 7777 --name Bot --observe
```

## Версия протокола

Строка версии должна совпадать с той, которую ожидает сервер (обычно это `Terraria` + номер релиза). Уточни её для своей сборки сервера. Пример в мастере — только пример, не универсальное значение.

## Управление

- `--observe`: подключается и собирает доступное состояние, не отправляя команды движения.
- Без `--observe`: включает экспериментальный контроллер движения.
- `Ctrl+C`: корректное отключение.

Бот работает как отдельный сетевой клиент. Он не читает память процесса Terraria и не управляет окном игры.

## Сборка EXE

GitHub Actions автоматически собирает Windows EXE при каждом push в `main`. Бинарник публикуется как artifact сборки. Тег вида `v0.1.0` дополнительно создаёт GitHub Release с EXE.

Локально:

```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --onefile --name TerrariaBot main.py
```

## Текущая реализация

- TCP framing и Terraria packet envelope.
- Connect request, парольный challenge, назначение слота.
- Базовые пакеты Player Info, UUID, HP, Mana, Buffs, Inventory и Request World Info.
- Разбор world metadata и player/NPC updates в пределах известных структур.
- Отправка Update Player (пакет 13).
- Q-table на диске для постепенного обучения простым решениям.

## Безопасность

Пароль сервера вводится при первом запуске и хранится локально в `config.json`. Не публикуй этот файл и не коммить его. Для публичного сервера используй отдельного персонажа и сервер, где у тебя есть разрешение на подключение бота.

## Источники протокола

- [Terraria Protocol Docs — packet structure](https://jaydevelopsstuff.github.io/TerrariaProtocol/docs/networking/packet-structure.html)
- [Terraria Protocol Docs — login sequence](https://jaydevelopsstuff.github.io/TerrariaProtocol/docs/networking/login-sequence.html)
- [TShock multiplayer packet structure](https://tshock.readme.io/docs/multiplayer-packet-structure)
