"""Collect saved test/Codegen evidence and build report inputs without rerunning tests."""
from pathlib import Path
from importlib.metadata import version
import hashlib
import json
import platform
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
pytest_output = (HERE / 'pytest.txt').read_text()
match = re.search(r'3 passed in ([\d.]+)s', pytest_output)
if not match:
    raise ValueError('The saved final browser run must have three passing tests')
if not (HERE / 'replay.txt').read_text().startswith('PASS:'):
    raise ValueError('Codegen replay was not successful')
observations = []
with zipfile.ZipFile(HERE / 'test_stereo_spectrum_peaks_and_history.trace.zip') as archive:
    for name in archive.namelist():
        if not name.endswith('.network'):
            continue
        for line in archive.read(name).decode().splitlines():
            snap = json.loads(line).get('snapshot', {})
            if '/api/runs/' not in snap.get('request', {}).get('url', ''):
                continue
            resource = snap.get('response', {}).get('content', {}).get('_file')
            if not resource:
                continue
            data = json.loads(archive.read(resource))
            if any(worker['state'] == 'busy' for worker in data.get('workers', [])):
                observations.append({'observed_at': snap['startedDateTime'],
                    'status': data['run']['status'], 'completed_count': data['run']['completed_count'],
                    'expected_count': data['run']['expected_count'], 'workers': data['workers']})
                break
if not observations:
    raise ValueError('No real busy-worker observation found in the browser trace')
(HERE / 'progress-observation.json').write_text(json.dumps(observations, ensure_ascii=False, indent=2)+'\n')
files = [*ROOT.glob('src/web_ui/*.py'), *ROOT.glob('src/web_ui/static/*'),
    ROOT / 'src/batch_proc/pool.py', ROOT / 'src/batch_proc/schedule.py',
    ROOT / 'test/test_web_ui.py', HERE / 'recording_raw.py', HERE / 'fixtures/stereo.wav',
    HERE / 'pytest.txt', HERE / 'pytest-host.txt', HERE / 'replay.txt',
    HERE / 'tc01-stereo.png', HERE / 'tc02-filter.png', HERE / 'tc03-file-error.png']
evidence = {
 'date': '2026-12-08',
 'versions': {name: version(name) for name in ['playwright', 'pytest', 'Flask', 'numpy', 'scipy']},
 'environment_description': f'Перевірку виконано 08.12.2026 на macOS {platform.mac_ver()[0]}, '
    f'Python {platform.python_version()}, Playwright {version("playwright")}, Chromium 159.0.8154.6. '
    'Застосунок працює на локальному Flask-сервері; MLT-4 читає WAV, MLT-5 виконує '
    'фільтрацію та FFT, MLT-2 керує worker-процесами, SQLite зберігає результати. '
    'У тестах використано синтетичні WAV, без підміни reader, DSP або БД.',
 'recorder_description': 'Обрано дозволений у завданні Playwright Codegen/API. '
    'Codegen встановлюється разом із Playwright і не потребує браузерного розширення. '
    'Сценарій записано справжнім recorder Codegen у видимому Chromium: '
    'record_codegen.py вмикає recorder/Inspector внутрішнім API Playwright 1.65.3 '
    'і виконує дії браузера. recording_raw.py створено самим recorder. '
    'Для альтернативи Playwright надається Python-запис; формат .side належить Selenium IDE.',
 'setup_commands': "python -m pip install -e '.[web,test]' -r docs/web_testing/requirements.txt\n"
    'python -m playwright install chromium\npython -m web_ui --port 8000\n'
    '# В іншому терміналі з активованим .venv:\npython docs/web_testing/record_codegen.py\n'
    'MLT_WEB_TESTS=1 python -m pytest test/test_web_ui.py -v',
 'actions': ['Відкрити http://127.0.0.1:8000/.', 'Вибрати стереофайл stereo.wav.',
    'Встановити один worker-процес.', 'Вибрати фільтр низьких частот (зріз 1000 Гц).',
    'Натиснути «Почати аналіз».', 'Відкрити результат stereo.wav після завершення.',
    'Розгорнути «Дані спектра».'],
 'recording_result': 'Запис містить сім дій сценарію; додаткове page.close() є завершенням сесії. '
    'Незмінений запис успішно повторно відтворено (replay.txt). Оскільки Codegen зберіг '
    'лише ім’я WAV, replay виконується з docs/web_testing/fixtures при запущеному сервері.',
 'recorder_screenshots': [],
 'test_cases': [
    ['TC-01', 'PCM16 stereo: 8000 Гц, 1 с, тони 440/880 Гц у різних каналах. '
     'Завантажити WAV, переглянути метадані й спектр, перемкнути канал, оновити сторінку. '
     'Очікується правильна тривалість/частота/канали, 440 Гц у першому та 880 Гц '
     'у другому каналі, спадний порядок амплітуд, амплітуда першого каналу близько 0,6 '
     '(допуск 0,002), збережений результат після reload.'],
    ['TC-02', 'Моно WAV із тонами 440 і 1800 Гц. Установити highpass 1000 Гц, '
     'виконати аналіз і розгорнути спектральні дані. Очікується статус фільтрації '
     '«Високих частот · 1000 Гц», домінуючий пік 1800 Гц і доступна таблиця спектра.'],
    ['TC-03', 'Пакет із пошкодженого broken.wav та правильного stereo.wav. '
     'Очікується завершення 2/2, один успіх і одна помилка; для broken.wav — повідомлення '
     'та приховані числові дані, для stereo.wav — доступний спектр і пік 440 Гц.']],
 'techniques': [
    ['CSS', "page.locator('#file-list button', has_text='stereo.wav') — результат файла."],
    ['XPath', "//dt[.='Частота дискретизації']/following-sibling::dd — значення метаданих."],
    ['Role', "get_by_role('button', name='Почати аналіз') — доступна кнопка."],
    ['Label / text', "get_by_label('Канал', exact=True); get_by_text('Дані спектра', exact=True)."],
    ['Текст / атрибути', 'to_have_text, to_contain_text, to_have_attribute, to_have_title.'],
    ['Структура / видимість', 'to_have_count, to_be_visible, to_be_hidden, not_to_be_empty.'],
    ['Числа / порядок', 'pytest.approx(.6, abs=.002); assert amplitudes == sorted(..., reverse=True).'],
    ['Очікування', 'expect_response для POST /api/runs; expect(data-state=completed, timeout=30000); auto-wait дій.']],
 'wait_description': 'Асинхронні результати перевіряються повторюваними expect, а не фіксованою '
    'паузою sleep. Для завершення batch задано 30 с, включно з холодним запуском Python-worker. '
    'Короткий sleep у fixture використано лише для опитування готовності окремого тестового сервера. '
    'Справжній стан busy із PID та назвою файла додатково підтверджено відповіддю API у trace '
    '(progress-observation.json); це стан призначення завдання, а не вимір CPU.',
 'test_log': 'pytest.txt',
 'result_description': f'Фінальний браузерний прогін: 3/3, {match[1]} с. '
    'Стандартний набір після ізоляції браузерних тестів: 45 passed, 1 skipped '
    '(браузерний модуль вмикається через MLT_WEB_TESTS=1). '
    'Попередній спільний прогін: 48 passed in 52.65s. Час є тривалістю виконання тестів, '
    'а не benchmark швидкодії застосунку. Незалежний review: PASS, відкритих blocker/high немає.',
 'screenshots': [['tc01-stereo.png', 'Рисунок 1 — TC-01: другий канал, 880 Гц, метадані та спектр.'],
    ['tc02-filter.png', 'Рисунок 2 — TC-02: highpass 1000 Гц, домінуюча частота 1800 Гц.'],
    ['tc03-file-error.png', 'Рисунок 3 — TC-03: повідомлення про пошкоджений WAV.']],
 'recording_file': 'docs/web_testing/recording_raw.py',
 'test_file': 'test/test_web_ui.py',
 'conclusion': 'Створено локальний вебінтерфейс аналізу WAV та перевірено його через '
    'реальний Chromium. Записано і повторно відтворено сім дій Codegen; три програмні '
    'тести пройшли. Продемонстровано п’ять способів пошуку елементів, зокрема XPath, '
    'перевірки тексту, структури, видимості й чисел, а також очікування HTTP та стану UI. '
    'Пошкоджений WAV не перериває обробку правильного файла.',
 'sources': ['Playwright: Test generator — https://playwright.dev/python/docs/codegen-intro',
    'Playwright: Locators — https://playwright.dev/python/docs/locators',
    'Playwright: Assertions — https://playwright.dev/python/docs/test-assertions',
    'Playwright: Auto-waiting — https://playwright.dev/python/docs/actionability',
    'Код проекту: src/web_ui/, src/batch_proc/, test/test_web_ui.py; фактичні докази — ця папка.'],
 'sha256': {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
}
(HERE / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')
print('Collected verified evidence; real busy-worker telemetry present.')
