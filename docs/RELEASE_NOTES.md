# OptimaProj 1.0.1

Каталог персонажів Genshin Impact і покрокова текстова гра: віконний застосунок (PyQt6)
і консольна версія. Python на комп'ютері користувача **не потрібен**.

## Що завантажити

| Система | Файл | Як запустити |
|---|---|---|
| Windows 10/11 (x64) | `OptimaProj-1.0.1-windows-x64.zip` | Розпакувати → `OptimaProj\OptimaProj.exe` (папка `_internal` має лежати поруч). SmartScreen: «Докладніше» → «Виконати все одно» |
| macOS 12+ (Apple Silicon) | `OptimaProj-1.0.1-macos-arm64.zip` | Розпакувати → перетягнути `OptimaProj.app` у «Програми». Перший запуск: правий клік → «Відкрити» → «Відкрити» (застосунок не підписаний) |
| Linux x64 (glibc 2.35+) | `OptimaProj-1.0.1-linux-x64.zip` | Розпакувати → `./OptimaProj/OptimaProj` |
| Будь-яка ОС з Python 3.11+ | `optimaproj-1.0.1-py3-none-any.whl` | `pipx install "optimaproj[gui] @ <шлях до .whl>"` → `optimaproj-gui`, `optimaproj` |

У кожному архіві є дві програми:

* `OptimaProj` — вікно з картками персонажів і консоллю гри.
* `optimaproj-cli` — консольна версія без Qt (`optimaproj-cli --chars --offline`, `--help`).

`SHA256SUMS.txt` містить контрольні суми, `screenshot-*.png` — знімки, які зробили самі зібрані
програми під час перевірки в CI.

## Перший запуск

Публічне API (genshin.jmp.blue) іноді недоступне. Тоді програма пропонує офлайн-режим
із вбудованими зразками. Його можна ввімкнути одразу параметром `--offline`.

Сейви, автосейв і кеш портретів зберігаються в системних теках
(`%LOCALAPPDATA%\OptimaProj`, `~/Library/Application Support/OptimaProj`, `~/.local/share/optimaproj`).
Оновлення чи видалення програми їх не зачіпає.

Повна документація: [README](https://github.com/MishaHmilenko/optimaProj#readme),
[дизайн-документ](https://github.com/MishaHmilenko/optimaProj/blob/main/DESIGN.md).
