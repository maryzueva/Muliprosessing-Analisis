# Практична робота № 6: браузерне тестування MLT-3

Готовий звіт: `protocol.pdf`, редагований варіант `protocol.docx`, текст `protocol.txt`.
Використано дозволену умовою альтернативу: **Python + Playwright Codegen/API,
Chromium**. Codegen встановлюється як частина Playwright; браузерне розширення
для нього не потрібне. Формат `.side` належить Selenium IDE; тут запис — Python.

## Встановлення й запуск локального застосунку

З кореня репозиторію після активації `.venv`:

```sh
python -m pip install -e '.[web,test]' -r docs/web_testing/requirements.txt
python -m playwright install chromium
python -m web_ui --port 8000
```

Відкрити <http://127.0.0.1:8000>. Дані застосунку: `.mlt-web/` (ігнорується Git).
Демонстраційний WAV: `docs/web_testing/fixtures/stereo.wav` — дві синусоїди,
440/880 Гц у різних каналах, 8000 Гц, PCM16, 1 с.

## Запис у макрорекордері

Інтерактивний запис вручну:

```sh
python -m playwright codegen --target python -o docs/web_testing/manual_recording.py http://127.0.0.1:8000
```

Фактично виконаний автоматизований запис:

```sh
python docs/web_testing/record_codegen.py
```

Скрипт відкриває видимий Chromium та справжній recorder/Inspector Codegen;
через внутрішній міст Playwright 1.65.3 вмикає режим recording. Дії браузера
виконує Playwright, код генерує сам recorder. Це не ручне відтворення лістингу.
Внутрішній recorder API версійно залежний, тому версію зафіксовано в requirements.

Сім дій: відкрити сторінку; вибрати WAV; вибрати один процес; вибрати lowpass;
почати аналіз; відкрити результат stereo.wav; розгорнути дані спектра.
Закриття сторінки наприкінці raw-файла є cleanup, а не восьмою дією сценарію.

`recording_raw.py` — незмінений вивід Codegen; `codegen.log`, `recording.trace.zip`
та `recorder-result.png` — докази запису. Codegen зберіг лише basename WAV,
тому replay потрібно запускати з каталогу fixture, при працюючому сервері:

```sh
cd docs/web_testing/fixtures
../../../.venv/bin/python ../recording_raw.py
```

Фактичний результат повторного відтворення: `replay.txt` (PASS).

## Три тести

```sh
MLT_WEB_TESTS=1 python -m pytest test/test_web_ui.py -v
```

Запускається окремий сервер на вільному loopback-порту та тимчасова SQLite.
Тести не використовують особисті WAV і не змінюють `.mlt-web/`.
Локатори: CSS, XPath, role, label, text. Перевірки: текст, атрибути, кількість,
видимість/прихованість, порядок, числовий допуск. Очікування: auto-wait,
expect_response, повторювані expect з timeout 30 с для завершення batch.

`pytest.txt` — фінальний browser run; `pytest-host.txt` — стандартний host-only
suite після ізоляції браузерних тестів; `pytest-full.txt` — попередній спільний
прогін 48 тестів до додавання opt-in та уточнення кадру скриншотів.
`*.trace.zip` — реальні traces; `tc*.png` — скриншоти панелей із фінального прогону.
Перегляд trace: `python -m playwright show-trace docs/web_testing/<name>.trace.zip`.
`progress-observation.json` виділяє фактичний busy PID/файл із browser trace.
`evidence.json` фіксує середовище, результати та SHA-256 джерел.

## Генерація й здавання звіту

```sh
python docs/web_testing/collect_evidence.py
python docs/web_testing/build_protocol.py --number 6
```

Для Classroom підготовлено `submission.zip`: звіт, запис Codegen, три тести,
fixture, requirements та інструкції. Перед здаванням потрібні конкретне завдання
та доступ до Classroom; факт завантаження не підтверджено.
