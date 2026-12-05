# Дизайн-документ програмного забезпечення (SDD)

## «Каталог персонажів і текстова гра» — OptimaProj

| | |
|---|---|
| Автор | Хміленко М. |
| Дата | 05.12.2026 |
| Версія документа | 2.0 — фінальна (практичне 18) |
| Версія програми | 1.0.2 — <https://github.com/MishaHmilenko/optimaProj/releases/tag/v1.0.2> |
| Репозиторій | <https://github.com/MishaHmilenko/optimaProj> |
| Мова / середовище | Python 3.11+; PyQt6 — графічний інтерфейс; pytest — тести; PyInstaller — збірка |
| Шаблон | Software Design Document (<https://gist.github.com/jrocha-dev/f080ced4a139ab3972500fbf469b9e49>) |

## Зміст

- [1 Вступ](#1-вступ)
- [2 Огляд системи](#2-огляд-системи)
- [3 Архітектура системи](#3-архітектура-системи)
- [4 Дизайн даних](#4-дизайн-даних)
- [5 Дизайн компонентів](#5-дизайн-компонентів)
- [6 Дизайн інтерфейсу користувача](#6-дизайн-інтерфейсу-користувача)
- [7 Матриця вимог](#7-матриця-вимог)
- [8 Додатки](#8-додатки)

## 1 Вступ

### 1.1 Призначення

Документ описує устрій застосунку OptimaProj: архітектуру, дані, компоненти, інтерфейси
користувача, правила гри та спосіб розгортання. Він слугує фінальним звітом навчального проєкту
(практичні 13–18) і довідником для розробника, який розширюватиме код.

Аудиторія: викладач (перевірка відповідності технічному завданню, розділ 7), розробники
(розділи 3–5, 8.1–8.2) і користувачі (розділ 6 і 8.2 — встановлення та керування).

### 1.2 Обсяг

Застосунок об'єднує дві теми курсу в одній програмі з двома інтерфейсами (консоль і вікно):

* **Каталог персонажів** — персонажі з відкритого API Genshin Impact (<https://genshin.jmp.blue>)
  або створені користувачем; загальна інформація, характеристики, посилання на графіку, портрети
  з локальним кешем, картки у вікні.
* **Текстова гра** — покроковий бій команди користувача проти ворогів із повною математикою
  (шкода, броня, резист, крити, статус-ефекти, швидкість), історією кроків, сейвами й продовженням
  з останнього сейву.

**Цілі проєкту**

1. Єдиний розширюваний командний інтерфейс для всіх режимів; нова команда чи категорія команд
   додається без редагування фасаду (Open/Closed).
2. Повна відокремленість бізнес-логіки (`core`, `services`, `data`) від способу показу: консоль
   і вікно працюють поверх тих самих шарів.
3. Робота без мережі: офлайн-зразки, кеш відповідей API й портретів.
4. Надійне збереження: атомарний запис, резервна копія, автосейв, міграція старих форматів.
5. Тестованість: увесь CLI і ViewModels вікна проганяються в тестах без терміналу й без Qt.
6. Готові до запуску програми для Windows, macOS і Linux.

**Переваги для користувача**: одна програма для перегляду бази персонажів і гри ними; не потрібно
нічого встановлювати (архів із релізу); прогрес не губиться (автосейв і `continue`).

**Поза межами цієї версії**: мережева гра й кілька гравців, інсталятори MSI/DMG і магазини
застосунків, підпис коду, графічне поле бою з анімацією (бій у вікні показується як консоль —
так вимагає завдання).

### 1.3 Структура документа

Розділи 1–8 відповідають шаблону SDD. Детальні описи, написані на кожному етапі курсу, увійшли до
розділу 5 (компоненти) і додатків:

| Етап курсу | Де описано |
|---|---|
| Практичне 13 — командний інтерфейс | 5.3, 6.2 |
| Практичне 14 — бізнес-логіка | 5.1 |
| Практичне 15 — постійність даних | 4.2, 5.2 |
| Практичне 16 — графічний інтерфейс | 5.4, 6.3–6.4 |
| Практичне 17 — розгортання | 8.2 |
| Практичне 18 — фіналізація | 1–3, 4.3, 6, 7, 8.4 |

### 1.4 Джерела

* Genshin Impact API (genshin.jmp.blue) — <https://genshin.jmp.blue>, документація ендпоінтів
  `/characters`, `/characters/<slug>`, `/characters/<slug>/<image>`, `/weapons`.
* Шаблон SDD — <https://gist.github.com/jrocha-dev/f080ced4a139ab3972500fbf469b9e49>.
* E. Gamma та ін., «Design Patterns» (GoF) — патерни Strategy, Command, Memento, State, Observer,
  Facade, Mediator, Builder, Visitor, Prototype, Adapter (див. також `PATTERNS.md`,
  `BEHAVIORAL_PATTERNS.md`).
* Документація PyQt6 / Qt 6, PyInstaller, Python Packaging User Guide (`pyproject.toml`).
* Методичні вказівки практичних 13–18 курсу.

### 1.5 Терміни та скорочення

| Термін | Значення |
|---|---|
| Каталог | Персонажі, предмети й здібності, якими володіє користувач (зберігаються в сейві) |
| База | Віддалена база персонажів genshin.jmp.blue (або офлайн-зразки в `samples/genshin`) |
| Slug | Ідентифікатор персонажа в базі, напр. `albedo` |
| Профіль (`CharacterProfile`) | Вхідна модель персонажа з API або з JSON-файлу користувача |
| Бій (`Battle`) | Один покроковий поєдинок команди проти ворогів |
| Крок (turn) | Одна дія одного учасника; порядок визначає шкала швидкості |
| DoT | Damage over time — періодична шкода від статус-ефекту (горіння, отрута) |
| Сейв / слот | Файл збереження `<data>/saves/<slot>.json`; `autosave` — автоматичний слот |
| ViewModel | Модель представлення вікна без залежності від Qt (MVVM) |
| CLI / GUI | Командний / графічний інтерфейс |
| DTO | Data Transfer Object — сирі дані відповіді API |
| CI | Безперервна інтеграція (GitHub Actions) |

## 2 Огляд системи

Додаток поєднує дві теми курсу:

* **Тема 1 — каталог персонажів.** Персонажі завантажуються з відкритої бази Genshin Impact
  (<https://genshin.jmp.blue>, або з локальних зразків у режимі `--offline`) чи створюються
  користувачем через діалог. Для кожного персонажа показується загальна інформація,
  характеристики, таланти, спорядження та **посилання на графіку** (іконка, картка, сплеш-арт).
* **Тема 2 — текстова гра.** Персонажі з каталогу формують команду й вирушають у покроковий бій
  проти інших персонажів (з каталогу або випадкових із бази). Стан бою можна зберегти й
  продовжити, результати накопичуються в історії.

Додатково в проєкті є текстовий редактор структурованих документів (режим `--text`,
попередні практичні) і консольний файловий менеджер FileMan (практичне 12, `files.py`).

**Як користувач працює з системою.** Програма запускається вікном (`OptimaProj`) або в консолі
(`optimaproj-cli`, `python3 main.py --chars`). У каталозі користувач переглядає базу, завантажує
портрети, додає персонажів до свого каталогу чи створює власних через діалог. У грі обирає команду
й ворогів, ходить по кроках (атака, навичка, лікування, захист), переглядає історію, зберігає бій
у слот і пізніше продовжує з останнього сейву. Після кожної зміни спрацьовує автосейв.

**Контекст системи:**

```mermaid
flowchart LR
    U(["Користувач"]) -->|вікно / консоль| APP["OptimaProj"]
    APP -->|HTTPS JSON, PNG/WEBP| API[("genshin.jmp.blue")]
    APP -->|офлайн-режим| SMP[("samples/genshin")]
    APP <-->|JSON, PNG| FS[("Тека даних і кешу користувача")]
    GH["GitHub Releases"] -->|архіви збірок| U
```

**Стан на момент здачі.** Усі вимоги технічного завдання виконано (розділ 7). Випуск 1.0.2 містить
готові програми для трьох ОС; 446 автоматичних тестів проходять у CI на Windows, macOS і Linux.

## 3 Архітектура системи

### 3.1 Архітектурний дизайн

Шарувата архітектура; залежності спрямовані лише всередину (стрілка = «залежить від»):

```mermaid
flowchart LR
    subgraph UI["Користувацький інтерфейс"]
        CLI["cli/ (консоль)"]
        FM["fileman/ (TUI)"]
        GUI["gui/ (PyQt6, MVVM)"]
    end
    SVC["services/<br/>GenshinService, Mapper,<br/>CharacterSheetBuilder"]
    DATA["data/<br/>SaveRepository, BattleRepository,<br/>ResultsRepository"]
    CORE["core/<br/>game (Character, Battle, Game…)<br/>text (документи)"]
    INFRA["infra/<br/>HTTP + кеш, ImageCache, AppPaths,<br/>Genshin API, DTO, IRenderer"]

    CLI --> SVC & DATA & CORE & INFRA
    FM --> CORE
    GUI --> CLI & SVC & DATA
    SVC --> CORE & INFRA
    DATA --> CORE & INFRA
    CORE --> INFRA
```

| Пакет | Відповідальність |
|---|---|
| `core/game` | **Бізнес-логіка гри** (розділ 5.1): формули шкоди, статус-ефекти, шкала швидкості, кроки й історія, `Battle`, ШІ ворогів, `GameConfig`, `CharacterProfile`; посередник `Game`, команди/undo, події |
| `core/text` | Структуровані документи (будівельник, фабрики форматів, прототипи, відвідувачі) |
| `infra` | HTTP-клієнти (і кеш відповідей), клієнт API та DTO, `ImageCache`, `AppPaths`, атомарний запис файлів, **контракт представлення `IRenderer`/`IRenderable`** |
| `services` | Фасад над базою (`GenshinService` з кешем), DTO → `CharacterProfile`, `CharacterCard` для GUI, лист персонажа |
| `data` | JSON: слоти сейвів (каталог + бій), документ, результати, `GameConfig`, кастомні профілі персонажів (розділ 5.2) |
| `cli` | Консольний інтерфейс (розділ 5.3) |
| `gui` | Графічний інтерфейс (розділ 5.4): ViewModels без Qt + Views на PyQt6 |
| `fileman` | Повноекранний файловий менеджер (практичне 12) |

### 3.2 Опис декомпозиції

Об'єктно-орієнтована декомпозиція: кожна підсистема експортує невелику кількість класів-фасадів,
через які з нею працюють інші шари.

| Підсистема | Ключові класи (вхідні точки) | Кому надає послуги | Детально |
|---|---|---|---|
| Бізнес-логіка гри | `Battle`, `CombatRules`, `Timeline`, `EnemyAI`, `Character`, `GameConfig`, `CharacterProfile` | CLI, `data` | 5.1 |
| Каталог (сервіси) | `GenshinService`, `GenshinMapper`, `CharacterCardFactory`, `CharacterSheetBuilder` | CLI, GUI | 5.1.7 |
| Постійність | `SaveRepository`, `BattleRepository`, `ResultsRepository`, `ProfileRepository`, `ImageCache`, `CachingHttpClient`, `AppPaths` | CLI, сервіси | 5.2 |
| Командний інтерфейс | `CLI` (фасад), `ICommandStrategy`, `Command`, `CharactersContext`, `Autosaver`, `IConsole`, `IRenderer` | користувач, GUI | 5.3 |
| Графічний інтерфейс | `CatalogViewModel`, `GameViewModel`, `GuiConsole`, `MainWindow` | користувач | 5.4 |
| Розгортання | `scripts/build_release.py`, `infra/resources.py`, `infra/version.py`, workflows | розробник, CI | 8.2 |

**Як підсистеми взаємодіють.** Вікно не дублює логіку консолі: `GameViewModel` виконує ті самі
команди CLI через `GuiConsole` (реалізацію `IConsole`, що пише у текстове поле). Тому кожна дія у
вікні проходить той самий шлях, що й у терміналі. Приклад — кнопка «Атака» під час бою:

```mermaid
sequenceDiagram
    actor U as Користувач
    participant V as GameView (Qt)
    participant VM as GameViewModel
    participant C as CLI (фасад)
    participant S as BattleStrategy
    participant B as Battle
    participant A as Autosaver
    participant R as SaveRepository
    U->>V: натискає «Атака»
    V->>VM: execute("attack")
    VM->>C: exec_command("attack")
    C->>S: AttackCommand.execute(args)
    S->>B: attack(target)
    B->>B: CombatRules.resolve(), Timeline.advance()
    B-->>S: Turn (записи дій)
    S-->>C: вивід через IRenderer → GuiConsole
    C->>A: on_command (Observer)
    A->>R: autosave, якщо стан змінився
    VM-->>V: refresh() → події Event (режим, сейви)
```

Каталог у вікні працює аналогічно: `CatalogViewModel` звертається до `GenshinService` у фоновому
потоці (`QThreadPool`), сервіс бере дані з кешу або API, `GenshinMapper` перетворює DTO на
`CharacterProfile`, а `CharacterCardFactory` — на картку з портретом із `ImageCache`.

### 3.3 Обґрунтування архітектури

* **Шарувата архітектура з залежностями всередину.** Ядро (`core`) нічого не знає про консоль,
  вікно, файли чи мережу, тому його легко тестувати й повторно використовувати. Ціна —
  додаткові інтерфейси (`IRenderer`, `IConsole`, `IHttpClient`), але саме вони дозволили додати
  GUI в практичному 16 без змін у бізнес-логіці.
* **GUI поверх CLI, а не паралельна реалізація.** Розглядався варіант, де вікно напряму викликає
  `Battle` і репозиторії. Відхилено: довелося б дублювати розбір команд, діалоги й автосейв, і дві
  копії логіки почали б розходитися. Через `GuiConsole` вікно отримує всі команди «безкоштовно»,
  а консоль гри у вікні й так є вимогою завдання.
* **MVVM для вікна.** ViewModels не імпортують Qt, тому 15 тестів ViewModels працюють без дисплея,
  а Qt-шар лише прив'язує віджети до подій (`Event`).
* **Стратегії команд (Strategy) замість великого `if/elif`.** Нова категорія команд — новий клас,
  фасад `CLI` не змінюється (Open/Closed).
* **JSON-файли замість БД.** Дані одного гравця невеликі; JSON читається людиною, не потребує
  сервера й легко мігрується між версіями (`version` у сейві). SQLite розглядався, але не дає
  переваг для одного файлу сейву й ускладнює ручну перевірку.
* **Кеш портретів на диску + кеш відповідей API.** Зменшує кількість запитів до сервера (вимога
  практичного 15) і дає змогу працювати, коли API недоступне (stale-if-error, офлайн-зразки).
* **PyQt6 замість tkinter.** Qt дає прокручувані списки композитних віджетів, фонові потоки й
  однаковий вигляд на трьох ОС; tkinter у середовищі розробки був недоступний.
* **PyInstaller onedir замість інсталятора.** Архів «розпакуй і запусти» не потребує прав
  адміністратора; onefile відхилено через повільний старт (розпакування Qt при кожному запуску).

## 4 Дизайн даних

### 4.1 Опис даних (основні сутності)

* `CharacterData` — ім'я, HP/макс. HP, броня, атака, резист, швидкість, шанс і бонус крита, титул,
  стихія (vision), тип зброї, рідкісність, регіон, опис, `slug` у базі, **`images: dict[str, str]`** — посилання на графіку.
* `CharacterProfile` — вхідна модель персонажа з API чи кастомного файлу (розділ 5.1.7).
* `ItemData` — назва, бонуси до характеристик, тип зброї, рідкісність, опис, `images`.
* `BattleResult` — підсумок, кількість кроків, команда, вороги, ті, хто вижив, завдана/отримана шкода, час.
* `Turn` / `ActionRecord` — історія бою: хто, коли (час на шкалі), що зробив, кому, скільки, розкладка шкоди.

### 4.2 Файли, які створює додаток

| Файл (за замовчуванням, `<data>`/`<cache>` — розділ 5.2.2) | Вміст | Команди |
|---|---|---|
| `<data>/saves/<slot>.json` | Сейв: каталог користувача й незавершений бій | `save`, `load`, `saves`, `--load` |
| `<data>/saves/autosave.json` | Автосейв після кожної зміни | `continue`, `--continue` |
| `<data>/saves/results.json` | Історія завершених боїв | `game results` |
| `<cache>/images/…` | Портрети персонажів + `index.json` | `db images`, `db card`, `db cache` |
| `<cache>/api/*.json` | Кеш відповідей API (онлайн) | автоматично |
| `config/game.json` | Правила гри (`GameConfig`) — читається, не змінюється | `--config`, `game config` |
| `samples/profiles/*.json` | Кастомні персонажі (вхідні дані) | `import <file>` |

Розташування змінюється опціями `--home DIR` (усе в одній теці) або `--saves DIR`.

### 4.3 Словник даних

| Сутність / поле | Тип | Допустимі значення | Опис |
|---|---|---|---|
| `CharacterData.name` | `str` | непорожній | Ім'я персонажа |
| `CharacterData.max_health`, `health` | `int` | `0 ≤ health ≤ max_health`, `max_health > 0` | Здоров'я |
| `CharacterData.attack_power` | `int` | ≥ 0 | Атака (ATK) |
| `CharacterData.armor` | `int` | ≥ 0 | Плоский захист |
| `CharacterData.resist` | `float` | 0 … 1 | Частка шкоди, що ігнорується після броні |
| `CharacterData.speed` | `int` | > 0 (100 = одна дія за крок) | Швидкість на шкалі ходів |
| `CharacterData.crit_chance` / `crit_damage` | `float` | 0 … 1 / ≥ 0 (за замовч. 0.5) | Шанс і бонус критичного удару |
| `CharacterData.title`, `vision`, `weapon_type`, `nation`, `description` | `str` | — | Описові поля з бази |
| `CharacterData.rarity` | `int` | 0, 4, 5 | Зірки рідкісності |
| `CharacterData.slug` | `str` | slug бази або `""` | Зв'язок із базою (для портретів) |
| `CharacterData.images` | `dict[str, str]` | ключі `icon-big`, `card`, `gacha-splash`… | Посилання на графіку |
| `ItemData.stat_modifiers` | `dict[str, int]` | ключі полів характеристик | Бонуси предмета |
| `ItemData.granted_ability_name` | `str \| None` | ім'я здібності | Здібність, яку дає предмет |
| `ActionRecord` | запис | — | Хто, коли (час на шкалі), дія, ціль, шкода/лікування, розкладка формули |
| `BattleResult.outcome` | `Outcome` | `victory`, `defeat`, `fled` | Підсумок бою |
| Сейв `version` | `int` | 3 (1–2 мігруються) | Версія формату сейву (5.2.4) |
| Сейв `catalog` | об'єкт | персонажі, предмети, здібності | Каталог користувача |
| Сейв `battle` | об'єкт \| `null` | стан `Battle` | Незавершений бій |
| `index.json` кешу портретів | об'єкт | slug → файл, тип, розмір, час доступу | Індекс `ImageCache` (LRU) |

## 5 Дизайн компонентів

Нижче — детальний опис кожного компонента в тому вигляді, у якому його спроєктовано на
відповідному етапі курсу: класи, алгоритми, формули, формати та способи розширення.

### 5.1 Бізнес-логіка (практичне 14)

Бізнес-логіка — це правила гри та перетворення даних про персонажів. Вона живе в `core/game`
(правила) і `services` (підготовка даних для інтерфейсу) і **не має посилань** на CLI, файли чи мережу.
Зовнішній світ підключається через вузькі моделі й інтерфейси: `CharacterProfile` на вході,
`GameConfig` з шару постійності, `IRenderable`/`CharacterCard` на виході, `Game` + спостерігачі для подій.

#### 5.1.1 Структура ядра

```mermaid
classDiagram
    direction LR
    class GameConfig {
        turn_length
        base_speed
        max_resist
        magic_resist_factor
        defend_multiplier
        heal_ratio
        talent_multipliers
        talent_cooldowns
        ai_ability_chance
    }
    class CombatRules {
        +resolve(Hit, armor, resist, defending) DamageReport
        +heal_amount(attack)
    }
    class Hit {
        amount
        damage_type
        armor_penetration
        resist_penetration
        crit_chance
        crit_damage
    }
    class DamageReport {
        raw
        crit
        blocked_by_armor
        resisted
        reduced_by_defend
        final
    }
    class Character {
        base: CharacterData
        effects
        cooldowns
        +attack_power/armor/resist/speed (effective)
        +make_hit()
        +take_hit()
    }
    class StatusEffect {
        name
        duration
        +modifiers()
        +on_action_start()
    }
    class Ability {
        damage_type
        cooldown
        +use()
    }
    class Battle {
        heroes
        enemies
        history: Turn[]
        +start()
        +attack()
        +use_ability()
        +heal()
        +defend()
        +flee()
        +result()
    }
    class Timeline {
        +peek()
        +advance()
        +upcoming(n)
    }
    class Turn {
        number
        records: ActionRecord[]
    }
    class EnemyAI {
        +decide() Decision
    }
    class Game {
        <<mediator, command invoker, subject>>
    }
    class CharacterProfile {
        name
        stats
        element
        talents
        abilities
        images
    }
    class ProfileBuilder {
        +build(profile) Character
    }

    Battle --> GameConfig
    Battle --> CombatRules
    Battle --> Timeline
    Battle o-- "*" Turn
    Battle --> EnemyAI
    Battle --> Game
    Battle o-- "*" Character
    Character --> CombatRules
    Character o-- "*" StatusEffect
    Character o-- "*" Ability
    CombatRules ..> Hit
    CombatRules ..> DamageReport
    StatusEffect <|-- StatModifier
    StatusEffect <|-- DamageOverTime
    StatusEffect <|-- HealOverTime
    StatusEffect <|-- Stun
    Ability <|-- TalentAbility
    Ability <|-- PowerStrike
    Ability <|-- Fireball
    Ability <|-- HealingLight
    ProfileBuilder ..> CharacterProfile
    ProfileBuilder ..> Character
```

Відповідність схемі з практичного: центральний клас гри — це **`Battle`** (він завантажує `GameConfig`,
запускає основний цикл кроків і віддає стан для збереження), а `Game` лишився посередником, через який
проходять усі дії (команди з undo, події для спостерігачів). Крок — клас **`Turn`** зі списком
**`ActionRecord`**, що дає історію бою й підрахунок порядку/кількості дій. Вхідна модель персонажа —
**`CharacterProfile`** (з API або з файлу).

#### 5.1.2 Характеристики персонажа

| Характеристика | Поле | Значення | Звідки береться |
|---|---|---|---|
| Health | `max_health`, `health` | > 0 | профіль / генератор |
| Damage | `attack_power` (ATK) | ≥ 0 | профіль / генератор |
| Armor (flat defense) | `armor` | ≥ 0 | профіль / генератор / предмети |
| Resist | `resist` | 0 … 1 (частка) | профіль / генератор |
| Speed | `speed` | > 0, 100 = 1 дія за крок | профіль / генератор |
| Crit | `crit_chance`, `crit_damage` | 0 … 1; +50 % за замовчуванням | профіль / генератор |

Базові значення зберігаються в `CharacterData` (предмети змінюють їх назавжди). Під час бою діють
**ефективні** значення — базові з урахуванням статус-ефектів (5.1.4).

#### 5.1.3 Формули шкоди

Атакувальник формує удар `Hit` з такими параметрами: сира шкода $R$, тип шкоди, пробиття броні
$p_a\in[0,1]$, пробиття резисту $p_r$, а також власні шанс крита $c$ і бонус крита $C_d$.
Ціль має броню $A$, резист $r$ і може бути в захисті. Константи беруться з `GameConfig`:
$\rho_{max}=0.9$, $k_m=1.5$, $d=0.5$.

**Крит** (з імовірністю $c$):

$$R' = \begin{cases} R\,(1 + C_d), & \text{крит} \\ R, & \text{інакше}\end{cases}$$

**Фізична шкода.** Спочатку броня, потім резист:

$$A' = \operatorname{round}\big(A\,(1-p_a)\big), \qquad T = R' - A'$$

$$T \le 0 \;\Rightarrow\; \text{броня повністю перекрила удар, } F = 0$$

$$\rho = \operatorname{clamp}(r - p_r,\; 0,\; \rho_{max}), \qquad F = \left\lfloor T\,(1-\rho)\cdot D \right\rfloor$$

**Магічна (стихійна) шкода** ігнорує броню, але резист проти неї працює в $k_m$ разів сильніше:

$$\rho_m = \operatorname{clamp}(r\cdot k_m - p_r,\; 0,\; \rho_{max}), \qquad F = \left\lfloor R'\,(1-\rho_m)\cdot D \right\rfloor$$

**Чиста шкода** ігнорує і броню, і резист: $F = \lfloor R' \cdot D\rfloor$.

Тут $D = d$, якщо ціль у захисті (`defend`), інакше $D = 1$. Бафи й дебафи впливають на формулу через
ефективні $R$ (ATK), $A$ і $r$ — окремі множники не потрібні.

Результат кожного удару — `DamageReport` з розкладкою: сира шкода, крит, скільки заблокувала броня,
скільки поглинув резист, скільки зняв захист і підсумок. Саме цей рядок видно в історії, наприклад
`30 physical -10 armor -5 resist = 15`.

Приклади (перевірені тестами `tests/test_business_logic.py`):

| Удар | A | r | Результат |
|---|---|---|---|
| фізичний 30 | 10 | 0 | 20 |
| фізичний 30 | 10 | 0.25 | ⌊20·0.75⌋ = 15 |
| фізичний 10 | 15 | 0.5 | 0 (броня перекрила) |
| фізичний 25 | 0 | 0.95 | ⌊25·0.1⌋ = 2 (кап 90 %) |
| магічний 40 | 50 | 0.2 | ⌊40·(1−0.3)⌋ = 28 |
| магічний 40, $p_r=0.2$ | 0 | 0.2 | ⌊40·0.9⌋ = 36 |
| фізичний 30, $p_a=0.5$ | 20 | 0 | 30 − 10 = 20 |
| фізичний 31, захист | 1 | 0 | ⌊30·0.5⌋ = 15 |
| фізичний 20, крит +50 % | 5 | 0 | 30 − 5 = 25 |

**Лікування:**

$$H = \min\big(\max(H_{min},\ \operatorname{round}(ATK\cdot h)),\ HP_{max}-HP\big), \qquad H_{min}=10,\ h=0.5$$

Базове лікування має кулдаун 2 дії; лікування на повному HP заборонене й хід не витрачає.

#### 5.1.4 Дії та здібності

| Дія | Тип | Сира шкода / ефект | Кулдаун* |
|---|---|---|---|
| `attack` | фізична | $R = ATK$ | — |
| `heal` | лікування | формула з 5.1.3 | 2 |
| `defend` | стійка | $D = 0.5$ до початку наступної власної дії | — |
| Power Strike | фізична | $R = ATK + bonus$, $p_a = 0.5$ | 1 |
| Fireball | магічна | $R = damage$ + Burn ($\lfloor damage/5\rfloor$ за дію, 2 дії) | 2 |
| Healing Light | лікування | фіксована кількість, на себе або союзника | 2 |
| Талант: normal attack | фізична | $R = ATK \cdot 1.0$ | 0 |
| Талант: elemental skill | магічна | $R = ATK \cdot 1.5$ + ефект стихії | 2 |
| Талант: elemental burst | магічна | $R = ATK \cdot 2.5$ + посилений ефект стихії | 4 |

\* Кулдаун $N$ означає, що наступні $N$ власних дій персонажа цю здібність використати не можна.
Множники й кулдауни талантів задаються в `GameConfig`.

**Статус-ефекти.** Тривалість рахується в діях персонажа-носія. Повторне накладення ефекту з тим самим
ім'ям оновлює тривалість, а не складається. Усі модифікатори характеристик рахуються однією формулою:

$$stat_{eff} = \max\Big(0,\ \big(stat_{base} + \textstyle\sum flat\big)\cdot\big(1 + \sum percent\big)\Big)$$

Ефекти стихій (застосовуються навичками й ультами талантів, ульта дає +1 до тривалості):

| Стихія | Ефект | Дія | Тривалість |
|---|---|---|---|
| Pyro | Burn | DoT: $\operatorname{round}(0.3\,ATK)$ магічної шкоди на початку кожної дії цілі | 2 |
| Dendro | Poison | DoT: $\operatorname{round}(0.2\,ATK)$ магічної шкоди | 3 |
| Hydro | Wet | resist −0.15 (абсолютно) | 2 |
| Cryo | Chill / Frozen | speed −30 %; ульта — **Stun** (пропуск 1 дії) | 2 / 1 |
| Electro | Shock | armor −30 % | 2 |
| Anemo | Swirl | resist −0.10 | 2 |
| Geo | Crystallize | **на себе**: armor +30 % | 2 |

Шкода від DoT проходить через ту саму формулу з 5.1.3 (магічна, отже враховує резист ×1.5 і захист).

#### 5.1.5 Порядок дій: швидкість і кроки

Кожен учасник має «годинник» на спільній шкалі часу. Довжина кроку $L = 100$, базова швидкість $S_0 = 100$:

$$I(s) = \frac{L \cdot S_0}{s}, \qquad t_1 = \frac{I}{2}, \qquad t_{k+1} = t_k + I(s_{\text{поточна}})$$

$$\text{крок}(t) = \left\lceil \frac{t}{L} \right\rceil$$

Наступним діє учасник із найменшим $t$. При нічиїй першим іде швидший, потім герой (а не ворог),
потім той, хто вище в списку. Дебаф швидкості (Chill) збільшує інтервал, починаючи з наступної дії.

| Швидкість | Моменти дій | Дій за крок |
|---|---|---|
| 100 | 50, 150, 250 … | 1 |
| 150 | 33.3, 100, 166.7 … | 1.5 в середньому; діє раніше за 100 |
| 200 | 25, 75, 125 … | 2: перша дія раніше за всіх, друга — посередині кроку |
| 70 | 71.4, 214.3 … | ≈ 0.7 (деякі кроки пропускає) |

**Алгоритм одного слота дії** (`Battle._advance`):

1. Учасник із найменшим $t$ отримує слот; його захисна стійка закінчується.
2. Спрацьовують ефекти: DoT/HoT, Stun (слот втрачено). Якщо носій загинув — слот завершено.
3. Герой чекає на команду гравця (стан бою можна зберегти саме тут). Ворог отримує рішення від `EnemyAI`.
4. Дія виконується через `Game` (команда + подія). Результат записується в поточний `Turn` як `ActionRecord`.
5. Кулдауни зменшуються на 1, використана здібність стає на кулдаун, тривалість ефектів носія
   зменшується на 1, а годинник зсувається на $I(s)$.

Бій закінчується **перемогою** (усі вороги мають HP = 0), **поразкою** (усі герої) або **втечею**.
Бійці — клони персонажів каталогу, тож каталог після бою не змінюється.

**ШІ ворога** (`EnemyAI`, стратегія; повертає `Decision`):

* якщо HP < 35 % і готове самолікування — лікується;
* інакше з імовірністю `ai_ability_chance` (35 %) використовує готову атакувальну здібність
  з найбільшим кулдауном проти героя з найменшим HP;
* інакше звичайна атака по найслабшому герою.

**Підсумок бою** (`BattleResult`) рахується з історії: завдана шкода — сума `amount` усіх записів
`attack/skill/effect` з `target_side = enemy`, отримана — те саме для `hero`.

#### 5.1.6 Збереження стану гри

Стан бою (`BattleRepository.to_dict`, формат версії 2) зберігається в полі `battle` сейву
(розділ 5.2.4) і містить:

* `config` — правила, з якими почато бій;
* бійців з базовими характеристиками, ефектами, кулдаунами й прапорцем захисту;
* стан шкали часу та індекс героя, який чекає на команду;
* усю історію `Turn`/`ActionRecord`.

Відновлений бій продовжується **ідентично** до збереженого: з тим самим seed обидва дають однакові
наступні дії, і тест `test_saved_battle_continues_identically` це перевіряє. Старі збереження
(версії 1) відхиляються з повідомленням про несумісний формат. Результати завершених боїв дописуються
в `<data>/saves/results.json`. `GameConfig` читається з `config/game.json` (опція `--config`). Невідомі ключі
вважаються помилкою, відсутні беруть значення за замовчуванням.

#### 5.1.7 Каталог: від JSON API до моделі для інтерфейсу

```mermaid
flowchart LR
    API["JSON genshin.jmp.blue<br/>/characters/{slug}"] --> C["GenshinApiClient<br/>валідація, DTO"]
    F["custom JSON<br/>samples/profiles/*.json"] --> PR["ProfileRepository<br/>валідація по полях"]
    C --> M["GenshinMapper<br/>+ StatGenerator"]
    M --> P["CharacterProfile"]
    PR --> P
    P --> B["ProfileBuilder"] --> CH["Character (гра)"]
    P --> CF["CharacterCardFactory"] --> CARD["CharacterCard<br/>(вхід ViewModel GUI)"]
```

Відповідність полів API, `CharacterDto` і `CharacterProfile`:

| JSON API | `CharacterDto` | `CharacterProfile` |
|---|---|---|
| `name`, `title` | `name`, `title` | `name`, `title` |
| `vision` | `vision` | `element` (лише відомі стихії) |
| `weapon` | `weapon_type` | `weapon_type` |
| `rarity` (число; інакше помилка `RemoteServiceError`) | `rarity` | `rarity` |
| `nation`, `affiliation` | `nation`, `affiliation` | `nation`, `affiliation` |
| `birthday` `0000-MM-DD` | `birthday` `MM-DD` | `birthday` |
| `skillTalents[]` | `talents` | `talents` (тип → множник, кулдаун, стихія) |
| `passiveTalents[]` | `passive_talents` | `passives` |
| `constellations[]` (відсортовані за `level`) | `constellations` | `constellations` `C1 …` |
| — (URL будує клієнт) | `images`: icon-big, card, gacha-splash | `images`, `image` (найкраща картинка) |
| — (в API немає бойових характеристик) | — | `health`, `damage`, `armor`, `resist`, `speed`, `crit_chance` — генеруються за рідкісністю |

Генерація характеристик (`StatGenerator`, випадковість ін'єктується, з `--seed` результат відтворюваний):

| Рідкісність | HP | Armor | ATK | Resist | Speed | Crit |
|---|---|---|---|---|---|---|
| 3★ | 70–95 | 3–7 | 8–12 | 0–5 % | 90–115 | 5 % |
| 4★ | 90–115 | 5–10 | 12–17 | 5–15 % | 90–115 | 5 % |
| 5★ | 110–140 | 8–14 | 16–22 | 10–20 % | 90–115 | 10 % |

**`CharacterCard`** містить усе, що потрібно екрану, як прості дані: рядки для показу, зірки й колір
рідкісності, колір стихії, смуги характеристик зі своїм максимумом (`StatBar.ratio`), таланти з
підписами («Skill», «Burst», «Passive»), сузір'я, головну картинку й посилання. GUI лише прив'язує ці поля
до віджетів. CLI показує ту саму картку командами `card <id>` і `db card <slug>`.

**Завантаження нових персонажів:** `db create <slug>` (з API), `game start --enemies random` (випадкові
з API), `import <file.json>` (кастомні профілі, формат у `data/profile_repository.py` і приклад у
`samples/profiles/heroes.json`). Кожен запис перевіряється окремо: помилкові записи пропускаються
з повідомленням `#номер: причина`, а коректні все одно імпортуються.

### 5.2 Постійність даних (практичне 15)

Обидві теми зберігають дані між запусками. Для **каталогу** портрети персонажів кешуються в локальних
файлах, тому кожна картинка завантажується лише раз. Для **гри** стан зберігається в слотах: персонажі
користувача, предмети, здібності та незавершений бій. Гру можна продовжити з «останнього сейву».

#### 5.2.1 Підхід: серіалізація в JSON-файли

| Варіант | Рішення | Причина |
|---|---|---|
| **JSON** | ✅ сейви, індекс кешу, кеш відповідей API, конфіг | Компактний, читається людиною, є в стандартній бібліотеці (`json`), API теж віддає JSON |
| XML | ❌ | Багато службової розмітки, для нашої моделі нічого не дає |
| YAML | ❌ | Потрібна стороння бібліотека; для конфігу достатньо JSON |
| Реляційна БД (SQLite + ORM) | ❌ (поки) | Дані — це дерево одного гравця (персонаж → ефекти, кулдауни, предмети), а не таблиці з великою кількістю записів. Для таблиць довелося б розкладати й збирати об'єкти без жодної вигоди |
| Байтові файли | ✅ лише картинки | PNG/WEBP/JPEG зберігаються як є, а метадані про них — у JSON-індексі |

Серіалізацію виконує шар `data` (`game_serializer`, `BattleRepository`, `SaveRepository`).
Ядро (`core`) про файли нічого не знає, бо бізнес-логіка не залежить від способу зберігання.

#### 5.2.2 Де лежать файли

Додаток не пише у свою теку чи в поточну директорію. Він використовує системні теки для даних
застосунків (`infra/app_paths.py`, клас `AppPaths`):

| ОС | Дані (сейви, результати) | Кеш (портрети, відповіді API) |
|---|---|---|
| Windows | `%LOCALAPPDATA%\OptimaProj` | `%LOCALAPPDATA%\OptimaProj\Cache` |
| macOS | `~/Library/Application Support/OptimaProj` | `~/Library/Caches/OptimaProj` |
| Linux | `$XDG_DATA_HOME/optimaproj` (`~/.local/share/…`) | `$XDG_CACHE_HOME/optimaproj` (`~/.cache/…`) |
| `--home DIR` або змінна `OPTIMA_HOME` | `DIR/data` | `DIR/cache` |

Розділення не випадкове. Кеш можна будь-коли видалити (`db cache --clear` або вручну), і нічого
не загубиться: картинки завантажаться знову. Дані гравця лежать окремо, і очищення кешу їх не зачіпає.

```
<data>/saves/
    main.json            ручний сейв (слот за замовчуванням)
    boss-fight.json      ще один слот (save boss-fight)
    autosave.json        автосейв після кожної зміни
    *.json.bak           попередня версія кожного сейву
    results.json         історія завершених боїв
<cache>/images/
    index.json           url → файл, розмір, sha256, тип, fetched_at, last_used
    characters/albedo/icon-big.png
    characters/albedo/card.png
<cache>/api/
    <sha256(url)>.json   {url, fetched_at, body} — відповіді API (лише онлайн-режим)
```

#### 5.2.3 Структура класів

```mermaid
classDiagram
    direction LR
    class AppPaths {
        +data: Path
        +cache: Path
        +saves / images / api_cache
        +default(env, platform)$
        +under(home)$
    }
    class fs {
        <<module>>
        +atomic_write_bytes(path, data, backup)
        +write_json(path, payload, backup)
        +read_json(path) (payload, from_backup)
    }
    class IHttpClient {
        <<abstract>>
        +get_json(url)
        +get_bytes(url)
    }
    class CachingHttpClient {
        -inner: IHttpClient
        -ttl
        +get_json(url)
        +hits / misses / stale
    }
    class ImageCache {
        -http: IHttpClient
        -root
        +get(url) CachedImage
        +lookup(url) CachedImage
        +stats() CacheStats
        +prune(max_bytes)
        +clear()
    }
    class GenshinService {
        +portrait(slug, kind) CachedImage
        +local_portrait(slug, kind)
    }
    class SaveRepository {
        +save(slot, characters, items, abilities, battle, kind) SaveInfo
        +load(slot) LoadedGame
        +list() SaveInfo[]
        +latest(with_battle) SaveInfo
        +delete(slot)
    }
    class BattleRepository {
        +to_dict(battle)
        +from_dict(payload, game, ai, rng) Battle
    }
    class Autosaver {
        +__call__(cli, args)
    }
    class CLI {
        +on_command(listener)
    }
    IHttpClient <|-- CachingHttpClient
    CachingHttpClient o-- IHttpClient : декоратор
    ImageCache --> IHttpClient
    GenshinService --> ImageCache
    ImageCache ..> fs
    SaveRepository --> BattleRepository
    SaveRepository ..> fs
    Autosaver --> SaveRepository
    CLI o-- Autosaver : Observer
```

Використані патерни:

* **Repository** — `SaveRepository`, `ResultsRepository`: решта коду не знає про файли.
* **Decorator** — `CachingHttpClient` обгортає будь-який `IHttpClient`, тому `GenshinApiClient` не змінювався.
* **Proxy (кешуючий)** — `ImageCache`: отримує картинку з диска або з мережі.
* **Observer** — `Autosaver` підписаний на `CLI.on_command`.
* **Memento** — стан бою (`BattleRepository.to_dict` / `from_dict`).

#### 5.2.4 Формат сейву (версія 3)

```json
{
  "format": "optimaproj-save",
  "version": 3,
  "meta": {
    "slot": "main", "kind": "manual",
    "saved_at": "2026-12-03T14:05:12.123456",
    "characters": 5,
    "battle": "turn 2: Ragnar, Diluc vs Grimtooth"
  },
  "catalog": {
    "abilities": [...],
    "items": [...],
    "characters": [{"id": "c1",
                    "data": {"name": "Ragnar", "health": 120, "max_health": 170, "armor": 14,
                             "attack_power": 18, "resist": 0.05, "speed": 85, "slug": "", "images": {}, ...},
                    "item_names": ["i1"], "ability_names": ["a1"],
                    "effects": [...], "cooldowns": {...}}]
  },
  "battle": { "version": 2, "config": {...}, "timeline": {...}, "pending": 0,
              "history": [...], "catalog": {...} }
}
```

* `catalog` — це все, що створив користувач: кастомних персонажів (`create`, `import`), персонажів
  з API разом з їхніми характеристиками, предмети й здібності, поточне HP, ефекти та кулдауни.
  Ідентифікатори (`c1`, `i1`…) зберігаються, тому після завантаження посилання не змінюються.
* `battle` — незавершений бій (розділ 5.1.6) або `null`. Завершений бій не зберігається:
  його підсумок уже записано в `results.json`.
* `meta` потрібна, щоб показати список сейвів (`saves`) і знайти найновіший, не відновлюючи об'єкти.

**Версіонування й міграція.** `SaveRepository._upgrade` читає й старі формати:

| Файл | Як розпізнається | Що відбувається |
|---|---|---|
| Сейв v3 | `format == "optimaproj-save"`, `version == 3` | Читається як є |
| Каталог практичних 12–13 | є `catalog`, немає `version` | Відновлюється каталог; `kind = legacy` |
| Файл бою v2 (`battle.json` з практичного 14) | є `timeline`, `version == 2` | Сейв без каталогу, але з боєм |
| Інша версія | — | Помилка «save version N is not supported» |

#### 5.2.5 Надійний запис

Сейв ніколи не залишається записаним наполовину:

1. JSON записується в тимчасовий файл `.<name>.XXXX.tmp` у тій самій теці, потім `flush` і `fsync`.
2. `os.replace(tmp, path)` атомарно підміняє старий файл на новий.
3. Перед заміною попередня версія копіюється в `<name>.json.bak`.
4. `read_json` читає основний файл. Якщо він пошкоджений, береться `.bak`, і CLI попереджає
   «restored from its backup copy». Якщо пошкоджені обидва — `CorruptFileError`.

Так само записуються `results.json`, індекс кешу та кожна картинка.

#### 5.2.6 Автосейв і «продовжити з останнього сейву»

```mermaid
sequenceDiagram
    actor U as Гравець
    participant CLI
    participant Cmd as Команда
    participant A as Autosaver
    participant R as SaveRepository
    U->>CLI: attack
    CLI->>Cmd: run()
    Cmd-->>CLI: успіх
    CLI->>A: on_command(cli, args)
    A->>R: build(catalog, active_battle)
    A->>A: sha256(catalog + battle) == останній?
    alt стан змінився
        A->>R: write(autosave.json) (атомарно + .bak)
    else без змін (ls, help, status…)
        A-->>CLI: нічого не пише
    end
```

Правила:

* **Коли пише.** Після *кожної успішної* команди, якщо змінився стан. Хеш рахується від каталогу
  й бою без мітки часу. Тому `ls`, `help` чи `status` нічого не записують, а створення персонажа,
  екіпірування чи будь-яка дія в бою одразу потрапляють на диск. Якщо закрити термінал посеред бою,
  втратиться щонайбільше команда, що саме виконувалась.
* **Базова точка.** Стан на момент запуску. Новий запуск, у якому користувач нічого не робив,
  не перезаписує попередній автосейв.
* **Ручні сейви.** `save [slot]` пише в іменований слот (`main` за замовчуванням). Автосейв ручні
  слоти не змінює.
* **Останній сейв.** `SaveRepository.latest()` повертає найновіший слот за `saved_at`, ручний чи
  автосейв. Цей слот завантажує `continue` (або `--continue` при запуску): він відновлює каталог і,
  якщо в сейві є бій, одразу повертає в режим бою на тому самому кроці.
* `--no-autosave` вимикає автосейв.

```mermaid
flowchart TD
    S([Запуск]) --> L{є сейви?}
    L -- ні --> M[головний режим]
    L -- так --> H["банер: Last save 'autosave' …<br/>type 'continue'"] --> M
    M -->|continue / --continue| C[latest]
    C --> R[відновити каталог]
    R --> B{у сейві є бій?}
    B -- так --> F[режим бою, той самий крок,<br/>та сама шкала часу та історія]
    B -- ні --> M
    M -->|load slot| R2[відновити каталог] --> I["підказка: game resume slot"]
```

Команди:

| Команда | Дія |
|---|---|
| `save [slot\|path.json]` | Зберегти гру (каталог і поточний бій). У бою пише «Battle saved…» |
| `load [slot\|path.json]` | Завантажити каталог (без аргументу — найновіший сейв) |
| `continue`, `--continue` | Продовжити з останнього сейву разом із боєм |
| `game resume [slot]` | Лише бій із сейву (без аргументу — найновіший сейв, у якому є бій) |
| `saves [--delete slot]` | Список слотів: тип, час, кількість персонажів, бій |
| `--home DIR`, `--saves DIR`, `--no-autosave` | Де зберігати; вимкнути автосейв |

#### 5.2.7 Кеш портретів (тема «Каталог персонажів»)

```mermaid
sequenceDiagram
    participant UI as CLI / GUI
    participant S as GenshinService
    participant C as ImageCache
    participant D as Диск
    participant API as genshin.jmp.blue
    UI->>S: portrait("albedo", "icon-big")
    S->>C: get(url)
    C->>D: index.json: є запис? файл є? розмір збігається? не застарів?
    alt влучання (hit)
        D-->>C: шлях до файла
        C-->>S: CachedImage(from_cache=True)
    else промах (miss)
        C->>API: GET /characters/albedo/icon-big
        API-->>C: bytes
        C->>C: sniff: PNG / JPEG / WEBP / GIF? інакше відмова
        C->>D: атомарно characters/albedo/icon-big.png + index.json
        C-->>S: CachedImage(from_cache=False)
    end
    S-->>UI: шлях до локального файла
```

* **Імена файлів читабельні:** `characters/<slug>/<kind>.<ext>`. Частини URL очищаються, а `..`
  відкидається, тож вийти за межі теки кешу неможливо. Розширення визначається за сигнатурою байтів,
  бо в URL API його немає.
* **Валідність запису.** Файл існує, його розмір збігається з `index.json` і він не старший за
  `max_age` (за замовчуванням без обмеження, бо портрети не змінюються). Інакше картинка
  завантажується знову.
* **Не картинка не кешується.** Наприклад, HTML-сторінка помилки 521 з тілом не кешується.
* **Розмір обмежується** командою `db cache --prune MB`: видаляються картинки, які найдовше
  не використовувались (LRU за `last_used`).
* **Для GUI.** `CharacterCard.image_path` містить шлях до локального файла, і ViewModel показує
  його без запиту в мережу. `db card` і `card` виводять цей шлях.
* **Кеш відповідей API** (`CachingHttpClient`, лише онлайн). JSON зберігається на диску на 7 днів (TTL).
  Якщо API недоступне, а копія є, віддається застаріла копія (stale-if-error), тому каталог
  працює й під час збою сервера.

| Команда | Дія |
|---|---|
| `db images <slug…> [--kind icon-big\|card\|gacha-splash\|all]` | Завантажити портрети. Повторно — «from cache», без запиту |
| `db images --all` | Портрети всіх персонажів бази (з прогрес-баром) |
| `db refresh --images` | Оновити базу й одразу завантажити портрети |
| `db cache [--clear] [--prune MB]` | Статистика (файли, розмір, hits / downloads, тека), очищення |

#### 5.2.8 Як це перевірено

`tests/test_persistence.py` (42 тести):

* **Шляхи для ОС:** Windows, macOS, Linux, XDG, `OPTIMA_HOME`.
* **Атомарний запис:** `.bak`, відновлення з бекапу, після запису не лишається тимчасових файлів.
* **Кеш картинок:**
  * картинка завантажується один раз, а після «перезапуску» (новий екземпляр `ImageCache`) береться з диска;
  * пошкоджений, видалений чи застарілий файл завантажується знову;
  * HTML замість картинки відхиляється;
  * вийти за межі теки через `..` неможливо;
  * перевірено LRU-очищення.
* **Кеш API:** TTL і stale-if-error.
* **Сейви:**
  * збереження кастомних персонажів і бою;
  * сортування за часом;
  * відновлення з `.bak`;
  * старі формати;
  * невідома версія.
* **CLI:**
  * автосейв пише лише при змінах;
  * `continue` у новому запуску відновлює каталог і бій на тому самому кроці;
  * `saves`, `load` з боєм, `db images`, `db card`, `db cache`, `--home`.

Записані сесії (два запуски з однією `--home`): `usage/persistence_session_1.txt` (портрети, імпорт,
сейв, бій, вихід посеред бою) і `usage/persistence_session_2.txt` (`continue` повертає в той самий бій,
слоти, повторні портрети з кешу).

### 5.3 Командний інтерфейс (практичне 13)

#### 5.3.1 Запуск і вибір режиму

```
python3 main.py                              # діалог вибору режиму
python3 main.py --chars [--offline]          # каталог + гра (інтерактивно)
python3 main.py --text                       # редактор документів
python3 main.py --chars --offline db chars   # виконати одну команду й вийти
python3 main.py --chars --continue           # продовжити з останнього сейву (з боєм)
python3 main.py --chars --load main --seed 42 --home DIR --no-autosave
```

Аргументи розбирає `argparse` у `cli/app.py` (`parse_startup`). Усе, що стоїть після
опцій, — це одна команда CLI для неінтерактивного виконання (код виходу 0/1).
Без `--chars/--text` показується діалог вибору (`Dialog.choose`).
Прогрес зберігається автосейвом (розділ 5.2.6). Якщо є сейви, банер показує останній і підказує
`continue`. Під час виходу CLI ще пропонує записати зміни в ручний слот `main`.

#### 5.3.2 Діаграма класів

```mermaid
classDiagram
    direction LR
    class CLI {
        +use_strategy(ICommandStrategy)
        +remove_strategy(name)
        +exec_command(raw) bool
        +display(IRenderable|IDisplayable|str)
        +info/success/warn/error(text)
        +table(headers, rows)
        +progress(total) ProgressBar
        +dialog: Dialog
        +push_mode(Mode) / pop_mode()
        +run(banner)
    }
    class ArgsParser {
        +parse(raw) Args
    }
    class Args {
        +command; positional; options
        +arg(i) option(*names) has(*names)
        +int_option() list_option() shift()
    }
    class Command {
        <<abstract>>
        +name usage description aliases min_args
        +run(args, cli)
        #execute(args, cli)*
    }
    class CommandGroup
    class FunctionCommand
    class ICommandStrategy {
        <<interface>>
        +name title
        +commands() Command[]
    }
    class Mode {
        name
        prompt
        strategies
        on_leave
    }
    class IRenderer {
        <<interface infra>>
        title field text bullet_list
        table link meter separator
    }
    class IRenderable {
        <<interface infra>>
        +render(IRenderer)
    }
    class ConsoleRenderer
    class IConsole {
        <<interface>>
        write read write_inline interactive
    }

    CLI --> ArgsParser
    CLI --> "1..*" Mode
    Mode o-- "*" ICommandStrategy
    ICommandStrategy o-- "*" Command
    Command <|-- CommandGroup
    Command <|-- FunctionCommand
    CommandGroup o-- "*" Command
    Command ..> Args
    CLI --> ConsoleRenderer
    ConsoleRenderer ..|> IRenderer
    IRenderable ..> IRenderer
    CLI --> IConsole
    ConsoleRenderer --> IConsole

    ICommandStrategy <|.. CatalogInfoStrategy
    ICommandStrategy <|.. CatalogActionStrategy
    ICommandStrategy <|.. DatabaseStrategy
    ICommandStrategy <|.. StorageStrategy
    ICommandStrategy <|.. GameStrategy
    ICommandStrategy <|.. BattleStrategy
    ICommandStrategy <|.. TextDocumentStrategy
    IRenderable <|.. Character
    IRenderable <|.. Item
    IRenderable <|.. CharacterDto
    IRenderable <|.. Battle
    IRenderable <|.. BattleResult
    IRenderable <|.. CombatStatistics
```

#### 5.3.3 Структура пакета `cli`

```
cli/
  framework/            ← повторно використовуваний каркас, нічого не знає про персонажів
    cli.py              CLI (фасад), Mode, CliDisplayer (адаптер до IDisplayer)
    args.py             Args, ArgsParser, CommandError, UsageError
    command.py          Command, FunctionCommand, CommandGroup
    strategy.py         ICommandStrategy, StaticStrategy
    graphic.py          CLIGraphic: IConsole/StdConsole/BufferConsole, Style, Notice, Level,
                        Table, Meter, ProgressBar, Dialog
    console_renderer.py ConsoleRenderer — реалізація IRenderer для консолі
  state.py              Catalog, CharactersContext — спільний стан стратегій
  strategies/
    catalog_info.py     CatalogInfoStrategy   (вивід)
    catalog_actions.py  CatalogActionStrategy (трансформативні дії)
    infrastructure.py   DatabaseStrategy, StorageStrategy (інфраструктурні дії)
    game.py             GameStrategy, BattleStrategy, BattleSession (текстова гра)
  text_cli.py           TextNavigator, TextDocumentStrategy (режим документів)
  app.py                точка складання: будує CLI і параметризує його стратегіями
```

#### 5.3.4 Фасад `CLI`

Зовнішній код спілкується з консоллю лише через `CLI`:

* **`use_strategy(strategy)`** — додає категорію команд у поточний режим. Конфлікт імен
  (включно з псевдонімами) одразу дає `ValueError` — помилка конфігурації, а не користувача.
* **`exec_command(raw)`** — `ArgsParser.parse` → пошук команди серед стратегій поточного режиму
  та вбудованих (`help`, `back`, `exit`) → `Command.run`. Усі очікувані помилки
  (`CommandError`, `UsageError`, `ValueError`, `OSError`, `RemoteServiceError`) перехоплюються тут
  і показуються як `✗ повідомлення`; для `UsageError` додається рядок `usage: …`.
  Повертає `True/False` (використовується для коду виходу в неінтерактивному запуску).
* **`display(obj)`** — показує `IRenderable` (через `ConsoleRenderer`), `IDisplayable` (рядок) чи текст.
* **`info / success / warn / error`** — стилізовані повідомлення (`·`, `✓`, `!`, `✗`; кольори лише в терміналі
  і якщо не задано `NO_COLOR`).
* **`table`, `progress`, `dialog`** — доступ до елементів CLIGraphic.
* **`as_displayer()`** — адаптер `IDisplayer`, щоб події ядра (`Game` → `DisplayObserver`) теж ішли через CLI.

#### 5.3.5 Стратегії команд

Фасад параметризується стратегіями; кожна — окрема категорія з розділу практичного.

| Стратегія | Категорія | Команди |
|---|---|---|
| `CatalogInfoStrategy` | Вивід інформації | `ls [char\|item\|ability] [--filter t]`, `show <id\|ім'я>`, `card <id>`, `sheet <id> [--toc] [--format plain\|markdown\|html]`, `stats` |
| `CatalogActionStrategy` | Трансформативні дії | `create <char\|item\|ability>` (діалог), `add <char> <item\|ability>` (псевдоніми `equip`, `teach`), `act <attack\|heal\|ability> <актор> <ціль> [--id a1]`, `undo`, `rm <id> [--yes]` |
| `DatabaseStrategy` | Інфраструктурні дії | `db refresh [--weapons]`, `db chars [--filter]`, `db weapons [--filter]`, `db show <char\|weapon> <slug>`, `db card <slug>`, `db create <slug>`, `db equip <char> <weapon_slug>` |
| `StorageStrategy` | Інфраструктурні дії | `save [path]`, `load [path]`, `import <profiles.json>` |
| `GameStrategy` | Гра (головний режим) | `game roster`, `game start [--team c1,c2] [--enemies c3\|random] [--count n]`, `game resume [path]`, `game results [--last n]`, `game log [--last n\|--turn n]`, `game config` |
| `BattleStrategy` | Гра (режим бою) | `status`, `attack [ворог#]`, `skill <№\|назва> [ворог#]`, `heal [союзник#]`, `defend`, `history [--last n\|--turn n]`, `flee`, `save [path]` |
| вбудовані | Загальні | `help [команда]`, `back`, `exit` |
| `TextDocumentStrategy` | Режим `--text` | `pwd`, `print`, `cp`, `template`, `add`, `rm`, `up`, `cd`, `save`, `load` |

Як вимоги ТЗ покриваються командами:

| Вимога | Як виконано |
|---|---|
| Оновлювати й виводити список усіх персонажів | `db refresh` (скидає кеш, завантажує всіх з прогрес-баром) → `db chars` (таблиця); `ls` — каталог користувача |
| Загальна інформація + посилання на графіку | `show <id>`, `db show char <slug>` — характеристики, опис, таланти, посилання `icon-big`, `card`, `gacha-splash`; для своїх персонажів — посилання/шлях, введений у діалозі |
| Створювати персонажа через діалог | `create char` — валідація, значення за замовчуванням, повторні запитання, перевірка унікальності імені |
| Зберігати дані користувача | `save`/`load`, `--load`, пропозиція зберегти при виході |
| Вибір персонажів для гри | `game roster`, `game start` (через опції або діалог), випадкові вороги з бази |
| Почати гру, дії в основному циклі | режим `battle>`: `attack`, `skill`, `heal`, `defend`, `flee`, `status` |
| Зберігати стан і результати | `save` у бою + `game resume`; результати → `saves/results.json`, `game results` |

#### 5.3.6 Моделі компонента

* **`Command`** — інкапсулює одну команду замість «голої» лямбди: ім'я, псевдоніми, рядок використання,
  опис, мінімальну кількість аргументів. `run()` — шаблонний метод (перевірка → `execute()`).
  Більшість команд — окремі класи з залежностями, переданими в конструктор.
  `FunctionCommand` — адаптер для простих випадків (вбудовані команди, текстовий режим, FileMan).
  `CommandGroup` — компонувальник для підкоманд (`db …`, `game …`); без підкоманди показує їх таблицею.
* **`Args`** — об'єктне представлення розібраного рядка: `command`, `positional`, `options`
  і зручні методи (`arg`, `option` з псевдонімами, `has`, `int_option`, `list_option`, `shift`).
* **`ArgsParser`** — граматика:
  `команда арг "арг з пробілами" --ключ значення -k значення --прапорець --ключ=значення`.
  Опція, за якою йде інша опція чи кінець рядка, — прапорець із порожнім значенням.
  `-5` залишається позиційним аргументом (від'ємне число).
* **CLIGraphic** (`graphic.py`): `IConsole` (`StdConsole` — термінал, `BufferConsole` — пам'ять для тестів/GUI),
  `Style` (ANSI), `Notice`/`Level`, `Table` (вирівнювання, обрізання довгих клітинок),
  `Meter` (шкала HP з кольором), `ProgressBar` (у терміналі перемальовує рядок,
  у неінтерактивному виводі друкує лише підсумок), `Dialog` (`ask`, `ask_int`, `choose`, `confirm`
  з валідацією, повтором до 3 разів і скасуванням по EOF).

#### 5.3.7 Представлення даних: `IRenderable` + `IRenderer`

З двох варіантів із практичного обрано **другий**: інтерфейси `IRenderer` і `IRenderable`
оголошені у внутрішній бібліотеці (`infra/rendering.py`), а CLI лише **реалізує** `IRenderer`
(`ConsoleRenderer`).

```mermaid
sequenceDiagram
    participant U as Користувач
    participant C as CLI
    participant S as ShowCommand
    participant Ch as Character (core)
    participant R as ConsoleRenderer (cli)
    U->>C: "show c1"
    C->>C: ArgsParser.parse → Args
    C->>S: run(args, cli)
    S->>C: display(character)
    C->>Ch: render(renderer)
    Ch->>R: title / meter("HP") / field / bullet_list / link
    R-->>U: відформатовані рядки
```

Чому так:

* напрямок залежності правильний — ядро не імпортує нічого з `cli`;
* клас сам знає, *з чого* він складається (заголовок, поля, таблиця, посилання),
  а інтерфейс вирішує, *як* це показати — інкапсуляція не порушується;
* для GUI достатньо написати `WidgetRenderer(IRenderer)` — `Character.render` не зміниться.

Ціна рішення — внутрішні класи мусять реалізувати `render()`; набір будівельних блоків
`IRenderer` навмисно малий і загальний (8 методів).

#### 5.3.8 Режими (State): головний режим і бій

`CLI` тримає стек `Mode`. Кожен режим — набір стратегій і власний промпт.
`game start`/`game resume` додають режим `battle` з однією `BattleStrategy`,
тож під час бою команди каталогу недоступні, а `help` показує лише дії бою.

```mermaid
stateDiagram-v2
    [*] --> main
    main --> battle: game start / game resume
    battle --> battle: attack, skill, heal, defend (дія героя → автоматичні дії до наступного героя)
    battle --> main: перемога / поразка / flee (результат зберігається)
    battle --> main: back (бій можна відновити, якщо збережено)
    main --> [*]: exit
```

`BattleSession` пов'язує `Battle` (ядро) з CLI: після кожної дії друкує стан, а коли бій
завершено — показує `BattleResult`, додає його до `ResultsRepository` і виходить з режиму.
Помилкова дія (неіснуюча ціль, лікування з повним HP) хід **не** витрачає.

Правила бою описано в розділі 5.1. CLI лише передає команди в `Battle` і показує результат:
стан бою (`status`: HP, ATK/ARM/RES/SPD, ефекти, черга дій, кулдауни) та історію (`history`).

#### 5.3.9 Обробка помилок

| Ситуація | Поведінка |
|---|---|
| Невідома команда / підкоманда | `✗ Unknown command…` + перелік підкоманд групи |
| Замало аргументів, некоректна опція | `✗ …` + `usage: …` |
| Неправильне значення в діалозі | `! must be at least 1` і повторне запитання (до 3 разів) |
| Кінець вводу посеред діалогу | `✗ Input cancelled.`, стан не змінюється |
| Помилка мережі / 404 в API | `✗ 404 … / Network error …`; `db refresh` пропускає проблемні записи і показує їх списком |
| Відсутній файл збереження | `✗ No such file: …` |

#### 5.3.10 Як розширювати

Нова команда:

```python
class HealAllCommand(Command):
    name, usage, description = "healall", "", "restore HP of every character"

    def __init__(self, ctx: CharactersContext) -> None:
        self._ctx = ctx

    def execute(self, args: Args, cli: CLI) -> None:
        for c in self._ctx.catalog.unique_characters():
            c.heal(c.max_health)
        cli.success("Everyone is healthy again.")
```

Нова категорія — клас `ICommandStrategy`, що повертає свої команди, і один рядок у `app.py`:
`cli.use_strategy(MyStrategy(ctx))`. Фасад `CLI` при цьому не змінюється.

### 5.4 Графічний інтерфейс: реалізація (практичне 16)

Нативний віконний застосунок на **PyQt6** (Qt 6), як радить завдання для Python. Він має
дві вкладки — по одній для кожної теми:

* **«Каталог»** — прокручуваний список *карток* персонажів. На картці: портрет із кешу
  практичного 15, ім'я, зірки рідкісності, титул, стихія · зброя · регіон і смуги характеристик.
  Праворуч — панель деталей (великий портрет, усі поля, таланти, опис, кнопка «Додати до моїх
  персонажів»). Згори — джерело (база API / мої персонажі), пошук і сортування.
* **«Гра»** — вікно працює як консоль гри: текстове поле з виводом основного циклу, рядок команди
  з історією (↑/↓), кнопки швидких дій (змінюються в бою) і панель **сейвів**: список слотів,
  «Зберегти», «Завантажити», «Продовжити останній», «Видалити».

```
python3 main.py --gui --offline           # зразки з репозиторію, без мережі
python3 main.py --gui                     # живе API genshin.jmp.blue
python3 main.py --gui --continue --home /tmp/demo
```

| Каталог (база) | Мої персонажі | Гра й сейви |
|---|---|---|
| ![Каталог](docs/gui/catalog.png) | ![Мої персонажі](docs/gui/my_characters.png) | ![Гра](docs/gui/game.png) |

Скриншоти генеруються скриптом `QT_QPA_PLATFORM=offscreen python3 -m gui.qt.screenshots docs/gui`.

#### 5.4.1 Модель роботи: MVVM

```mermaid
flowchart LR
    subgraph View["View (gui/qt, PyQt6)"]
        MW[MainWindow<br/>QTabWidget]
        CV[CatalogView<br/>QScrollArea + CardWidget]
        GV[GameView<br/>QPlainTextEdit, кнопки,<br/>SavesPanel]
    end
    subgraph VM["ViewModel (gui/viewmodels, без Qt)"]
        CVM[CatalogViewModel]
        GVM[GameViewModel]
        GC[GuiConsole : IConsole]
    end
    subgraph Model["Model (існуючі шари)"]
        SVC[GenshinService<br/>+ ImageCache]
        CARD[CharacterCardFactory]
        CLI[CLI facade<br/>+ стратегії команд]
        SAVES[SaveRepository]
    end
    MW --> CV & GV
    CV -- "set_filter / set_source / add_to_catalog" --> CVM
    CVM -- "cards_changed / status_changed / busy_changed" --> CV
    GV -- "execute / save / load / continue_game" --> GVM
    GVM -- "mode_changed / saves_changed" --> GV
    GC -- "line_written / line_replaced" --> GV
    GV -- "ask() = QInputDialog" --> GC
    CVM --> SVC & CARD
    CVM -- "db create" --> GVM
    GVM --> CLI & SAVES
    CLI --> GC
```

* **View** знає лише свою ViewModel: підписується на її події (`gui/observable.py: Event`) і
  викликає її команди. Логіки гри чи каталогу у віджетах немає.
* **ViewModel** — чистий Python без імпорту Qt. Тримає стан екрана (картки, фільтр, режим,
  список сейвів, історію команд) і повідомляє про зміни подіями. Тому вся поведінка GUI
  перевіряється тестами без вікна (`tests/test_gui_viewmodels.py`).
* **Model** — існуючі шари без змін. GUI не дублює гру: `GameViewModel` виконує ті самі команди
  через фасад `CLI` (практичне 13). `GuiConsole` — ще одна реалізація `IConsole`: рядки, які
  друкує основний цикл, ідуть у подію, а питання діалогів CLI (`create`, `game start`, `flee`)
  стають `QInputDialog` / `QMessageBox`. Автосейв, правила бою й сейви працюють так само,
  як у консолі.

Додатково використано **event-driven** модель Qt (сигнали `clicked`, `textChanged`,
`returnPressed`, `currentIndexChanged` підключено до команд ViewModel).

#### 5.4.2 Компоненти вікна

```mermaid
classDiagram
    direction TB
    class MainWindow {
        QTabWidget tabs
        statusBar
    }
    class CatalogView {
        QComboBox source
        QLineEdit search
        QComboBox sort
        QPushButton reload
        QProgressBar progress
        QScrollArea list
        show_cards(items)
        load()
    }
    class CardWidget {
        QLabel portrait
        QLabel name and stars
        QLabel title, info
        StatBarWidget x4
        clicked(item)
    }
    class DetailsPanel {
        QLabel picture
        QLabel table
        QPushButton add
    }
    class GameView {
        QLabel mode
        QPlainTextEdit output
        QHBoxLayout quick actions
        CommandLine input
        ask(prompt)
    }
    class SavesPanel {
        QListWidget slots
        QLineEdit slot
        QPushButton save, load, continue, delete
    }
    class CatalogViewModel {
        source, filter_text, sort, busy, status
        visible: CardItem[]
        fetch_database(progress)
        show(result) / fail(error)
        reload_mine()
        add_to_catalog(item)
    }
    class GameViewModel {
        mode, prompt, actions, history
        execute(line)
        save(slot) / load(slot) / continue_game() / delete(slot)
        previous() / next()
    }
    class CardItem {
        key
        card: CharacterCard
        image_path
        source
    }
    MainWindow *-- CatalogView
    MainWindow *-- GameView
    CatalogView *-- "0..*" CardWidget
    CatalogView *-- DetailsPanel
    GameView *-- SavesPanel
    CatalogView --> CatalogViewModel
    GameView --> GameViewModel
    CardWidget --> CardItem
    CatalogViewModel --> CardItem
```

| Елемент інтерфейсу | Віджет Qt | Звідки дані |
|---|---|---|
| Картка персонажа | `QFrame` з `QLabel` (портрет), `QLabel` (ім'я, зірки кольору рідкісності), власний `StatBarWidget` (`paintEvent`) | `CharacterCard` (практичне 14): `stars`, `rarity_color`, `element_color`, `stats[].ratio` |
| Портрет | `QPixmap` з локального файла | `ImageCache` (практичне 15). Якщо файла немає — коло кольору стихії з ініціалами |
| Прокручуваний список | `QScrollArea` + `QVBoxLayout` | `CatalogViewModel.visible` (фільтр + сортування) |
| Консоль гри | `QPlainTextEdit` (моноширинний, лише читання) | `GuiConsole.line_written` / `line_replaced` (прогрес-бари перезаписують рядок) |
| Рядок команди | `QLineEdit` з ↑/↓ | `GameViewModel.execute`, `history` |
| Швидкі дії | `QPushButton`, перебудовуються при зміні режиму | `GameViewModel.actions` (головне меню / бій) |
| Сейви | `QListWidget` + кнопки | `SaveRepository.list()`; дії — команди `save`, `load`, `continue`, видалення |
| Питання діалогів | `QInputDialog.getText`, `QMessageBox` | `GuiConsole.read()` → `ask(prompt)` |

#### 5.4.3 Робота з мережею без «зависання» вікна

Завантаження бази — це по одному запиту на персонажа плюс портрет. Тому
`CatalogViewModel.fetch_database()` не змінює стан екрана й виконується у фоновому потоці
(`gui/qt/worker.py`: `QThreadPool` + `QRunnable`). Прогрес і результат повертаються сигналами Qt,
які доставляються в UI-потік (queued connection). Там `show(result)` оновлює стан і
кидає `cards_changed`. Поки триває завантаження, кнопки «Оновити» й «Додати» вимкнені, а
`QProgressBar` показує `slug i/n`. Помилка (наприклад, HTTP 521) потрапляє в рядок статусу
з порадою запустити `--offline`. Портрети з кешу при повторному завантаженні не запитуються.

#### 5.4.4 Поведінка, специфічна для вікна

* `exit` у вікні не закриває програму, а підказує закрити вікно: прогрес уже збережено автосейвом.
* У бою кнопки «Завантажити» й «Продовжити» вимкнені, а «Зберегти» стає «Зберегти бій».
* Подвійний клік по сейву завантажує його. Вибір сейву підставляє назву слота в поле збереження.
* Після команд, що змінюють каталог (`db create`, `import`, `load`…), вкладка «Мої персонажі»
  оновлюється сама (подія `catalog_changed`).
* `--continue` у GUI відкриває вкладку «Гра» й одразу продовжує останній сейв.

#### 5.4.5 Перевірка

* `tests/test_gui_viewmodels.py` (15 тестів, без Qt):
  * картки з портретами й короткою інформацією;
  * портрети завантажуються лише один раз;
  * фільтр і сортування, прогрес, помилка завантаження;
  * додавання персонажа через CLI (з автосейвом), кастомні персонажі без картинки;
  * вивід консолі й режими, відповіді діалогів;
  * кнопки сейвів, блокування під час бою;
  * `exit`, історія команд, прогрес-бар в одному рядку, підказка про останній сейв.
* `tests/test_gui_qt.py` (3 тести, Qt offscreen, пропускаються без PyQt6): картка на кожного
  персонажа й панель деталей, пошук, команди, кнопки бою та збереження через кнопку.
* Вікно запущено на macOS (платформа cocoa): каталог завантажується у фоні й показує портрети
  з кешу.

## 6 Дизайн інтерфейсу користувача

### 6.1 Огляд інтерфейсу

Користувач працює з програмою одним із двох способів; обидва мають доступ до тих самих даних і сейвів:

| Інтерфейс | Запуск | Для чого |
|---|---|---|
| **Вікно** (PyQt6) | `OptimaProj` зі збірки, `optimaproj-gui`, `python3 main.py --gui [--offline]` | Перегляд карток персонажів, гра з кнопками й панеллю сейвів |
| **Консоль** | `optimaproj-cli --chars`, `python3 main.py --chars [--offline]` | Усі команди каталогу й гри, скрипти, робота без графіки |

Спільні параметри запуску: `--offline` (вбудовані зразки замість API), `--continue` (продовжити з
останнього сейву), `--home DIR` (усі дані в одній теці), `--no-autosave`, `--seed N`
(відтворюваний бій), `--config FILE` (правила гри), `--version`.

### 6.2 Консоль: команди та дії

Консоль має головний режим і режим бою (State); підказка показує поточний режим, `help [команда]`
— довідку, `back` — повернення. Команди згруповано за категоріями (стратегіями):

| Категорія | Команди | Дія для користувача |
|---|---|---|
| Інформація | `ls`, `show <id>`, `card <id>`, `sheet <id>`, `stats` | Список каталогу, загальна інформація з посиланнями на графіку, картка, лист персонажа, статистика |
| Дії з каталогом | `create char\|item\|ability`, `add`, `act`, `undo`, `rm` | Створення через діалог, спорядження, пісочниця дій, скасування, видалення з підтвердженням |
| База персонажів | `db refresh`, `db chars`, `db show`, `db card`, `db images`, `db cache`, `db create`, `db equip` | Оновлення списку з API, перегляд, завантаження портретів у кеш, додавання персонажа з бази |
| Сейви | `save [slot]`, `load [slot]`, `continue`, `saves [--delete]`, `import <file>` | Збереження й завантаження каталогу та бою, продовження з останнього сейву, імпорт персонажів |
| Гра | `game roster`, `game start`, `game resume`, `game results`, `game log`, `game config` | Вибір персонажів, початок бою, продовження, результати, історія кроків, правила |
| Бій (режим) | `status`, `attack`, `skill`, `heal`, `defend`, `history`, `save`, `flee` | Дії основного циклу гри |

Приклад сесії (повні записи — у `usage/*_session.txt` і `usage/*_output.txt`):

```
> db create albedo
> create char            # діалог: ім'я, HP, атака, броня, …
> game start --team 1,2 --enemies random
[battle] > attack 1
[battle] > history --last 3
[battle] > save evening
> continue               # наступний запуск: каталог і незавершений бій відновлено
```

Помилки введення не завершують програму: невідома команда, неправильні аргументи чи недоступне
API показуються повідомленням із підказкою (5.3.9).

### 6.3 Вікно: зображення екранів

| Каталог (база) | Мої персонажі | Гра й сейви |
|---|---|---|
| ![Каталог](docs/gui/catalog.png) | ![Мої персонажі](docs/gui/my_characters.png) | ![Гра](docs/gui/game.png) |

### 6.4 Елементи екранів і дії

**Вкладка «Каталог»**

| Елемент | Дія |
|---|---|
| Список «База персонажів (API)» / «Мої персонажі» | Перемикає джерело карток |
| Поле пошуку | Фільтрує картки за ім'ям, стихією, зброєю, регіоном |
| Список сортування | Сортування за ім'ям, рідкісністю, стихією |
| Кнопка «Оновити» | Повторно завантажує дані (у фоновому потоці, з індикатором) |
| Прокручуваний список карток (`CardWidget`) | Портрет із кешу, ім'я, зірки, титул, стихія · зброя · регіон, смуги HP/ATK/ARM/RES; клік — вибір |
| Панель деталей | Великий портрет, усі характеристики, таланти, опис |
| «Додати до моїх персонажів» | Додає вибраного персонажа з бази до каталогу (з автосейвом) |
| Діалог «API недоступне» | Пропонує перейти на вбудовані зразки без перезапуску |

**Вкладка «Гра»**

| Елемент | Дія |
|---|---|
| Текстове поле виводу | Вивід основного циклу гри (таблиці, кроки, повідомлення) — аналог консолі |
| Рядок команди + «Виконати» | Будь-яка команда консолі; ↑/↓ — історія команд |
| Кнопки швидких дій | Поза боєм: «Мої персонажі», «Команда», «Почати бій», «Результати», «Допомога»; у бою: «Атака», «Захист», «Лікування», «Стан», «Історія», «Втекти» |
| Список сейвів | Слоти від найновішого; подвійний клік — завантажити |
| «Зберегти» / «Зберегти бій» | Зберігає в слот із поля назви |
| «Завантажити» | Завантажує вибраний слот |
| «Продовжити останній» | Продовжує з останнього сейву (ручного чи автосейву) |
| «Видалити» | Видаляє вибраний слот (крім автосейву) |
| Рядок стану | Тека, де лежать дані й сейви |

## 7 Матриця вимог

Відповідність вимогам технічного завдання (перелік із практичного 18). Колонка «Перевірка» вказує
автоматичні тести (`tests/`) і демонстраційні сесії (`usage/`).

**Командний інтерфейс**

| ID | Вимога | Реалізація | Розділ | Перевірка |
|---|---|---|---|---|
| CLI-C1 | Каталог: оновлювати й виводити список усіх доступних персонажів | `db refresh`, `db chars`, `ls` | 5.3, 6.2 | `test_remote_cli.py`, `usage/catalog_session.txt` |
| CLI-C2 | Виводити загальну інформацію з посиланням на графіку | `show`, `db show char <slug>`, `card`, `sheet` (посилання на іконку, картку, сплеш-арт і локальний файл портрета) | 5.3, 5.1.7 | `test_remote_cli.py`, `test_cli.py` |
| CLI-C3 | Створювати нового персонажа через діалог | `create char` (`Dialog` з валідацією полів) | 5.3.5 | `test_cli.py` |
| CLI-C4 | Зберігати створені користувачем дані | `save`, автосейв, `load` | 5.2 | `test_persistence.py` |
| CLI-G1 | Гра: надавати вибір доступних персонажів | `game roster`, `game start` (діалог вибору команди й ворогів або `--team`, `--enemies`) | 5.3.8 | `test_game_cli.py` |
| CLI-G2 | Починати гру | `game start`, `game resume` | 5.3.8 | `test_game_cli.py`, `usage/battle_session.txt` |
| CLI-G3 | Виконувати дії в основному циклі гри | режим бою: `attack`, `skill`, `heal`, `defend`, `status`, `history`, `flee` | 5.3.8, 5.1.4 | `test_game_cli.py` |
| CLI-G4 | Зберігати стан і результати гри | `save` у бою, `game results`, `results.json` | 5.2, 5.1.6 | `test_game_cli.py`, `test_persistence.py` |

**Бізнес-логіка**

| ID | Вимога | Реалізація | Розділ | Перевірка |
|---|---|---|---|---|
| BL-C1 | Парсинг JSON з API genshin.jmp.blue і підготовка даних для GUI | `GenshinApiClient` → DTO → `GenshinMapper` → `CharacterProfile` → `CharacterCard` (картка для вікна) | 5.1.7 | `test_business_logic.py`, `test_remote_cli.py` |
| BL-G1 | Закінчена математика й механіки взаємодії, описані в документі | Характеристики, формули шкоди (броня, резист, крит, захист), лікування, статус-ефекти, DoT, кулдауни | 5.1.2–5.1.4 | `test_business_logic.py` (таблиця прикладів із 5.1.3) |
| BL-G2 | Покроковий режим із виконанням дій | `Battle` + шкала швидкості `Timeline`, `EnemyAI` для ворогів | 5.1.5 | `test_business_logic.py` |
| BL-G3 | Виводити історію кроків | `Turn`/`ActionRecord`, `history`, `game log` | 5.1.5 | `test_game_cli.py` |
| BL-G4 | Зберігати стан гри | `Battle.to_dict()` / `restore()`, `BattleRepository` | 5.1.6 | `test_business_logic.py`, `test_persistence.py` |
| BL-G5 | Завантажувати нових персонажів | `import <profiles.json>` (`ProfileRepository`), `db create <slug>`, `create char` | 5.1.7, 5.2 | `test_business_logic.py`, `usage/battle_session.txt` |

**Постійність даних**

| ID | Вимога | Реалізація | Розділ | Перевірка |
|---|---|---|---|---|
| P-C1 | Завантаження портретів у локальні файли як кеш для зменшення запитів | `ImageCache` (файли + `index.json`, LRU), `db images`, `db cache`; `CachingHttpClient` для JSON (TTL, stale-if-error) | 5.2.7 | `test_persistence.py` (повторний запит не йде в мережу), `usage/persistence_session_1.txt` |
| P-G1 | Save / load стану гри й персонажів користувача | `SaveRepository` (слоти, формат v3, атомарний запис, `.bak`), `save`, `load`, `saves` | 5.2.3–5.2.5 | `test_persistence.py` |
| P-G2 | Продовження з «останнього сейву» | Автосейв (`Autosaver`, Observer), `continue`, `--continue`, кнопка «Продовжити останній» | 5.2.6 | `test_persistence.py`, `usage/persistence_session_2.txt` |

**Графічний інтерфейс**

| ID | Вимога | Реалізація | Розділ | Перевірка |
|---|---|---|---|---|
| GUI-C1 | Прокручуваний список карток: портрет, ім'я, коротка інформація з відповіді сервера | `CatalogView` + `CardWidget` (портрет із кешу, ім'я, рідкісність, титул, стихія, зброя, регіон, смуги характеристик) | 5.4, 6.4 | `test_gui_viewmodels.py`, `test_gui_qt.py`, `docs/gui/catalog.png` |
| GUI-G1 | Вікно як консоль: вивід основного циклу гри в поле | `GameView` + `GuiConsole` | 5.4, 6.4 | `test_gui_viewmodels.py`, `docs/gui/game.png` |
| GUI-G2 | Кнопки вибору й завантаження сейвів | `SavesPanel`: список слотів, «Зберегти», «Завантажити», «Продовжити останній», «Видалити» | 5.4, 6.4 | `test_gui_viewmodels.py`, `test_gui_qt.py` |

**Розгортання**

| ID | Вимога | Реалізація | Розділ | Перевірка |
|---|---|---|---|---|
| DEP-1 | Зібрати проєкт для користувача | Release-збірки PyInstaller для Windows, macOS, Linux + wheel/sdist у GitHub Release v1.0.2 | 8.2 | CI `release.yml` (smoke-тест і самоперевірка вікна кожної збірки), `test_deployment.py` |
| DEP-2 | Інструкції зі збірки й залежностей у README та дизайн-документі | README «Встановлення», `INSTALL.txt` в архіві | 8.2.4–8.2.5 | — |
| DOC-1 | Дизайн-документ | Цей документ (шаблон SDD) | 1–8 | — |

## 8 Додатки

### 8.1 Тестування

* `pytest` — 446 тестів (CI: Windows, macOS, Linux); CLI тестується наскрізно через `BufferConsole` (скриптовані відповіді
  діалогам, перевірка виводу конкретної команди) і офлайн-клієнт API (`FileHttpClient`).
* `tests/test_cli.py` — парсер, `Args`, фасад, групи, режими, віджети, діалоги, команди каталогу.
* `tests/test_remote_cli.py` — `db …`, посилання на графіку, `sheet`, збереження персонажів із бази.
* `tests/test_game_cli.py` — бій через CLI, збереження бою, історія результатів.
* `tests/test_business_logic.py` — формули шкоди (таблиця прикладів з 5.1.3), ефекти, порядок за швидкістю,
  кулдауни, стан, DoT, збереження/відновлення бою, `GameConfig`, профілі з API та з файлів, `CharacterCard`.
* `tests/test_persistence.py` — збереження та кеш (розділ 5.2.8).
* `tests/test_gui_viewmodels.py`, `tests/test_gui_qt.py` — графічний інтерфейс (розділ 5.4.5).
* `tests/test_deployment.py` — пакування: ресурси у збірці й у wheel, точки входу, версія, офлайн-перехід вікна.
* `usage/*_session.txt` + `*_output.txt` — записані демонстраційні сесії:
  `python3 main.py --chars --offline --seed 13 < usage/catalog_session.txt`,
  `python3 main.py --chars --offline --seed 5 < usage/battle_session.txt` (імпорт героїв, бій, історія,
  збереження й відновлення, перемога), `usage/persistence_session_1.txt` → `_2.txt` (два запуски поспіль,
  `--home /tmp/demo`: кеш портретів, вихід посеред бою, `continue`).

### 8.2 Збірка та розгортання (практичне 17)

Користувачі отримують програму трьома способами, від найпростішого до найгнучкішого:

| Спосіб | Для кого | Що отримує користувач | Залежності на його машині |
|---|---|---|---|
| **Готові програми** з GitHub Release (PyInstaller) | Звичайний користувач | Архів: `OptimaProj.exe` + `_internal\` (Windows), `OptimaProj.app` (macOS), `OptimaProj/OptimaProj` (Linux), плюс консольна `optimaproj-cli` | Немає. Python, Qt і всі бібліотеки вже всередині |
| **Python-пакет** (wheel / sdist) через `pipx` | Користувач із Python | Команди `optimaproj-gui` та `optimaproj` в окремому середовищі | Python 3.11+, PyQt6 ставиться автоматично (`[gui]`) |
| **Початковий код** (git clone) | Розробник | Увесь репозиторій, тести, скрипти збірки | Python 3.11+, `pip install -r requirements.txt` |

Інсталятор (MSI/DMG) і маркетплейси свідомо не використовуються. Для навчального застосунку
достатньо розпакувати архів, а підпис коду (Authenticode, Apple notarization) потребує платних
сертифікатів. Наслідки описані в 8.2.6.

#### 8.2.1 Структура збірки: «exe + бібліотеки»

У Python немає окремої компіляції в `.dll`. Роль бібліотек відіграють пакети шарів, і PyInstaller
збирає їх в один застосунок разом з інтерпретатором:

```mermaid
flowchart LR
    subgraph SRC["Початковий код (шари)"]
        E1["gui_main.py<br/>(вхід: вікно)"]
        E2["main.py<br/>(вхід: консоль)"]
        L["cli · gui · core · data<br/>services · infra · fileman"]
        D["samples/ · config/<br/>(дані)"]
    end
    subgraph PI["PyInstaller (release)"]
        A["аналіз імпортів"]
        B["байткод -O<br/>(без assert/__debug__)"]
        C["+ Python runtime<br/>+ Qt 6 (лише QtCore/Gui/Widgets<br/>і потрібні плагіни)"]
    end
    subgraph OUT["Результат"]
        W["OptimaProj(.exe/.app)<br/>віконний, без консолі"]
        K["optimaproj-cli(.exe)<br/>консольний, без Qt"]
        I["_internal/<br/>base_library.zip, python3.dll,<br/>Qt6*.dll, PyQt6/*.pyd, samples/"]
    end
    E1 & E2 & L & D --> A --> B --> C
    C --> W & K
    W & K -.-> I
```

* **Дві точки входу:**
  * `gui_main.py` → `cli.app.run_gui` (вікно за замовчуванням, усі параметри консолі працюють);
  * `main.py` → `cli.app.main`.
  Консольна збірка виключає PyQt6 (`--exclude-module`), тому вона в 3–4 рази менша.
* **Режим onedir** (виконуваний файл + тека `_internal`), а не onefile: запуск миттєвий, бо нічого
  не розпаковується в TEMP при кожному старті, а антивіруси рідше реагують.
* **Release-конфігурація:**
  * байткод оптимізується (`python -O`: прибрано `assert` і блоки `__debug__`);
  * у віконної програми немає консолі (`--windowed`);
  * `pytest` і `tkinter` виключені;
  * для macOS задано bundle identifier `io.github.mishahmilenko.optimaproj`.
* **Дані** (`samples/`, `config/`) кладуться всередину збірки. Шукає їх `infra/resources.py`,
  у такому порядку:
  1. теку PyInstaller (`sys._MEIPASS`);
  2. репозиторій;
  3. `<prefix>/share/optimaproj` для wheel.
  Тому `import samples/profiles/heroes.json` і `--offline` працюють з будь-якої поточної теки.

#### 8.2.2 Python-пакет

`pyproject.toml` (setuptools) описує пакет `optimaproj`:

* версія береться з одного місця — `infra/version.py` (його ж показують `--version` і заголовок вікна);
* `[project.scripts] optimaproj` і `[project.gui-scripts] optimaproj-gui` — на Windows друга
  команда запускається без вікна консолі;
* `[project.optional-dependencies]`: `gui` (PyQt6), `test`, `build`. Ядро не має жодної залежності;
* `data-files` ставить зразки й конфіг у `share/optimaproj`. Тест перевіряє, що в списку є кожен файл
  з `samples/` і `config/`.

#### 8.2.3 Конвеєр релізу (GitHub Actions)

```mermaid
flowchart TD
    T(["git push tag v1.0.2"]) --> M
    subgraph M["build — матриця ОС (паралельно)"]
        direction LR
        WIN["windows-latest"]
        MAC["macos-latest (arm64)"]
        LIN["ubuntu-22.04<br/>+ wheel/sdist"]
    end
    M --> S1["pytest (446 тестів)"]
    S1 --> S2["scripts/build_release.py<br/>PyInstaller ×2"]
    S2 --> S3["smoke test: optimaproj-cli --offline db chars"]
    S3 --> S4["GUI self-test: OptimaProj --offline --self-test shot.png<br/>(Qt offscreen; вікно завантажує картки й знімає себе)"]
    S4 --> S5["zip + INSTALL.txt + SHA256SUMS"]
    S5 --> P["publish: GitHub Release<br/>(архіви, wheel, sdist, SHA256SUMS, скриншоти)"]
```

* `.github/workflows/tests.yml` — тести на кожен push у `main` на Windows, macOS і Linux.
* `.github/workflows/release.yml` — запускається тегом `v*`. Кожна ОС збирає власні програми,
  бо PyInstaller не вміє збирати під іншу ОС. Публікація відбувається, лише якщо всі збірки
  пройшли тести й перевірки.
* Linux-збірка робиться на `ubuntu-22.04`: програма, зібрана зі старішою glibc, запускається
  й на новіших дистрибутивах.
* **Перевірка зібраних файлів, а не лише коду.** `build_release.py` запускає зібрану консольну
  програму та зібране вікно (`--self-test`). Якщо збірка не стартує, не знаходить зразки або не
  показує картки, реліз не створюється. Знімок вікна кожної ОС додається до релізу.

#### 8.2.4 Збірка вручну

```
pip install -r requirements.txt pyinstaller build
python scripts/build_release.py --packages
```

Результат у `release/`: `OptimaProj-<версія>-<ос>-<арх>.zip`, `optimaproj-<версія>-py3-none-any.whl`,
`optimaproj-<версія>.tar.gz`, `SHA256SUMS-<платформа>.txt`, `screenshot-<платформа>.png`.
Проміжні файли лежать у `build/` (у git не потрапляють).

#### 8.2.5 Що стоїть у користувача після встановлення

| Що | Де | Хто змінює |
|---|---|---|
| Програма | Розпакована тека або `.app` (будь-де) | Лише оновлення (заміна теки) |
| Сейви, автосейв, результати | Системна тека даних (розділ 5.2.2) | Програма |
| Кеш портретів і відповідей API | Системна тека кешу | Програма. Можна видалити без втрати даних |

Оновлення — це заміна теки програми. Дані користувача лежать окремо й не зачіпаються,
а формат сейвів версіонований (розділ 5.2.4).

#### 8.2.6 Обмеження розгортання

* Збірки не підписані: Windows SmartScreen і macOS Gatekeeper попереджають при першому запуску.
  Обхід описано в `INSTALL.txt`, README та нотатках релізу.
* macOS-збірка лише для Apple Silicon (arm64). Для Intel Mac використовуйте pipx або джерела.
* Повноекранний файловий менеджер практичного 12 (`files.py`) — POSIX-програма (raw-режим
  терміналу, `select()`): працює на macOS і Linux; на Windows його тест пропускається.
  Основний застосунок (вікно й консоль) працює на всіх трьох ОС — це перевіряє CI.
* Linux-збірці потрібні системні бібліотеки Qt (libEGL, libxkbcommon, fontconfig), які є
  в будь-якому настільному дистрибутиві.

### 8.3 Відомі обмеження й подальші кроки

* Публічне API `genshin.jmp.blue` періодично недоступне (під час написання повертало HTTP 521) —
  для роботи та тестів є `--offline` зі зразками в `samples/genshin` (у тому числі невеликі PNG-портрети
  для демонстрації кешу); онлайн допомагає кеш відповідей API зі stale-if-error.
* Збереження розраховане на одного гравця й один процес: два одночасні запуски з тією самою текою
  можуть перезаписати автосейв один одного (останній запис виграє; блокування файлів не реалізовано).
* Текстовий режим (`--text`) використовує старі функції команд через адаптер `FunctionCommand`
  і друкує напряму в stdout; при переході на GUI їх варто перевести на `cli.display`.
* GUI показує таблиці бою моноширинним текстом (як консоль); графічне поле бою з портретами —
  можливе розширення поверх тих самих ViewModel.
* Справжні портрети API в офлайн-зразках замінено згенерованими заглушками (API недоступне);
  онлайн завантажуються справжні PNG/WEBP, Qt показує обидва формати.
* Вікно, якщо API недоступне, пропонує перейти в офлайн-режим (вбудовані зразки) без перезапуску.
* Можливі розширення правил: елементальні реакції між двома стихіями, енергія для ульт, щити.

### 8.4 Історія версій документа

| Версія | Етап | Зміни |
|---|---|---|
| 1.0 | Практичне 13 | Командний інтерфейс: фасад, стратегії, режими, рендерери |
| 1.1–1.3 | Практичне 14 | Бізнес-логіка: характеристики, формули шкоди, дії, швидкість, каталог з API |
| 1.4–1.5 | Практичне 15 | Постійність: слоти сейвів, автосейв, `continue`, кеш портретів і API |
| 1.6 | Практичне 16 | Графічний інтерфейс (PyQt6, MVVM), скриншоти |
| 1.7 | Практичне 17 | Збірка й розгортання, релізи 1.0.0–1.0.2 |
| 2.0 | Практичне 18 | Документ приведено до шаблону SDD: вступ, контекст, декомпозиція й обґрунтування, словник даних, дизайн інтерфейсу користувача, матриця вимог |

### 8.5 Структура репозиторію

```
main.py, gui_main.py      точки входу (консоль / вікно)
core/      бізнес-логіка (game, text)
services/  каталог: сервіс бази, мапер, картки, лист персонажа
data/      репозиторії: сейви, бої, результати, профілі
infra/     HTTP і кеші, API-клієнт і DTO, шляхи, ресурси, версія
cli/       командний інтерфейс (framework, strategies, автосейв)
gui/       ViewModels і Qt-представлення
fileman/   файловий менеджер (практичне 12)
config/    правила гри (game.json)
samples/   офлайн-зразки бази, портрети, кастомні профілі
tests/     446 тестів pytest
usage/     записані демонстраційні сесії
scripts/   збірка релізу
docs/      скриншоти, нотатки релізу
```
