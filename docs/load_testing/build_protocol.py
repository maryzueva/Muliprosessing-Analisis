"""Render practical8 from raw-JTL summaries and genuine JMeter GUI screenshots."""
from pathlib import Path
import importlib.util
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PAGES={'homepage':'Головна /','history':'Історія /history','result':'Результат /results/1'}


def f(value):
    return ('—' if value is None else f'{value:.3f}'.rstrip('0').rstrip('.')).replace('.',',')


def blocks(summary,environment):
    yield 'title','ЗВІТ З ПРАКТИЧНОЇ РОБОТИ № 8'
    yield 'p','Тема: Навантажувальне тестування вебдодатка засобами Apache JMeter.'
    yield 'h','1. Мета та об’єкт тестування'
    yield 'p',('Дослідити час відповіді, пропускну здатність, відхилення та частку помилок '
        'локального вебдодатка командного проекту WAV-аналізу. Побудувати Test Plan для '
        '10,100,1000 та 10000 віртуальних користувачів; перевірити кілька HTML-сторінок, '
        'стресове навантаження та вплив обсягу збережених даних.')
    yield 'table',[['Сторінка','Призначення та робота сервера'],
        ['GET /','Головна сторінка аналізу WAV: статичний HTML.'],
        ['GET /history','Окрема HTML-сторінка останніх 50 запусків; читає SQLite і формує посилання на результати.'],
        ['GET /results/1','Окрема HTML-сторінка реального stereo WAV: metadata, два SVG-спектри, піки та таблиці даних; читає SQLite/NPZ.']]
    yield 'p',('Це три справжні HTML-відповіді, а не різні назви JSON API. Для роботи додано '
        'server-rendered сторінки історії та результату. JMeter вимірює HTTP-відповідь '
        'сервера; браузерний JavaScript, завантаження CSS та малювання сторінки тут не вимірюються.')
    yield 'h','2. Середовище та встановлення'
    yield 'p',environment['description']
    yield 'p',('Apache JMeter 5.6.3 завантажено з офіційного сайту; SHA-512 архіву звірено '
        'з офіційним checksum (download-verification.json). Для вимірювань використано '
        'окремі навчальні БД; звичайна історія вебдодатка та вихідний WAV не змінювалися.')
    yield 'code','''python docs/load_testing/prepare_data.py
python -m web_ui --port 8020 --data-dir .mlt-web/load-testing/baseline
# В іншому терміналі:
python -m web_ui --port 8021 --data-dir .mlt-web/load-testing/volume
python docs/load_testing/make_plans.py
python docs/load_testing/run_load.py'''
    yield 'p',('Baseline:1 справжній запуск із PCM16 stereo WAV,8000 Гц,1 с, тони 440/880 Гц. '
        'Volume:10000 додаткових синтетичних завершених записів без файлових результатів '
        'та той самий справжній WAV-запуск; разом 10001 запис. Це тест обсягу історії, '
        'а не 10001 фактично виконана FFT-операція.')
    yield 'h','3. Test Plan та параметри Thread Group'
    yield 'p',('test-plan.jmx містить 7 груп і 21 native Graph Results. У кожній групі: '
        'HTTP Request Defaults (127.0.0.1, HTTP, порт 8020 або 8021, HttpClient4), '
        'три HTTP Request із відповідними Path та перевірка коду 200. '
        'Connect timeout2000 мс, response timeout5000 мс; Same user on each iteration '
        'і Delay Thread creation until needed увімкнено; помилки не зупиняють наступні samples.')
    yield 'table',[['Група','VU; ramp-up; loop count; очікувані samples; зафіксований максимум active']]+[
        [c['case']['name'],f"{c['case']['users']} VU; {c['case']['ramp']} с; loops={c['case']['loops']}; "
          f"{c['expected_samples']} samples; active={c['peak_active_threads_observed']}"] for c in summary['cases']]
    yield 'p',('Кількість VU — загальна кількість створених користувачів групи. Через ramp-up '
        'та відкладене створення потоків вона не дорівнює одночасній конкуренції. '
        'Для 10000 VU в JTL зафіксовано 10000 різних threadName,30000 samples та максимум 935 '
        'active threads на момент sample. Це не тест 10000 одночасно активних користувачів.')
    for case in ['load_10','load_100','load_1000','load_10000']:
        yield 'image',(f'screenshots/thread-{case}.png',f'Параметри Thread Group — {case}.')
    yield 'h','4. Виконання й спосіб розрахунку'
    yield 'p',('Вимірювання виконано в CLI, з вимкненими графічними listeners у plans/*.jmx '
        'та JVM heap512MiB. Групи запускалися послідовно, між прогонами — пауза 3 с. '
        'Контроль 1 VU×20 циклів виконано окремо після основних сценаріїв. '
        'Усі 7 сценаріїв завершили задану кількість samples і користувачів; разом 36690 '
        'вимірюваних HTTP-запитів. Return code0 JMeter означає завершення генератора, '
        'а не відсутність HTTP-помилок.')
    yield 'code','\n'.join([
        'java -Xms128m -Xmx512m -Xss256k -Djava.awt.headless=true '+chr(92),
        '  -jar /tmp/apache-jmeter-5.6.3/bin/ApacheJMeter.jar -n '+chr(92),
        '  -t docs/load_testing/plans/load_10000.jmx '+chr(92),
        '  -l docs/load_testing/results/load_10000.jtl '+chr(92),
        '  -j docs/load_testing/results/load_10000.log '+chr(92),
        '  -Jjmeter.save.saveservice.thread_counts=true '+chr(92),
        '  -Jjmeter.save.saveservice.hostname=false -Jsummariser.interval=10'])
    yield 'p',('Raw JTL збережено без перезапису. summarize.py виділяє сторінки за label '
        'та рахує mean, median, p95 (nearest rank), population standard deviation, '
        'error rate та throughput. У таблицях throughput подано у samples/с, '
        'у native Graph Results — у samples/хв. Обидва включають невдалі samples; '
        'це не кількість лише успішних відповідей. Mean/σ/p95 нижче охоплюють усі '
        'спроби; окремий mean200 використано для порівняння успішних відповідей.')
    yield 'h','5. Числові результати'
    for c in summary['cases']:
        yield 'label',c['case']['name']
        yield 'table',[['Сторінка','n; mean/σ/p95,мс; mean200,мс; samples/с; помилки']]+[
            [PAGES[name],f"n={p['samples']}; mean={f(p['mean_ms'])}; σ={f(p['deviation_ms'])}; "
             f"p95={f(p['p95_ms'])}; mean200={f(p['successful_mean_ms'])}; "
             f"rate={f(p['throughput_rps'])}; errors={f(p['error_percent'])}%"] for name,p in c['pages'].items()]
    yield 'h','6. Graph Results: Throughput та Deviation'
    yield 'p',('Після вимірювань per-page JTL відкрито у справжньому GUI JMeter через '
        'ResultCollector.loadExistingFile. У Graph Results увімкнено Throughput та Deviation, '
        'інші серії вимкнено. PNG — системні screenshots конкретної панелі JMeter; '
        'CaptureJMeter.java лише керує GUI, збільшує шрифт для читабельності та знімає '
        'саме вікно JMeter через screencapture за window ID та обрізає його до native-панелі. '
        'Графіки та числові значення не малювалися вручну. '
        'verify_native.py звірив counters усіх 21 native графіків із raw JTL, '
        'з урахуванням округлення native-полів.')
    for case in ['load_10','load_100','load_1000','load_10000','stress_500','volume_100']:
        for name in PAGES:
            c=next(item for item in summary['cases'] if item['case']['name']==case)
            p=c['pages'][name]
            yield 'image',(f'screenshots/graph-{case}_{name}.png',
                f"Graph Results — {case}, {PAGES[name]}; n={p['samples']}, errors={f(p['error_percent'])}%.")
    yield 'h','7. Найповільніша сторінка та моделі навантаження'
    control=next(c for c in summary['cases'] if c['case']['model']=='control')
    yield 'p',('У контролі без помилок найповільніша сторінка — /results/1: '
        f"mean={f(control['pages']['result']['successful_mean_ms'])}мс, проти "
        f"{f(control['pages']['history']['successful_mean_ms'])}мс для /history та "
        f"{f(control['pages']['homepage']['successful_mean_ms'])}мс для /. "
        'На відміну від статичної головної, результат потребує читання NPZ, '
        'підготовки точок і HTML зі спектральними даними.')
    yield 'p',('Stress:500VU за 1 с,2 цикли,3000samples — різке підвищення конкуренції; '
        'зафіксовано 500 active та 71,8% помилок. Load10000:21267/30000 невдалих '
        'samples (70,89%):9545 HTTP500,10920 connect timeouts,802 read timeouts. '
        'Генератор завершив усіх користувачів, OutOfMemoryError у його логах немає.')
    yield 'p',('Volume:100VU, ramp3 с і 1 цикл, як у load100, але 10001 запис історії замість 1. '
        'Найповільнішою стає /history: mean успішних відповідей 2494,579 мс '
        '(у load100 —128,357 мс); її частка помилок 62%. Отже, рейтинг залежить від '
        'сценарію, а помилкові швидкі відповіді 500 не слід трактувати як прискорення.')
    yield 'h','8. Підтверджений дефект та обмеження висновків'
    yield 'p',('У server trace підтверджено sqlite3.OperationalError: database is locked '
        'під час ResultStore.__init__ → executescript(schema.sql) у конкурентних GET. '
        'Поточна реалізація повторює SQL-ініціалізацію на кожному відкритті connection; '
        'schema.sql містить також запис PRAGMA user_version. Точну внутрішню SQL-інструкцію '
        'окремим tracer не визначали. Доказ — diagnostics.json. Під час цього тестування '
        'дефект не виправляли; рекомендовано винести створення схеми з гарячого шляху '
        'запитів і повторити ті самі сценарії після виправлення.')
    yield 'p',('У 10 VU вже 2/30 помилок, тому безпечний конкурентний рівень серед 10–10000 '
        'не підтверджено. Контроль 1 VU пройшов без помилок, але точний поріг між 1 та 10 '
        'не вимірювали. Сервер — Flask/Werkzeug development server, SQLite; генератор '
        'і сервер працюють на одному Mac. Проведено по одному прогону сценарію без '
        'статистичних довірчих інтервалів. Результати характеризують цей локальний '
        'checkout та середовище, а не production-кластер.')
    yield 'h','9. Перевірки та висновок'
    yield 'p',('Функціональний host suite:51 passed,1 skipped in 25.46 s; три нові cases '
        'перевіряють HTML-навігацію, справжні metadata/спектри, escaping та HTTP404/500. '
        'Фінальний smoke JMX:1 VU×1 цикл,3 samples,0 errors. Native Graph/JTL counters '
        'усіх 21 графіків збігаються. Функціональні PASS не означають, що застосунок '
        'витримав навантаження: навантажувальні сценарії виявили помилки, наведені вище.')
    yield 'p',('Виконано JMeter-тестування трьох HTML-сторінок із 10,100,1000,10000 VU '
        'та додатковими control/stress/volume моделями. Визначено повільну сторінку '
        'контрольного сценарію та зміну вузького місця при великій історії. '
        'Першочергова проблема — стабільність доступу до SQLite під конкурентними GET. '
        'Raw JTL, JMX, screenshots, summary та commands збережено для відтворення.')
    yield 'h','Джерела'
    for source in ['Apache JMeter download: https://jmeter.apache.org/download_jmeter.cgi',
        'Apache JMeter Best Practices: https://jmeter.apache.org/usermanual/best-practices.html',
        'Graph Results / Thread Group reference: https://jmeter.apache.org/usermanual/component_reference.html',
        'Код та докази: src/web_ui/, docs/load_testing/, test/test_html_pages.py.']:
        yield 'p',source


if __name__=='__main__':
    environment=json.loads((HERE/'evidence.json').read_text())
    for name,digest in environment['sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Stale evidence: '+name)
    spec=importlib.util.spec_from_file_location('report_layout',ROOT/'docs/web_testing/build_protocol.py')
    renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer);renderer.HERE=HERE
    renderer.render(list(blocks(json.loads((HERE/'summary.json').read_text()),environment)),
        title='Навантажувальне тестування вебдодатка засобами JMeter',image_max_height=300)
    print('Built practical8 DOCX/PDF/TXT from real JMeter results.')
