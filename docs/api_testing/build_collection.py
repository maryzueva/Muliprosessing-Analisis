"""Create a portable Postman v2.1 collection with scripts and native documentation."""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
items = []

def add(name, method, path, description, code, body=None, noauth=False, expected=200):
    headers = [{'key': 'Accept', 'value': 'application/json'}]
    req = {'method': method, 'header': headers, 'url': '{{base_url}}'+path,
           'description': description}
    if noauth:
        req['auth'] = {'type': 'noauth'}
    if body is not None:
        if isinstance(body, dict) and body.get('mode') == 'formdata':
            req['body'] = body
        else:
            req['body'] = {'mode':'raw','raw':json.dumps(body,ensure_ascii=False),
                           'options':{'raw':{'language':'json'}}}
            headers.append({'key':'Content-Type','value':'application/json'})
    script = f'pm.test("Status {expected}", () => pm.response.to.have.status({expected}));\n'+code
    items.append({'name':name, 'request':req,
                  'event':[{'listen':'test','script':{'type':'text/javascript','exec':script.splitlines()}}]})

error_schema = '''pm.test("Error JSON schema", () => pm.response.to.have.jsonSchema({
 type:"object", required:["error"], properties:{error:{type:"string",minLength:1}}, additionalProperties:false
}));'''
add('01 Unauthorized identity', 'GET', '/api/auth/me',
    'Без Bearer-токена повертає 401 та WWW-Authenticate: Bearer.',
    error_schema+'\npm.test("Bearer challenge",()=>pm.expect(pm.response.headers.get("WWW-Authenticate")).to.eql("Bearer"));',
    noauth=True,expected=401)
add('02 Invalid credentials', 'POST','/api/auth/login',
    'Неправильний пароль не створює токен: 401. Пароль навмисно некоректний.',
    error_schema, {'username':'{{username}}','password':'deliberately-incorrect'},True,401)
add('03 Authenticate operator','POST','/api/auth/login',
    'JSON username/password. 200: access_token, token_type=Bearer, expires_in=3600. '
    'Пароль береться лише з локального environment. Токен живе одну годину або до restart.',
    '''const data=pm.response.json();
pm.test("Token JSON schema",()=>pm.response.to.have.jsonSchema({type:"object",
 required:["access_token","token_type","expires_in"],additionalProperties:false,
 properties:{access_token:{type:"string",minLength:20},token_type:{enum:["Bearer"]},expires_in:{type:"integer",const:3600}}}));
pm.variables.set("access_token",data.access_token);''',
    {'username':'{{username}}','password':'{{password}}'},True)
add('04 Authenticated identity','GET','/api/auth/me','Чинний токен: username та роль operator.',
    '''pm.test("Authenticated operator",()=>pm.expect(pm.response.json()).to.eql({username:pm.environment.get("username"),role:"operator"}));''')
add('05 Create WAV analysis','POST','/api/runs',
    'multipart/form-data: files (1–32 WAV, разом≤64MiB), workers (1–4), filter '
    '(none/lowpass/highpass), cutoff (Hz для фільтра). 202 містить run_id. '
    'Обробка асинхронна. Bearer дозволяє клієнту без Origin виконати POST.',
    '''pm.test("Created run identifier",()=>pm.response.to.have.jsonSchema({type:"object",required:["run_id"],additionalProperties:false,
 properties:{run_id:{type:"string",pattern:"^[a-f0-9]{32}$"}}}));
pm.variables.set("run_id",pm.response.json().run_id);
pm.variables.set("poll_count",0);''',
    {'mode':'formdata','formdata':[{'key':'files','type':'file','src':'fixtures/stereo.wav'},
      {'key':'workers','type':'text','value':'1'},{'key':'filter','type':'text','value':'none'}]},expected=202)
add('06 Wait for analysis','GET','/api/runs/{{run_id}}',
    'Опитування асинхронного запуску до completed. Повторюється максимум60 разів, '
    'між повторами300мс; не є вимірюванням продуктивності. 404 якщо run_id невідомий.',
    '''const data=pm.response.json();
pm.test("Run response schema",()=>pm.response.to.have.jsonSchema({type:"object",required:["run","results","workers","files"],
 properties:{run:{type:"object",required:["run_id","status","expected_count","completed_count","title","note"],
 properties:{run_id:{type:"string"},status:{enum:["running","completed","failed"]},expected_count:{type:"integer"},completed_count:{type:"integer"},title:{type:"string"},note:{type:"string"}}},
 results:{type:"array"},workers:{type:"array"},files:{type:"array"}}}));
pm.test("Correlated resource",()=>pm.expect(data.run.run_id).to.eql(pm.variables.get("run_id")));
const attempt=Number(pm.variables.get("poll_count")||0)+1;
pm.variables.set("poll_count",attempt);
if(data.run.status==="running" && attempt<60){
 pm.execution.setNextRequest("06 Wait for analysis");setTimeout(()=>{},300);
}else{
 pm.test("Analysis completed successfully",()=>{
  pm.expect(data.run.status).to.eql("completed");
  pm.expect(data.run.expected_count).to.eql(1);pm.expect(data.run.success_count).to.eql(1);
  pm.expect(data.run.failure_count).to.eql(0);pm.expect(data.results).to.have.lengthOf(1);
 });
 if(data.run.status!=="completed"){pm.execution.setNextRequest(null);}
 else {pm.variables.set("result_id",data.results[0].result_id);}
}''')
add('07 Read numerical result','GET','/api/results/{{result_id}}',
    'Результат окремого файла. JSON metadata, filter/null, channels із points і peaks. '
    'Hz, seconds, безрозмірна PCM-амплітуда; channels індексуються з нуля. Спектр відображення '
    'зменшений, повний FFT у NPZ. 404 unknown;500 artifact failure.',
    '''const d=pm.response.json();
pm.test("Numerical result schema",()=>pm.response.to.have.jsonSchema({type:"object",required:["status","source_name","sample_rate_hz","duration_seconds","channel_count","channels"],
 properties:{status:{enum:["succeeded"]},source_name:{type:"string"},sample_rate_hz:{type:"integer"},duration_seconds:{type:"number"},channel_count:{type:"integer"},channels:{type:"array",minItems:2}}}));
pm.test("Fixture metadata values",()=>{pm.expect(d.source_name).to.eql("stereo.wav");pm.expect(d.sample_rate_hz).to.eql(8000);pm.expect(d.duration_seconds).to.eql(1);pm.expect(d.channel_count).to.eql(2);pm.expect(d.filter).to.eql(null);});
pm.test("Per-channel spectral values and types",()=>{
 [440,880].forEach((hz,i)=>{pm.expect(d.channels[i].channel_index).to.eql(i);pm.expect(d.channels[i].peaks[0].frequency_hz).to.eql(hz);
 pm.expect(d.channels[i].peaks[0].amplitude).to.be.a("number");pm.expect(d.channels[i].points[0]).to.have.lengthOf(2);});
 pm.expect(d.channels[0].peaks[0].amplitude).to.be.closeTo(0.6,0.002);
});''')
add('08 Reject unauthenticated update','PATCH','/api/runs/{{run_id}}',
    'PATCH потребує Bearer. Відсутній токен:401; ресурс не змінюється.',error_schema,
    {'title':'must-not-be-saved'},True,401)
add('09 Reject immutable field','PATCH','/api/runs/{{run_id}}',
    'Дозволено лише title≤120 та note≤2000 символів (рядки). '
    'Невідомі поля, порожній object, неправильний тип/довжина:400. Числові параметри immutable.',
    error_schema,{'worker_count':4},expected=400)
add('10 Update run labels','PATCH','/api/runs/{{run_id}}',
    'JSON Merge-like partial update лише title/note; пропущене поле зберігається. '
    '200 {run};400 validation;401 auth;404 unknown;415 non-JSON.',
    '''const r=pm.response.json().run;
pm.test("Updated labels",()=>{pm.expect(r.title).to.eql("Postman lifecycle");pm.expect(r.note).to.eql("Verified in Collection Runner");
 pm.expect(r.run_id).to.eql(pm.variables.get("run_id"));pm.expect(r.worker_count).to.eql(1);pm.expect(r.status).to.eql("completed");});''',
    {'title':'Postman lifecycle','note':'Verified in Collection Runner'})
add('11 Verify persisted update','GET','/api/runs/{{run_id}}',
    'Окремий GET перевіряє збережене оновлення, незмінний file result і peaks.',
    '''const d=pm.response.json();
pm.test("Persisted labels and unchanged result",()=>{pm.expect(d.run.title).to.eql("Postman lifecycle");pm.expect(d.run.note).to.eql("Verified in Collection Runner");
 pm.expect(d.results[0].result_id).to.eql(Number(pm.variables.get("result_id")));pm.expect(d.results[0].peaks[0].frequency_hz).to.eql(440);});''')
add('12 Reject unauthenticated deletion','DELETE','/api/runs/{{run_id}}',
    'Без токена видалення заборонене;401. Run лишається доступним.',error_schema,noauth=True,expected=401)
add('13 Delete analysis','DELETE','/api/runs/{{run_id}}',
    'Видаляє terminal run, metadata, file results, peaks та managed NPZ; вихідний WAV не змінюється. '
    '204 без body;401 auth;404 unknown;409 active processing/invalid artifact. '
    'SQLite й filesystem не становлять спільну crash-atomic transaction.',
    'pm.test("Empty deletion response",()=>pm.expect(pm.response.text()).to.eql(""));',expected=204)
add('14 Verify run deleted','GET','/api/runs/{{run_id}}','Після DELETE resource повертає404.',error_schema,expected=404)
add('15 Verify child deleted','GET','/api/results/{{result_id}}','Cascade: колишній дочірній результат повертає404.',error_schema,expected=404)
add('16 Verify history excludes run','GET','/api/runs','Історія до50 запусків, новіші першими; deleted run відсутній.',
    '''pm.test("History array excludes deleted resource",()=>{const d=pm.response.json();pm.expect(d.runs).to.be.an("array");
 pm.expect(d.runs.some(r=>r.run_id===pm.variables.get("run_id"))).to.eql(false);});''')
add('17 Repeat deletion','DELETE','/api/runs/{{run_id}}','Повторний DELETE:404 (кінцевий стан лишається deleted).',error_schema,expected=404)

common = '''pm.test("No MIME sniffing",()=>pm.expect(pm.response.headers.get("X-Content-Type-Options")).to.eql("nosniff"));
pm.test("Sensitive data not cached",()=>pm.expect(pm.response.headers.get("Cache-Control")).to.eql("no-store"));
if(pm.response.code!==204){pm.test("JSON Content-Type",()=>pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));}'''
collection = {'info':{'name':'MLT · Analysis API lifecycle · Practical 7',
 'schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json',
 'description':'''# MLT Analysis API\n\nЛокальний HTTP API командного проекту WAV→фільтрація→FFT→піки→SQLite.\n\n## Формати\nJSON для login/PATCH і відповідей; multipart/form-data для WAV; DELETE204 без body. HTTP loopback, base_url=http://127.0.0.1:8010.\n\n## Автентифікація\nPOST /api/auth/login видає signed Bearer-токен на3600с. /api/auth/me, PATCH і DELETE захищені. Існуючі GET перегляду публічні лише на loopback; POST із браузера дозволений при точному same-origin Origin, зовнішній клієнт без Origin має надати токен. Обліковий запис один: локальний operator, не cloud identity. Пароль налаштовується MLT_API_PASSWORD.\n\n## Запуск\nІмпортувати collection.json та локальний environment, установити working directory docs/api_testing, запустити17 requests у Collection Runner послідовно,1 iteration. Детальний сценарій: authenticate→create→poll→read→PATCH→GET verify→DELETE→404/cascade/history. Poll bounded60×300мс. Запускати лише у навчальній БД, створеній start_server.py.\n\n## Помилки\nJSON {error:string};400 validation,401 authentication,403 Origin/loopback,404 absent resource,409 active run,413 body>64MiB,415 non-JSON,503 login not configured.\n\n## Межі\nНемає багатокористувацької ownership-моделі, TLS чи distributed recovery. Токени інвалідовуються при restart. Файловий cleanup не crash-atomic із SQL; після аварії може лишитися quarantined NPZ.\n\nДокументація кожного request містить поля, одиниці й статуси. Secrets не включено в цей export.'''},
 'auth':{'type':'bearer','bearer':[{'key':'token','value':'{{access_token}}','type':'string'}]},
 'variable':[{'key':'run_id','value':''},{'key':'result_id','value':''}],
 'event':[{'listen':'test','script':{'type':'text/javascript','exec':common.splitlines()}}], 'item':items}
(HERE/'collection.json').write_text(json.dumps(collection,ensure_ascii=False,indent=2)+'\n')
env={'name':'MLT local · fill credentials locally','values':[{'key':k,'value':v,'enabled':True,'type':t} for k,v,t in [
 ('base_url','http://127.0.0.1:8010','default'),('username','operator','default'),('password','','secret')]],
 '_postman_variable_scope':'environment'}
(HERE/'environment.json').write_text(json.dumps(env,ensure_ascii=False,indent=2)+'\n')
print(f'Created {len(items)} documented requests; no credentials in exports.')
