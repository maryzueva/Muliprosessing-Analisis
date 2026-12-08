# Практична робота №8 — Apache JMeter

Об’єкт: власний локальний WAV-вебдодаток. Окремі HTML-сторінки `/`, `/history`,
`/results/1`; це не підміна кількох сторінок одним JSON API. Готовий протокол:
`protocol.pdf`, `protocol.docx`, `protocol.txt`; комплект для здавання — `submission.zip`.

## Реальний результат

Виконано7 сценаріїв,36690 вимірюваних HTTP samples. Усі заплановані users/samples
створені, але навантаження виявило дефект SQLite та HTTP/transport errors:

| Сценарій | VU | Ramp-up,с | Loops | Samples | Active max у JTL | Помилки,% |
|---|---:|---:|---:|---:|---:|---:|
| control_1 |1|1|20|60|1|0|
| load_10 |10|1|1|30|5|6.667|
| load_100 |100|3|1|300|19|31.667|
| load_1000 |1000|15|1|3000|168|53.567|
| load_10000 |10000|120|1|30000|935|70.89|
| stress_500 |500|1|2|3000|500|71.8|
| volume_100 |100|3|1|300|56|41|

10000 VU тут є загальною кількістю користувачів із ramp-up/delayed creation,
**не10000 одночасно активних потоків**. Максимум935 зафіксований у JTL samples.
У контролі найповільніша `/results/1`:46.5мс mean, `/history`:4.65мс, `/`:3.85мс.
У volume найдовший mean успішних відповідей у `/history`:2494.579мс.

Підтверджено `sqlite3.OperationalError: database is locked` у
`ResultStore.__init__ → executescript(schema.sql)` під паралельними GET.
Дефект під час вимірювань не виправляли. Низькі latency помилкових500 не означають
прискорення. Код0 JMeter означає завершення генератора, а не відсутність errors.

## Встановлення JMeter

Офіційна сторінка: <https://jmeter.apache.org/download_jmeter.cgi>.
Використано5.6.3, SHA-512 архіву перевірено (`download-verification.json`).
На цьому хості JMeter розпаковано у `/tmp/apache-jmeter-5.6.3`, Java25.0.2,
Mac8GiB RAM/8logical CPUs. Генератор і Flask працювали на одному комп’ютері.
Ці вимірювання не визначають production-capacity чи статистичні confidence intervals.

## Ізольовані дані та сервери

Після активації проектного `.venv`, з кореня repo:

```sh
python -m pip install -e '.[web,test]'
python docs/load_testing/prepare_data.py
python -m web_ui --port 8020 --data-dir .mlt-web/load-testing/baseline
# В іншому терміналі:
python -m web_ui --port 8021 --data-dir .mlt-web/load-testing/volume
```

`prepare_data.py` відмовляється перезаписувати вже створену БД.
Baseline має1 реальний WAV run; volume —10000 synthetic empty completed run records
та1 справжній WAV run. Це10001 metadata records, не10001 FFT-обчислення.
Dataset/resultID1 відтворюються з `docs/api_testing/fixtures/stereo.wav`.
Дані в ignored `.mlt-web/load-testing/`, звичайну історію UI8000 не видаляли.

## Test Plan та вимірювання

```sh
python docs/load_testing/make_plans.py
python docs/load_testing/run_load.py
```

`test-plan.jmx` — GUI-план із7 groups/21 Graph Results; `plans/*.jmx` — ті самі
HTTP settings, із disabled graphical listeners для вимірювань. GUI metadata
HTTP Defaults (порожній Arguments) нормалізовано після першого CLI run; request
параметри не змінювалися, фінальний smoke1VU×1loop дав3samples/0errors.

Defaults:127.0.0.1 HTTP8020/8021; HttpClient4; connect2000ms/response5000ms;
GET Paths для3 сторінок; response-code assertion200; keepalive; без embedded
resources. Loop count/ramp-up — таблиця вище, continue after errors.

Не запускайте великі навантаження через GUI з активними Graph Results.
Apache рекомендує CLI та мінімум listeners. Wrapper використовує JVM heap512MiB,
Xss256KiB, зберігає raw JTL/логи/параметри/CPU-RSS observations. Між сценаріями3с.
Контроль1VU додано після основної серії командою:

```sh
python docs/load_testing/run_load.py --cases control_1
```

Wrapper відмовляється перезаписувати JTL. Для нового повторного вимірювання
візьміть команду з `execution.json` та задайте нові шляхи `-l`/`-j`, наприклад
`/tmp/jmeter-repeat-load100.jtl`. Збережений прогін не потрібно перезаписувати.

## Справжні Graph Results та screenshots

```sh
python docs/load_testing/summarize.py
swiftc docs/load_testing/JMeterWindow.swift -o /tmp/kp4-jmeter-window-info
javac -cp '/tmp/apache-jmeter-5.6.3/lib/ext/*:/tmp/apache-jmeter-5.6.3/lib/*' \
  -d /tmp docs/load_testing/CaptureJMeter.java
java -Xms128m -Xmx512m \
  -cp '/tmp:/tmp/apache-jmeter-5.6.3/lib/ext/*:/tmp/apache-jmeter-5.6.3/lib/*' \
  CaptureJMeter /tmp/apache-jmeter-5.6.3 docs/load_testing
python docs/load_testing/verify_native.py
```

`CaptureJMeter.java` відкриває **реальний GUI JMeter**, читає filtered JTL через
ResultCollector.loadExistingFile, встановлює Throughput/Deviation checkbox,
збільшує шрифт та знімає панель системним macOS screencapture за ID саме вікна JMeter (без інших вікон),
після чого Pillow обрізає лише рамку до координат native-панелі без зміни її пікселів. Дані/числа не
підмінюються, графіки не перемальовані вручну. Усі21 native counters зіставлено
з raw JTL (`native-graph-metrics.tsv`, `native-verification.json`). `screenshots/`
містить29 справжніх знімків:21graph,7ThreadGroup,1overview. Ранні GUI startup/Robot
проби не є доказами вимірювань; у screenshots збережено фінальні коректні кадри.

Native Throughput — samples/minute; `summary.json` — samples/second. Обидва
враховують errors. `deviation_ms` — population standard deviation, p95 — nearest
rank; окремі successful_mean_ms потрібні для порівняння успішних відповідей.

## Перевірки та звіт

```sh
python -m pytest test -q
python -m pip install -r docs/load_testing/requirements-report.txt
python docs/load_testing/collect_evidence.py
python docs/load_testing/build_protocol.py
```

Host suite:51passed1skipped25.46s (браузерний module opt-in). Додано3 HTML cases.
Останній smoke: `results/smoke-final-3.jtl`,3samples/0errors. Попередній
`smoke-final.jtl` містить60samples через control-style20loops; він також безerrors,
але не використовується як фінальний1loop smoke. `summary.json` рахує лише7 основних
сценаріїв із `cases.json`, smoke-файли до36690 не входять.

`diagnostics.json` містить реальний redacted-path stacktrace. `execution.json`
містить фактичні CLI commands/exit statuses/resource observations; `evidence.json`
фіксує SHA-256 джерел і даних. `results/*.jtl` — raw/filtered CSV, придатні для
відкриття в JMeter. PDF/DOCX використовують той самий A4/Arial layout, що й попередні
погоджені протоколи. Архів не включає приватні БД, credentials або binary JMeter.

Classroom не завантажено: потрібні target task URL і доступ; номер8 користувач
підтвердив. Підготовлено `submission.zip` для здавання.
