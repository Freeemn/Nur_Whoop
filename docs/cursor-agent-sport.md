# Cursor Project «Спорт» — потребление данных WHOOP

Агент и Project **«Спорт»** отвечают на вопросы про recovery, сон, нагрузку и тренировки **только из локального кэша** на Mac пользователя. Это не Telegram-канал и не облачный доступ к WHOOP API.

## Где лежат данные

| Путь | Назначение |
|------|------------|
| `~/whoop-data/cursor-agent-brief.md` | **Первый файл для агента** — сжатый бриф за последний синк (дата MSK, recovery, sleep, strain, путь к daily) |
| `~/whoop-data/daily/YYYY-MM-DD.md` | Полный markdown за календарный день (Europe/Moscow) |
| `~/whoop-data/rolling-7d.md` | Таблица recovery / sleep % / strain за 7 дней |
| `~/whoop-data/latest.json` | Сырой bundle API за последний якорный день |
| `~/whoop-data/sync.log` | stdout/stderr job launchd (если включён расписанием) |

Репозиторий пайплайна (без live API из чата): `/Users/husnullinilnur2/PycharmProjects/Nur_Whoop`.

Календарь и подписи в файлах — **Europe/Moscow (MSK)**. «Сегодня» для сравнения с WHOOP — MSK, не UTC и не таймзона облачного воркера.

## Кто пишет файлы

`scripts/whoop_daily.py` (вручную или через `launchd/com.freeemn.nur-whoop-daily.plist`) ходит в WHOOP API **только на Mac**, где настроены OAuth и `~/.config/whoop/` (или `Nur_Whoop/.whoop/env`). После успешного прогона обновляются daily, `latest.json`, rolling и **`cursor-agent-brief.md`**.

Агент **не** запускает OAuth, **не** читает секреты (`tokens.json`, `.whoop/env`, `WHOOP_*` в чате).

## Self-hosted worker на Mac

Облачный агент **не видит** `~/whoop-data/` на вашем Mac. Чтобы Project «Спорт» читал актуальные цифры:

1. В Cursor откройте Project «Спорт».
2. Запускайте агента на **self-hosted worker**, привязанном к этому Mac (тот же пользователь, тот же home).
3. Убедитесь, что перед вопросом про WHOOP был успешный синк (launchd или ручной `whoop_daily`).

Если воркер не self-hosted на Mac — агент может опираться только на то, что вы вставили в чат или приложили; live-чтение `~/whoop-data/` недоступно.

## Скилл whoop-daily

Скопируйте шаблон в личные skills Cursor (один раз):

```bash
mkdir -p ~/.cursor/skills/whoop-daily
cp /Users/husnullinilnur2/PycharmProjects/Nur_Whoop/docs/cursor-skill-whoop-daily/SKILL.md \
   ~/.cursor/skills/whoop-daily/SKILL.md
```

Скилл подхватывается, когда в задаче фигурируют recovery, sleep, strain, тренды WHOOP.

## Порядок чтения для агента

1. `~/whoop-data/cursor-agent-brief.md` — контекст за последний синк.
2. При необходимости — `~/whoop-data/daily/YYYY-MM-DD.md` для выбранного дня.
3. Для тренда — `~/whoop-data/rolling-7d.md`.
4. Файлов нет — попросить пользователя выполнить синк на Mac (см. ниже), **не** вызывать API из чата.

Нюансы (как в скилле): strain/калории дня — **физиологический цикл** WHOOP; RHR в контексте сна смотрите в **recovery**, не в sleep JSON.

## Ручной синк (терминал пользователя на Mac)

```bash
cd /Users/husnullinilnur2/PycharmProjects/Nur_Whoop
source .venv/bin/activate
python scripts/whoop_daily.py --no-telegram
```

Проверка без записи daily/json (бриф всё равно пишется с пометкой `[dry-run]`):

```bash
python scripts/whoop_daily.py --dry-run --no-telegram
```

## Custom instructions для Project «Спорт»

Вставьте в настройки Project (Custom instructions / Rules):

```
Данные WHOOP — только локальные файлы на Mac: сначала ~/whoop-data/cursor-agent-brief.md, затем ~/whoop-data/daily/ и rolling-7d.md. Календарь Europe/Moscow. Никогда не вызывай WHOOP API, whoop_oauth и не читай tokens/env с секретами. Для актуальных цифр нужен self-hosted Cursor worker на этом Mac; без него — скажи, что live-кэш недоступен, и предложи синк или вложить файл.
```

## Связь с другими агентами

Project **NUR_WHOOP** (или общий whoop-daily skill) может дорабатывать пайплайн в репозитории. Project **«Спорт»** — потребитель готового кэша; дублировать синк из чата не нужно, если launchd уже крутится.