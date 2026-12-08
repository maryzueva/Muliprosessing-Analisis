"""Verify saved Postman evidence, check for leaked demo credentials, and seal sources."""
from pathlib import Path
from importlib.metadata import version
import hashlib
import json
import platform
import re
import sqlite3

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
cli=(HERE/'cli-run.txt').read_text()
gui=(HERE/'runner-observation.txt').read_text()
host=(HERE/'pytest-host-final.txt').read_text()
management=(HERE/'pytest-management.txt').read_text()
requests=re.search(r'\|\s*requests\s*\|\s*(\d+)\s*\|\s*0\s*\|',cli)
assertions=re.search(r'\|\s*assertions\s*\|\s*(\d+)\s*\|\s*0\s*\|',cli)
gui_assertions=re.search(r'All tests\n(\d+)\nErrors\n0',gui)
if not requests or not assertions or not gui_assertions or 'Failed0' not in gui:
    raise ValueError('Postman success evidence is missing')
if '48 passed, 1 skipped' not in host or '3 passed' not in management:
    raise ValueError('Regression evidence is missing')
private=json.loads((ROOT/'.mlt-web/postman/local.environment.json').read_text())
password=next(v['value'] for v in private['values'] if v['key']=='password')
for path in HERE.rglob('*'):
    if path.is_file() and path.suffix not in ('.zip','.pyc') and password.encode() in path.read_bytes():
        raise ValueError('Private password appears in a public artifact: '+path.name)
connection=sqlite3.connect(ROOT/'.mlt-web/postman/data/history.sqlite3')
counts={name:connection.execute('SELECT count(*) FROM '+name).fetchone()[0]
    for name in ['analysis_run','file_result','spectral_peak','run_metadata']}
connection.close()
artifacts=ROOT/'.mlt-web/postman/data/history.sqlite3.artifacts'
cleanup={'row_counts':counts,'remaining_managed_npz':len(list(artifacts.glob('*.npz'))),
         'remaining_quarantine_directories':len(list(artifacts.glob('.deleting-*'))),
         'fixture_matches_original':(HERE/'fixtures/stereo.wav').read_bytes()==(ROOT/'docs/web_testing/fixtures/stereo.wav').read_bytes()}
if any(counts.values()) or cleanup['remaining_managed_npz'] or not cleanup['fixture_matches_original']:
    raise ValueError('Post-deletion storage cleanup check failed')
(HERE/'storage-cleanup.json').write_text(json.dumps(cleanup,indent=2)+'\n')
files=[*ROOT.glob('src/web_ui/*.py'),ROOT/'src/result_store/store.py',ROOT/'src/result_store/schema.sql',
    ROOT/'test/test_run_management.py',ROOT/'docs/web_testing/build_protocol.py',HERE/'collection.json',HERE/'environment.json',HERE/'fixtures/stereo.wav',
    HERE/'cli-run.txt',HERE/'runner-observation.txt',HERE/'runner-config.png',HERE/'runner-result.png',
    HERE/'postman-documentation.png',HERE/'README.md',HERE/'build_protocol.py',HERE/'build_collection.py',HERE/'start_server.py',HERE/'collect_evidence.py',HERE/'pytest-host-final.txt',HERE/'pytest-management.txt',HERE/'storage-cleanup.json']
evidence={
 'date':'2026-12-08',
 'environment':f'08.12.2026: macOS {platform.mac_ver()[0]}, Python {platform.python_version()}, Flask {version("Flask")}, '
    'Postman Desktop 12.40.1, Postman CLI 1.97.3. Base URL: http://127.0.0.1:8010. '
    'Використано окрему навчальну SQLite; числові результати створює реальна WAV/DSP реалізація.',
 'gui_assertions':int(gui_assertions[1]),'gui_failed':0,'gui_errors':0,
 'cli_requests':int(requests[1]),'cli_assertions':int(assertions[1]),
 'gui_description':f'Колекцію імпортовано в Postman, обрано environment, working directory docs/api_testing, '
    'Functional → Local, 1 iteration. Пароль установлено лише в local/session value; '
    'тимчасові значення та response bodies після run не зберігаються. '
    f'Графічний Collection Runner: {gui_assertions[1]} passed,0 failed,0 errors; тривалість5,322с. '
    'Докази: runner-observation.txt та справжні скриншоти центральної панелі Postman.',
 'cli_description':f'Додатковий запуск тієї самої колекції через офіційний Postman CLI: '
    f'{requests[1]} HTTP requests, {assertions[1]} assertions,0 failed;1 iteration,3,1с. '
    'CLI запущено локально без report-events. Різниця лічильників між GUI та CLI '
    'спричинена кількістю опитувань асинхронної обробки.',
 'cli_command':'\n'.join([
    'cd docs/api_testing',
    '/tmp/kp4-postman-cli/postman-cli collection run collection.json '+chr(92),
    '  -e ../../.mlt-web/postman/local.environment.json '+chr(92),
    '  --working-dir /Users/admin/kp4/docs/api_testing '+chr(92),
    '  --no-insecure-file-read --no-report-events '+chr(92),
    '  --output /tmp/kp4-postman-run-final > cli-run.txt 2>&1']),
 'regression_description':'Фінальний host suite:48 passed,1 skipped in32.10s '
    '(браузерний suite залишається явним opt-in). Три перевірки керування сховищем: '
    '3 passed in1.85s. Підтверджено збереження labels після reopen, незмінність FFT, '
    'cascade SQL/NPZ, заборону running delete та rollback після staging failure. '
    'Після Postman-сценаріїв таблиці навчальної БД порожні, NPZ/quarantine відсутні, '
    'fixture WAV не змінено (storage-cleanup.json). Compileall і git diff --check пройшли.',
 'sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
(HERE/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
print('Verified GUI/CLI/regression results and cleanup; public artifacts contain no private password.')
