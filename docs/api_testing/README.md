# Практична робота № 7 — Postman / API командного проекту

Готові матеріали: `protocol.pdf`, `protocol.docx`, `protocol.txt`,
`collection.json` (Postman v2.1, 17 запитів із scripts та native descriptions),
`environment.json` (без секретів), `fixtures/stereo.wav`, `submission.zip`.

## Локальний сервер та credentials

З кореня проекту, після активації `.venv`:

```sh
python -m pip install -e '.[web,test]'
python docs/api_testing/start_server.py
```

Сервер: <http://127.0.0.1:8010>. Окрема навчальна БД та випадковий пароль —
в ignored `.mlt-web/postman/`. Пароль генерується один раз і зберігається у
`.mlt-web/postman/local.environment.json` з permissions0600. Не додавайте цей
файл до Git і не здавайте його разом із протоколом. Звичайний сервер також
можна запускати з власними `MLT_API_USERNAME`/`MLT_API_PASSWORD` у середовищі.

Реалізована локальна модель одного оператора: login видає токен на3600с,
`/api/auth/me`, PATCH і DELETE захищені. Попередній browser UI має loopback та
same-origin доступ; public GET перегляду збережені. Це не multi-user API.

## Collection Runner

1. Імпортувати `collection.json` та `environment.json` у Postman.
2. Обрати environment **MLT local · fill credentials locally**.
3. Відкрити environment і заповнити лише локальне/session значення `password`
   із приватного environment. Не натискати Share value; значення має лишитися
   локальним. username — operator, base_url — http://127.0.0.1:8010.
4. App settings → General → Working directory: абсолютний каталог
   `<repo>/docs/api_testing`. Читання файлів поза ним не потрібне.
5. Collection → Run → Functional → Local, 1 iteration, усі17 запитів.
   Вимкнути Persist responses і Keep variable values. У виконаному прогоні
   також увімкнено Turn off logs та Run without stored cookies.
6. Start run. Request06 повторюється до completed (max60,300мс між повторами).

На цьому пристрої колекція вже імпортована, local password установлено,
working directory налаштовано. Фактичний GUI run: **137 passed,0 failed,0 errors,
5,322с**. Документацію відкрито через **View complete documentation**; описи
кожного endpoint є в native Postman collection. Publish docs site не виконувався.

Токен і resource IDs зберігаються через `pm.variables` лише на час запуску.
Сценарій видаляє тільки створений ним run_id у навчальній БД. Існуючу історію
звичайного UI на8000 та вихідні WAV він не змінює.

## Postman CLI

Офіційний CLI: <https://learning.postman.com/docs/postman-cli/postman-cli-installation/>.
Для цієї перевірки його розпаковано в `/tmp/kp4-postman-cli/`, без глобального
встановлення та змін instruction/profile files. У shell із встановленим CLI:

```sh
cd docs/api_testing
postman collection run collection.json \
  -e ../../.mlt-web/postman/local.environment.json \
  --working-dir "$PWD" --no-insecure-file-read --no-report-events
```

Фактичний executable цього прогону: `/tmp/kp4-postman-cli/postman-cli`.
Результат:24 HTTP requests (із polling),131 assertions,0 failed,3,1с.
Повний текст — `cli-run.txt`. Необроблені CLI YAML залишені в `/tmp`, бо run
artifacts можуть містити локальні runtime values; до здавання включені лише
перевірені безсекретні докази. GUI і CLI мають різну кількість checks через
різну кількість polling-повторів;17 визначень requests в обох випадках однакові.

## Документація API

Повна таблиця methods/paths/parameters/status codes — у протоколі, а описи
Postman — `info.description` та `request.description` у `collection.json`.
У Postman відкрийте collection → View complete documentation. `postman-documentation.png`
показує фактично сформовану документацію. Чотири методи: GET, POST, PATCH, DELETE.
Автоматичні checks: статуси, headers, JSON schema, типи, конкретні значення,
negative auth/immutable field, persisted update, DELETE204/404/cascade/history.

## Перевірки й відтворення протоколу

```sh
python -m pytest test/test_run_management.py -v
python -m pytest test -q
python -m pip install -r docs/api_testing/requirements-report.txt
python docs/api_testing/collect_evidence.py
python docs/api_testing/build_protocol.py
```

`pytest-management.txt`:3passed1.85s; `pytest-host-final.txt`:48passed1skipped32.10s.
`pytest-host.txt` — попередній45-test regression run до додавання трьох tests.
`runner-observation.txt`, `runner-*.png`, `cli-run.txt` — фактичні HTTP/GUI докази.
`storage-cleanup.json` —0 SQL rows/NPZ/quarantine після lifecycle та незмінний fixture.
`evidence.json` — середовище, результати та SHA-256 джерел.

DELETE використовує quarantine для NPZ і SQL transaction; звичайний staging
failure відкочує обидві зміни. Повної crash-atomic узгодженості SQLite/filesystem
немає; аварія або cleanup failure після commit можуть залишити quarantine.

Факт завантаження у Classroom не підтверджено: немає посилання на конкретне
завдання та підключення. Для здавання підготовлено `submission.zip`.
