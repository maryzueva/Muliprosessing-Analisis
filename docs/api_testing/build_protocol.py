"""Render practical 7 from the Postman collection and saved execution evidence."""
from pathlib import Path
import importlib.util
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def readable_js(source):
    # Only whitespace outside string literals changes for the printed listing.
    output, quote, escaped = [], None, False
    for char in source:
        if quote is None and char == '}': output.append(chr(10))
        output.append(char)
        if quote:
            if escaped: escaped=False
            elif char == chr(92): escaped=True
            elif char == quote: quote=None
        elif char in (chr(34), chr(39), chr(96)): quote=char
        elif char in ';{},': output.append(chr(10))
    lines, level = [], 0
    for raw in ''.join(output).splitlines():
        line=raw.strip()
        if not line: continue
        if line.startswith('}'): level=max(0,level-1)
        lines.append('  '*level+line)
        if line.endswith('{'): level+=1
    return chr(10).join(lines)


def blocks(collection,evidence):
    yield 'title','ЗВІТ З ПРАКТИЧНОЇ РОБОТИ № 7'
    yield 'p','Тема: Функціональне тестування API вебсервісу засобами Postman.'
    yield 'h','1. Мета та призначення API'
    yield 'p',('Перевірити HTTP API командного проекту багатопроцесного аналізу WAV-аудіо. '
        'API приймає файли, запускає читання, фільтрацію та FFT, повертає спектр і домінуючі '
        'частоти, зберігає історію в SQLite. Для тестування життєвого циклу додано '
        'автентифікацію оператора, оновлення назви/примітки та видалення запуску аналізу.')
    yield 'p',evidence['environment']
    yield 'h','2. Формат даних та автентифікація'
    yield 'p',('Запити входу та PATCH використовують application/json. WAV передається як '
        'multipart/form-data: files, workers, filter, cutoff. Відповіді мають формат JSON, '
        'за винятком DELETE 204 без тіла. Частоти подано в герцах, тривалість — у секундах; '
        'канали індексуються з нуля. Source ID та run_id забезпечують кореляцію результатів.')
    yield 'p',('POST /api/auth/login видає підписаний Bearer-токен на 3600 с. Захищені '
        '/api/auth/me, PATCH та DELETE. Існуючі GET для перегляду доступні на loopback; '
        'POST без Origin потребує токена, а браузерний POST — точного same-origin Origin. '
        'Це локальна модель одного оператора. Пароль сервера задається через MLT_API_PASSWORD; '
        'експортований environment не містить пароля або токена. Токен інвалідовується '
        'після перезапуску сервера.')
    yield 'code','''POST /api/auth/login
Content-Type: application/json
{"username":"{{username}}","password":"{{password}}"}

PATCH /api/runs/{{run_id}}
Authorization: Bearer {{access_token}}
Content-Type: application/json
{"title":"Postman lifecycle","note":"Verified in Collection Runner"}'''
    yield 'h','3. Таблиця ендпоінтів'
    endpoints=[
     ['POST /api/auth/login','JSON username/password (рядки). Вхід. 200 токен;400 поля;401 credentials;415 non-JSON;503 пароль не налаштовано.'],
     ['GET /api/auth/me','Bearer. Перевірка username/role. 200;401 відсутній або нечинний токен.'],
     ['POST /api/runs','multipart files:1–32 WAV, body≤64MiB; workers:1–4; filter:none/lowpass/highpass; cutoff:Hz. 202 run_id;400 параметри;403 Origin;409 активний run;413 body limit.'],
     ['GET /api/runs','Без параметрів. Історія до50 запусків, новіші першими. 200 {runs:[...]}.'],
     ['GET /api/runs/{run_id}','Path run_id. Run, results, workers, files; status=running/completed/failed. 200;404 unknown.'],
     ['GET /api/results/{result_id}','Integer path ID. Metadata, filter/null, channels/points/peaks або file error. 200;404 unknown;500 artifact failure.'],
     ['PATCH /api/runs/{run_id}','Bearer; JSON title≤120, note≤2000 символів, принаймні одне поле. Числові параметри незмінні. 200 {run};400 validation;401 auth;404 unknown;415 non-JSON.'],
     ['DELETE /api/runs/{run_id}','Bearer; path ID. Terminal run, metadata, дочірні результати/піки й managed NPZ. 204;401 auth;404 unknown;409 активна обробка або invalid artifact.']]
    yield 'table',[['Метод та endpoint','Параметри, призначення й очікувані статуси']]+endpoints
    yield 'p',('Для всіх маршрутів діють loopback/trusted-host та Origin-обмеження (403/400 '
        'залежно від перевірки), no-store і X-Content-Type-Options: nosniff. Перевірка цих '
        'заголовків включена в collection-level post-response script.')
    yield 'h','4. Колекція та наскрізний сценарій'
    yield 'p',('Колекція містить 17 упорядкованих запитів. Спільний Bearer auth успадковується '
        'з колекції; негативні перевірки явно використовують No Auth. Після входу токен '
        'зберігається у тимчасовій pm.variables. Так само між запитами передаються run_id '
        'та result_id. Файл stereo.wav: PCM16, 8000 Гц, 1 с, два канали з тонами 440/880 Гц.')
    yield 'table',[['Крок','Дія та результат']]+[
        [item['name'],item['request']['method']+' '+item['request']['url'].replace('{{base_url}}','')]
        for item in collection['item']]
    yield 'p',('Життєвий цикл: автентифікація → створення → GET до completed → читання '
        'результату → PATCH labels → окремий GET із перевіркою збереженої зміни → DELETE → '
        '404 для run і child result → відсутність в історії. Поле worker_count та піки '
        'після PATCH перевіряються як незмінні. Опитування обмежене 60 спробами з паузою '
        '300 мс; повторні HTTP-запити збільшують лічильник виконання порівняно з 17 '
        'елементами колекції.')
    yield 'h','5. Автоматизовані перевірки Postman'
    yield 'table',[['Категорія','Реалізація']]+[
        ['Статус','pm.response.to.have.status:200/202/204/400/401/404.'],
        ['Заголовки','Content-Type: application/json; Cache-Control:no-store; X-Content-Type-Options:nosniff; WWW-Authenticate:Bearer для401.'],
        ['Структура JSON','pm.response.to.have.jsonSchema: required fields, object/array, additionalProperties та pattern run_id.'],
        ['Типи','integer для expires_in/rate/count, number для duration/amplitude, string для labels/identity, array для channels/points/peaks.'],
        ['Значення','8000 Гц,1с,2 канали,440/880Гц, амплітуда0,6±0,002; точні title/note; після DELETE —404 та порожній body204.'],
        ['Негативні сценарії','Неправильний пароль, відсутній токен для identity/PATCH/DELETE, спроба змінити immutable поле; повторний DELETE404.']]
    yield 'p','Спільний collection-level post-response script:'
    yield 'code',readable_js('\n'.join(collection['event'][0]['script']['exec']))
    yield 'p','Нижче наведено ключові scripts із перенесенням довгих рядків; повний виконуваний оригінал усіх 17 запитів міститься в collection.json.'
    for item in collection['item']:
        if item['name'][:2] not in {'03','07','10','11','13','14'}: continue
        yield 'label',item['name']+' — '+item['request']['method']
        yield 'code',readable_js('\n'.join(item['event'][0]['script']['exec']))
    yield 'h','6. Виконання через Collection Runner'
    yield 'p',evidence['gui_description']
    yield 'image',('runner-config.png','Рисунок 1 — Postman Collection Runner: колекція, environment, локальний функціональний запуск.')
    yield 'image',('runner-result.png','Рисунок 2 — Фактичний результат Collection Runner.')
    yield 'p',evidence['cli_description']
    yield 'code',evidence['cli_command']
    yield 'p','Фрагмент фактичного CLI-підсумку:'
    output=(HERE/'cli-run.txt').read_text()
    marker=output.find('|                         |')
    yield 'code',output[marker:output.find('✓ Output generated',marker)].strip()
    yield 'h','7. Документація засобами Postman'
    yield 'p',('У native Postman-колекції заповнено description колекції та кожного '
        'request: призначення API, формати, auth, поля/одиниці, статуси й обмеження. '
        'Вбудоване View complete documentation формує документацію з цих описів. '
        'Скриншот нижче отримано саме в Postman; публікація документації на зовнішньому '
        'сайті для цієї роботи не виконувалася. collection.json переносить документацію '
        'разом із запитами та автоматизованими перевірками.')
    yield 'image',('postman-documentation.png','Рисунок 3 — Документація API у Postman.')
    yield 'h','8. Додаткові перевірки та висновок'
    yield 'p',evidence['regression_description']
    yield 'p',('API відповідає функціоналу командного проекту: ресурсом є справжній запуск '
        'аналізу WAV з реальними FFT-результатами у SQLite/NPZ. Продемонстровано GET, POST, '
        'PATCH і DELETE, автентифікацію та повний життєвий цикл ресурсу. Результати '
        'Collection Runner і CLI наведені за фактичними запусками; тривалість прогону '
        'не є benchmark продуктивності системи.')
    yield 'p',('Межа реалізації: локальний оператор без багатокористувацького розподілу прав. '
        'SQLite і файлове сховище не мають спільної crash-atomic транзакції; звичайна '
        'помилка staging відновлює файли й SQL, але аварійне завершення або помилка '
        'cleanup після commit можуть залишити quarantined артефакти. Вихідний WAV '
        'не видаляється.')
    yield 'h','Джерела'
    for source in [
        'Postman, Configure and start a collection run: https://learning.postman.com/docs/tests-and-scripts/running-collections/intro-to-collection-runs/configure-collection-run/',
        'Postman CLI: https://learning.postman.com/docs/postman-cli/postman-cli-run-collection',
        'Postman variables: https://learning.postman.com/docs/use/send-requests/variables/variables',
        'Код та докази: src/web_ui/, src/result_store/, docs/api_testing/, test/test_run_management.py.']:
        yield 'p',source


if __name__=='__main__':
    evidence=json.loads((HERE/'evidence.json').read_text())
    for name,digest in evidence['sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Stale evidence: '+name)
    spec=importlib.util.spec_from_file_location('report_layout',ROOT/'docs/web_testing/build_protocol.py')
    renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
    renderer.HERE=HERE
    renderer.render(list(blocks(json.loads((HERE/'collection.json').read_text()),evidence)), title='Функціональне тестування API вебсервісу засобами Postman')
    print('Built practical7 DOCX/PDF/TXT')
