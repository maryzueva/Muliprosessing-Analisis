# MLT: читання WAV та цифрова обробка сигналів

Модуль `audio_io` (MLT-4) читає WAV-файли,
а `signal_proc` (MLT-5) фільтрує звук, обчислює спектр і знаходить основні
частоти. Вони передають дані через `audio_contracts.AudioPacket`.
Початкові файли не змінюються.

Для MLT-2 також визначено легке завдання `audio_contracts.FileJob` і
виконання одного WAV через `batch_proc.process_file`: читання та DSP в одному
worker-контексті, результат або корельована помилка. `batch_proc.WorkerPool`
керує повторно використовуваними spawn-процесами, а `iter_batch` поступово
видає результати паралельного batch у порядку завершення. `run_batch` збирає
повні результати в словник за `source_id` у головному процесі. Межі процесів
та API: [docs/MLT2.md](docs/MLT2.md).

## Паралельний запуск зі збереженням історії

`result_store` зберігає історію в SQLite: запуск → результат файла →
спектральний пік. Окремий SQL-сервер і вебінтерфейс не потрібні.
Потрібна SQLite **3.37+** із JSON-функціями; версію перевіряє модуль при
відкритті БД. Python має стандартний драйвер `sqlite3`.

```sh
.venv/bin/python -m batch_proc run --db /tmp/analysis.sqlite3 --workers 2 first.wav broken.wav last.wav
.venv/bin/python -m batch_proc history --db /tmp/analysis.sqlite3
.venv/bin/python -m batch_proc history --db /tmp/analysis.sqlite3 --run-id RUN_ID
```

Фільтрація й обмеження списку піків:

```sh
.venv/bin/python -m batch_proc run --db /tmp/analysis.sqlite3 --workers 2 --filter lowpass --cutoff-hz 600 --max-peaks 3 first.wav
```

CLI `run` друкує JSONL-події початку запуску, завершення файлів і підсумку.
Код завершення: `0` — усі файли успішні, `1` — є помилки файлів після обробки
всього списку, `2` — помилка аргументів/інфраструктури, `130` — переривання.
Аварія одного worker-а дає помилку його файла; інші та наступні файли
продовжуються. Запис у SQLite виконується лише в головному процесі.

Готова демонстрація з двома правильними WAV і пошкодженим між ними:

```sh
.venv/bin/python examples/batch_demo.py
```

Вона створює новий тимчасовий каталог, залишає в ньому файли й історію та
друкує команду повторного перегляду. Очікування: 2 успіхи, 1 помилка.
Збережені результати складаються з файла БД **і** сусіднього каталогу
`analysis.sqlite3.artifacts/` із повними числовими масивами NPZ. Для
перенесення/резервної копії потрібні обидві частини; не копіюйте їх посеред
запису. Подробиці API, SQL і обмежень — [MLT2.md](docs/MLT2.md).

## Встановлення

Потрібен Python 3.10 або новіший.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

У Windows замість `.venv/bin/python` використовуй `.venv\Scripts\python.exe`.

## MLT-4: швидкий запуск

Показати параметри одного або кількох файлів:

```bash
.venv/bin/python -m audio_io mono.wav broken.wav stereo.wav
```

Для кожного файла програма показує успіх і параметри або зрозумілу помилку.
Після помилки вона переходить до наступного файла. Наприкінці виводиться
кількість успішних і невдалих читань. Код завершення — `0`, якщо все прочитано,
і `1`, якщо хоча б один файл не прочитано; обробляються всі передані файли.

Демонстрація без підготовки власних WAV:

```bash
.venv/bin/python examples/wav_demo.py
```

Вона створює тимчасові моно, стерео, пошкоджений і порожній файли та показує,
що після помилки посередині списку правильний стереофайл також читається.
Очікуваний підсумок: 2 успішні файли й 2 повідомлення про помилки.
Це консольна демонстрація MLT-4; паралельний запуск доступний через окремий
CLI MLT-2 вище. Вебінтерфейс MLT-3 реалізовуватиметься останнім.

### API читання

```python
from audio_contracts import AudioReadError
from audio_io import WavSource, read_wav_batch, read_wav_details
from signal_proc import process_signal

sources = [
    WavSource("mono.wav", source_id="selection-1"),
    WavSource("broken.wav", source_id="selection-2"),
    WavSource("stereo.wav", source_id="selection-3"),
]
for result in read_wav_batch(sources):
    if isinstance(result, AudioReadError):
        print(result.source_id, result.message)
        continue
    processed = process_signal(result)
    print(processed.source_id, processed.peaks_by_channel)

# Коли також потрібна розрядність для показу користувачу:
details = read_wav_details("mono.wav", source_id="metadata-example")
if not isinstance(details, AudioReadError):
    print(details.bits_per_sample, details.encoding)
    print(details.packet.duration_seconds)
```

`read_wav(path, *, source_id, source_name=None)` повертає `AudioPacket` або
`AudioReadError`. `read_wav_details(...)` додатково повертає WAV-розрядність і
кодування в `WavFile`; готовий пакет міститься в `WavFile.packet`.
Спільний `AudioPacket` залишається без змін. `source_id` задає викликач;
у межах одного пакета ідентифікатори мають бути різними, навіть якщо назви
файлів однакові. Дубльований/порожній ID — помилка виклику API (`ValueError`).

`read_wav_batch` читає послідовно й видає результат кожного файла окремо,
без збереження всіх аудіомасивів усередині модуля. Порожній список означає,
що файлів не вибрано: результатів немає. Паралельне виконання — задача MLT-2.

### Підтримувані WAV та помилки

- RIFF/WAVE: PCM 8, 16, 24, 32 біти; IEEE float 32 та 64 біти.
- Моно, стерео й інші кількості каналів зберігаються окремо. Частота
  дискретизації має бути додатною; 8000 та 16000 Гц — приклади, не обмеження.
- Розрядність береться із заголовка файла. Наприклад, PCM24 зберігається
  SciPy в `int32` з вирівнюванням старших бітів; це все ще 24-бітний WAV.
  MLT-5 правильно нормалізує цей тип. Float зберігає свій масштаб.
- Вміст перевіряється незалежно від розширення та регістру імені.
  Допоміжні WAV-блоки з коректною довжиною дозволені.
- Перевіряються довжини RIFF і блоків, наявність `fmt`/`data`, узгодженість
  параметрів, повні кадри та кількість реально декодованих кадрів.
- RIFX, RF64/BW64, WAVE_FORMAT_EXTENSIBLE, стиснені WAV та інші розрядності
  в цій версії повертають `unsupported_format`.

| Код | Що означає |
| --- | --- |
| `empty_audio` | Файл 0 байтів або WAV без звукових кадрів |
| `invalid_wav` | Неправильний заголовок, обірвані/неузгоджені дані, NaN або Inf |
| `unsupported_format` | Розпізнаний, але непідтримуваний різновид WAV чи кодування |
| `read_failed` | Немає файла, немає доступу, шлях до папки або помилка читання |

Докладніше про перевірки й пояснення для захисту: [docs/MLT4.md](docs/MLT4.md).

## MLT-5: цифрова обробка сигналів

Модуль реалізує задачі MLT-23/9 (фільтрація), MLT-24/10 (FFT) та
MLT-25/11 (пошук домінуючих частот).

### Приклад

```python
import numpy as np
from audio_contracts import AudioPacket
from signal_proc import FilterConfig, process_signal

sample_rate = 8_000
time = np.arange(sample_rate) / sample_rate
samples = 0.8 * np.sin(2 * np.pi * 440 * time)
samples += 0.3 * np.sin(2 * np.pi * 1_000 * time)

input_packet = AudioPacket(
    source_id="generated-two-tone",
    source_name="generated-two-tone",
    sample_rate_hz=sample_rate,
    samples=samples,
)
packet = process_signal(
    input_packet,
    filter_config=FilterConfig(kind="lowpass", cutoff_hz=600),
)
print(packet.peaks_by_channel[0])
next_stage_payload = packet.to_payload()
```

Читання WAV та передавання його до MLT-5:

```python
from audio_contracts import AudioReadError
from audio_io import read_wav
from signal_proc import process_signal

input_packet = read_wav("example.wav", source_id="example-1")
if isinstance(input_packet, AudioReadError):
    print(input_packet.message)
else:
    packet = process_signal(input_packet)
    print(packet.peaks_by_channel)
```

## Контракт між читанням файлів і DSP

Кожен успішно декодований файл передається як один `audio_contracts.AudioPacket` версії 1. У пакеті є унікальний у межах запуску `source_id`, необов'язкове ім'я файла `source_name`, `sample_rate_hz` і `samples`. Моно зберігається як масив `(кадри, 1)`, багатоканальний сигнал — `(кадри, канали)`. Масив має бути числовим і C-contiguous; integer PCM передається у вихідному масштабі, float — у вихідному масштабі. `signal_proc` виконує нормалізацію integer PCM.

Читач файлів повертає `AudioReadResult`: для успіху — `AudioPacket`, для помилки окремого файла — малий `AudioReadError` із `source_id`, `error_code` і повідомленням. Оркестратор записує помилку й продовжує інші файли; `process_signal` приймає лише успішний `AudioPacket`.

Для процесів передавай сам dataclass через `multiprocessing.Queue`, а не JSON/base64 із великими масивами. Пакет — pickle-сумісний; після створення/передачі не змінюй `samples`. Черга серіалізує масив і може його копіювати. Якщо виміри покажуть, що це вузьке місце для великих WAV, наступним кроком може бути shared-memory дескриптор зі схемою тієї самої metadata; зараз цей рівень складності не потрібний.

Кожен функціональний модуль матиме власний пакет у `src/` (наприклад, `src/signal_proc/`). Спільні типи передачі даних належать `src/audio_contracts/`, щоб модулі не імпортували внутрішню реалізацію один одного.

## Контракт пакета

`process_signal(...)` повертає `SignalPacket` зі схемою версії `1`:

| Поле | Формат і значення |
| --- | --- |
| `source_id` | Ідентифікатор файлу або іншого джерела, переданий викликачем |
| `source_name` | Необов'язкова коротка назва джерела для відображення |
| `sample_rate_hz` | Ціла частота дискретизації |
| `samples` | `float64` NumPy-масив `(кількість кадрів, кількість каналів)` після фільтрації; без фільтра — копія вхідних даних |
| `spectrum.frequencies_hz` | Частоти бінів FFT, масив `(кількість бінів,)` |
| `spectrum.amplitudes` | Односторонні амплітуди, масив `(кількість бінів, кількість каналів)` |
| `spectrum.bin_width_hz`, `window`, `mean_removed`, `amplitude_scale` | Крок частот і правила обчислення спектра, потрібні для інтерпретації результату |
| `peaks_by_channel` | Кортеж списків піків для кожного каналу; у кожному списку піки відсортовані за спаданням амплітуди |
| `filter_config`, `peak_config` | Параметри, з якими отримано результат |
| `frame_count`, `channel_count`, `duration_seconds` | Похідні властивості пакета |

Пакет можна передавати через `multiprocessing.Queue`: його класи визначені
на рівні пакета Python і серіалізуються через `pickle`. Метод `to_payload()`
повертає словник з тими самими даними для інтеграції; великі числові масиви
залишаються NumPy-масивами. Для JSON їх треба зберегти окремо або явно
перетворити, щоб не створювати величезне повідомлення.

Моно-вхід `(кадри,)` приводиться до `(кадри, 1)`. Стерео та інші канали
аналізуються **окремо**, без змішування. Цілочисельний PCM перетворюється
на значення приблизно в межах `[-1, 1]`; `float` зберігає свій масштаб.
Фільтр Баттерворта причинний (`sosfilt`), тому на початку короткого сигналу
можливий перехідний процес. Для спектра віднімається середнє значення й
застосовується вікно Ганна. FFT і список піків описують саме вихідний,
у разі потреби відфільтрований, сигнал.

За замовчуванням повертаються до п'яти піків на канал з амплітудою
щонайменше 5% від найбільшого піка. DC-компонента (0 Гц) не включається.
Точність частоти обмежена кроком FFT `sample_rate_hz / frame_count`;
для сигналів із частотами між бінами результат треба порівнювати з допуском.
Амплітуда такого сигналу також може бути меншою за амплітуду відповідної
синусоїди через розподіл енергії між сусідніми бінами.

## Покриття задач MLT-5

| Вимога | Реалізація |
| --- | --- |
| MLT-23/9: обрати та застосувати фільтр | `FilterConfig`, фільтри низьких і високих частот |
| MLT-23: зберегти оригінал | Вхід копіюється; модуль не записує файли |
| MLT-24/10: FFT, частоти й амплітуди | `SignalSpectrum` у вихідному пакеті |
| MLT-25/11: домінуючі частоти | `peaks_by_channel`, сортування за амплітудою |

Читання пошкодженого WAV перевіряється на етапі MLT-4, а графічне
відображення пакета належить етапу MLT-3. Цей модуль передає їм дані через
описаний вище контракт.


## Локальний вебінтерфейс MLT-3

### Демонстрація у Windows

У PowerShell з кореня репозиторію встановіть проєкт у віртуальне середовище
з Python 3.10+ і підготуйте три WAV-файли:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[web,test]'
.\.venv\Scripts\python.exe examples/batch_demo.py --fixtures-only
.\.venv\Scripts\python.exe -m web_ui --port 8000
```

Відкрийте http://127.0.0.1:8000, завантажте `first.wav`, `broken.wav` і
`stereo.wav` із папки, яку вивела команда підготовки, та запустіть аналіз із
двома процесами. Очікуваний результат — два успішні аналізи й одна помилка
для `broken.wav`. У спектрі `stereo.wav` перемкніть канал, щоб побачити піки
440 і 880 Гц. Оновіть сторінку, щоб перевірити збережену історію.

Браузер звертається до локального сервера через HTTP поверх TCP. Сервер
координує окремі процеси через `multiprocessing.Pipe` і зберігає результати
в SQLite. CLI-демо того самого конвеєра можна запустити в іншому терміналі:

```powershell
.\.venv\Scripts\python.exe examples/batch_demo.py
```

### Запуск у Linux та macOS

```bash
source .venv/bin/activate
python -m pip install -e '.[web]'
python -m web_ui --port 8000
```

Відкрийте `http://127.0.0.1:8000`, виберіть WAV-файли, кількість процесів
(1–4) і за потреби фільтр. Інтерфейс показує реальні призначення файлів
процесам, прогрес за кількістю завершених файлів, окремі помилки та результати.
Після вибору файла доступні характеристики, спектр FFT і впорядковані за
амплітудою домінуючі частоти окремо для кожного каналу. Вихідні WAV не змінюються.
Частота зрізу має бути нижчою за половину частоти дискретизації кожного файла;
помилка параметрів конкретного WAV не перериває решту batch.

Історія та числові артефакти зберігаються в `.mlt-web/` (Git ignore), іншу папку
можна обрати через `--data-dir`. Останні 50 запусків доступні після перезапуску
сервера. Стан призначень worker-ів зберігається лише для поточного запуску
поточної сесії; це busy/idle, а не вимір CPU. Завершуйте поточний аналіз перед
зупинкою сервера: автоматичного відновлення перерваних запусків немає.
Спектр для браузера обмежений приблизно 1600 точками на канал: зберігаються
мінімум і максимум кожного частотного інтервалу та всі знайдені піки;
повні масиви лишаються у сховищі. Для дуже багатоканальних файлів JSON більший.

Сервер слухає лише loopback, перевіряє Host та Origin для POST, приймає до
32 файлів і 64 MiB за запит. Це локальний навчальний інструмент без облікових
записів; не публікуйте його як мережевий сервіс. Upload-копії видаляються після
обробки; історія читається без вихідних WAV. SQLite з’єднання створюються
окремо в кожному потоці, запис результатів відбувається в координаторі.

`iter_batch(..., on_progress=None)` сумісно доповнений необов’язковим callback:
після змін призначень він отримує detached tuple словників з `worker_id`,
`pid`, `state` (`busy`/`idle`/`exited`), `source_id`, `source_name`.
`WorkerPool.snapshot()` повертає такий самий поточний знімок. Callback виконується
в координаторі, його exception видимий caller-у після cleanup пулу; це не CPU
telemetry. Чинні `AudioPacket` і `SignalPacket` schema 1 не змінено.


## API та практична робота № 7 (Postman)

`docs/api_testing/` містить Postman v2.1 колекцію з 17 запитів, безсекретний
відкритий environment, документацію у description запитів та протокол.

```sh
python docs/api_testing/start_server.py
```

Окремий API працює на `http://127.0.0.1:8010`. Навчальна БД і приватний
Postman environment — в ignored `.mlt-web/postman/`; helper створює випадковий
пароль. Для звичайного сервера пароль можна задати через `MLT_API_PASSWORD`
до запуску (`MLT_API_USERNAME` за замовчуванням `operator`). Без password env
login повертає503; існуючий same-origin UI продовжує працювати.

Нові endpoints: `POST /api/auth/login`, `GET /api/auth/me`,
`PATCH /api/runs/<run_id>`, `DELETE /api/runs/<run_id>`. Bearer-токен захищає
identity/PATCH/DELETE, діє3600с та лише до рестарту сервера. Історичні GET
перегляду доступні на loopback. POST без браузерного Origin потребує чинного
токена. Це локальна модель одного оператора, без multi-user ownership.

PATCH змінює лише `title` (≤120) та `note` (≤2000 символів), у додатковій
`run_metadata` таблиці; числові параметри/результати залишаються immutable.
Це сумісне доповнення SQLite schema1, існуючі БД відкриваються без ручної
міграції. DELETE каскадно прибирає terminal run та managed NPZ; під час активної
обробки повертає409. Звичайний staging failure відкочує SQL і повертає файли;
аварія або cleanup failure після commit можуть залишити quarantined файли.
Вихідні WAV не видаляються. Повні команди — `docs/api_testing/README.md`.


## HTML-сторінки та JMeter (практична №8)

Додано серверні HTML routes `GET /history` та `GET /results/<result_id>`;
перша показує останні50 запусків і посилання, друга — metadata, per-channel
SVG/піки/спектральні дані з існуючого SQLite/NPZ. Головна сторінка має посилання
на історію. JSON API збережено; templates входять у wheel.

`docs/load_testing/` містить JMX, raw/filtered JTL, справжні screenshots Graph
Results із Throughput/Deviation, статистику та протокол. Вимірювання виконано
на isolated ports8020/8021, не на звичайній історії UI. Конфігурації10/100/1000/
10000VU зі staged ramp-up, плюс control/stress/volume;10000VU — cumulative
users, зафіксований максимум active935, не10000 одночасних.

Виявлено підтверджений дефект: конкурентні відкриття `ResultStore` повторюють
`executescript(schema.sql)` і можуть давати `database is locked`/HTTP500.
Дефект під час цієї роботи не виправляли. Load10000 мав70.89% невдалих samples;
контроль1VU без помилок: `/results/1`46.5мс mean, `/history`4.65мс, `/`3.85мс.
Точні сценарії, дані, обмеження та commands — `docs/load_testing/README.md`.
