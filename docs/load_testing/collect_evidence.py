"""Seal real JMeter results and GUI evidence without confusing errors with PASS."""
from pathlib import Path
from importlib.metadata import version
import csv
import hashlib
import json
import platform
import subprocess
import xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
summary=json.loads((HERE/'summary.json').read_text())
assert len(summary['cases'])==7
assert all(case['complete'] for case in summary['cases'])
assert sum(case['samples'] for case in summary['cases'])==36690
assert not any(case['generator_out_of_memory'] for case in summary['cases'])
verification=json.loads((HERE/'native-verification.json').read_text())
assert len(verification)==21 and all(row['matches_jtl'] for row in verification)
assert len(list((HERE/'screenshots').glob('*.png')))==29
with (HERE/'results/smoke-final-3.jtl').open() as stream:
    smoke=list(csv.DictReader(stream))
assert len(smoke)==3 and all(row['success']=='true' and row['responseCode']=='200' for row in smoke)
assert '51 passed, 1 skipped' in (HERE/'pytest-host.txt').read_text()
for case in summary['cases']:
    tree=E.parse(HERE/'plans'/(case['case']['name']+'.jmx'))
    assert int(tree.find('.//stringProp[@name="ThreadGroup.num_threads"]').text)==case['case']['users']
    assert int(tree.find('.//stringProp[@name="ThreadGroup.ramp_time"]').text)==case['case']['ramp']
    assert all(node.attrib['enabled']=='false' for node in tree.findall('.//ResultCollector'))
files=[p for p in HERE.rglob('*') if p.is_file() and p.suffix not in ('.pyc','.zip') and p.name not in ('evidence.json','protocol.pdf','protocol.docx','protocol.txt') and '__pycache__' not in p.parts]
files += [ROOT/'src/web_ui/app.py',ROOT/'src/web_ui/static/index.html',*ROOT.glob('src/web_ui/templates/*.html'),
    ROOT/'src/result_store/store.py',ROOT/'src/result_store/schema.sql',ROOT/'pyproject.toml',ROOT/'test/test_html_pages.py',
    ROOT/'docs/web_testing/build_protocol.py',ROOT/'docs/api_testing/fixtures/stereo.wav']
java=subprocess.run(['java','-version'],capture_output=True,text=True)
evidence={'date':'2026-12-08','description':f'macOS {platform.mac_ver()[0]}, Python {platform.python_version()}, '
    f'Flask {version("Flask")}, Apache JMeter5.6.3, Temurin Java25.0.2; Mac8GiB RAM,8logical CPUs. '
    'JVM heap512MiB, stack256KiB. Сервіс — Flask/Werkzeug development server із SQLite; '
    'генератор і сервер на одному хості, без ізоляції від звичайних фонових програм.',
    'java_version':(java.stdout+java.stderr).strip(),'total_measured_samples':36690,'measurement_cases_complete':True,
    'all_load_requests_successful':False,'native_graphs_verified':21,'screenshots':29,
    'slowest_clean_control':summary['slowest_page_control'],
    'sha256':{str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(set(files))}}
(HERE/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
print('Verified36690 real samples,21 native graphs,29 screenshots; target load errors retained explicitly.')
