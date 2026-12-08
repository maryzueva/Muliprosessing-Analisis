'use strict';
const $ = id => document.getElementById(id);
let selectedResult = null, detail = null, generation = 0, detailGeneration = 0;
let viewedRun = null, activeRun = null, submitting = false, historyGeneration = 0;
const format = (value, digits = 3) => Number(value).toLocaleString('uk-UA', {maximumFractionDigits: digits});
const states = {running: 'Обробка', completed: 'Завершено', failed: 'Помилка запуску', interrupted: 'Перервано', busy: 'Обробляє', idle: 'Очікує', exited: 'Завершився аварійно', stopped: 'Зупинено'};
function message(id, text) { $(id).textContent = text || ''; $(id).hidden = !text; }
async function api(url, options) {
  const response = await fetch(url, options).catch(() => {
    throw new Error('Не вдалося з’єднатися із сервером. Спробуйте ще раз.');
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error || `Помилка сервера (HTTP ${response.status})`);
  if (!data) throw new Error('Сервер повернув некоректну відповідь.');
  return data;
}
function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function updateForm() {
  const busy = submitting || activeRun !== null;
  const noFilter = $('filter').value === 'none';
  for (const element of $('analysis-form').elements) element.disabled = busy;
  $('cutoff-field').hidden = noFilter;
  $('cutoff').disabled = busy || noFilter;
}
$('filter').addEventListener('change', updateForm);
updateForm();
$('analysis-form').addEventListener('submit', async event => {
  event.preventDefault(); message('form-error', '');
  if (submitting || activeRun !== null) return;
  const data = new FormData($('analysis-form'));
  submitting = true;
  updateForm();
  try {
    const result = await api('/api/runs', {method: 'POST', body: data});
    watchRun(result.run_id);
    showRun(result.run_id);
    refreshHistory();
  } catch (error) {
    message('form-error', error.message);
    refreshHistory();
  } finally {
    submitting = false;
    updateForm();
  }
});
async function history() {
  const current = ++historyGeneration;
  message('history-error', '');
  let data;
  try {
    data = await api('/api/runs');
  } catch (error) {
    if (current === historyGeneration) message('history-error', error.message);
    return;
  }
  if (current !== historyGeneration) return;
  if (data.active_run_id && !activeRun) watchRun(data.active_run_id);
  $('history-list').replaceChildren();
  for (const run of data.runs) {
    const status = run.status === 'running' && run.run_id !== data.active_run_id
      ? 'interrupted' : run.status;
    const button = node('button', `${new Date(run.created_at).toLocaleString('uk-UA')} · ${run.expected_count} файл(ів) · ${states[status] || status}`, 'history-item');
    button.type = 'button'; button.dataset.runId = run.run_id;
    button.addEventListener('click', () => showRun(run.run_id));
    $('history-list').append(button);
  }
  if (!data.runs.length) $('history-list').append(node('p', 'Збережених запусків поки немає.', 'hint'));
  return data.runs;
}
function refreshHistory() {
  return history().then(runs => {
    if (viewedRun === null && runs?.length) showRun(runs[0].run_id);
  });
}
$('refresh-history').addEventListener('click', refreshHistory);
function watchRun(runId) {
  activeRun = runId;
  updateForm();
  async function check() {
    try {
      const {active} = await api(`/api/runs/${encodeURIComponent(runId)}`);
      if (!active) {
        activeRun = null;
        updateForm();
        refreshHistory();
        return;
      }
    } catch {
      // Keep checking after a transient connection failure.
    }
    setTimeout(check, 750);
  }
  check();
}
async function showRun(runId) {
  viewedRun = runId;
  const current = ++generation;
  selectedResult = null;
  detail = null;
  ++detailGeneration;
  $('detail').hidden = true;
  $('run-status').textContent = 'Завантаження…';
  delete $('run-status').dataset.state;
  $('progress').value = 0;
  $('progress-text').textContent = '';
  $('run-counts').textContent = '';
  $('worker-list').replaceChildren();
  $('file-list').replaceChildren();
  message('run-error', '');
  message('result-error', '');
  let fileState = '';
  async function poll() {
    if (current !== generation) return;
    try {
      const data = await api(`/api/runs/${encodeURIComponent(runId)}`);
      if (current !== generation) return;
      const {run, workers, results, files, active} = data;
      if (run.status === 'running' && !active) run.status = 'interrupted';
      $('run-status').textContent = states[run.status] || run.status;
      $('run-status').dataset.state = run.status;
      $('progress').max = run.expected_count || 1; $('progress').value = run.completed_count;
      $('progress-text').textContent = `${run.completed_count} / ${run.expected_count} файлів`;
      $('run-counts').textContent = `Успішно: ${run.success_count} · Помилки: ${run.failure_count}`;
      message('run-error', run.status === 'interrupted'
        ? 'Цей запуск перервано. Можна запустити новий аналіз.' : run.error_message);
      $('worker-list').replaceChildren();
      for (const worker of workers) {
        const item = node('div', undefined, 'worker');
        item.dataset.state = worker.state;
        item.append(node('strong', `PID ${worker.pid} · ${states[worker.state] || worker.state}`));
        if (worker.source_name) item.append(node('div', worker.source_name));
        $('worker-list').append(item);
      }
      if (!workers.length) $('worker-list').append(node('p', run.status === 'running' ? 'Підготовка процесів…' : 'Процеси цього запуску завершені; стан попередньої сесії не зберігається.', 'hint'));
      const nextFileState = JSON.stringify([files, results, workers.map(worker => [worker.source_id, worker.state]), run.status]);
      if (nextFileState !== fileState) {
        const fileList = document.createDocumentFragment();
        const focusedId = document.activeElement?.dataset.resultId;
        const bySource = new Map(results.map(result => [result.source_id, result]));
        const allFiles = files.length ? files : results.map(result => ({source_id: result.source_id, source_name: result.source_name}));
        for (const file of allFiles) {
          const result = bySource.get(file.source_id);
          if (result) {
            const button = node('button', result.source_name || result.job_name || file.source_id);
            button.type = 'button'; button.dataset.resultId = result.result_id;
            button.classList.toggle('selected', selectedResult === result.result_id);
            button.append(node('small', result.status === 'succeeded' ? 'Успішно · Переглянути результат' : `Помилка · ${result.error_code}`));
            button.addEventListener('click', () => showResult(result.result_id));
            fileList.append(button);
          } else {
            const active = workers.some(worker => worker.source_id === file.source_id && worker.state === 'busy');
            fileList.append(node('p', `${file.source_name} · ${active ? 'Обробляється' : run.status === 'running' ? 'У черзі' : 'Не оброблено'}`, 'hint'));
          }
        }
        $('file-list').replaceChildren(fileList);
        if (focusedId) $('file-list').querySelector(`[data-result-id="${focusedId}"]`)?.focus();
        fileState = nextFileState;
      }
      if (run.status === 'running') setTimeout(poll, 250);
    } catch (error) {
      if (current !== generation) return;
      $('run-status').textContent = 'Не вдалося оновити запуск';
      message('run-error', error.message);
      if (activeRun === runId) setTimeout(poll, 750);
    }
  }
  await poll();
}
async function showResult(resultId) {
  const current = ++detailGeneration;
  $('detail').hidden = true;
  detail = null;
  message('result-error', '');
  try {
    const data = await api(`/api/results/${resultId}`);
    if (current !== detailGeneration) return;
    detail = data; selectedResult = resultId;
    $('detail').hidden = false; $('detail-name').textContent = data.source_name || data.source_id;
    $('detail-status').textContent = data.status === 'succeeded' ? 'Успішно' : 'Помилка файла';
    $('success-detail').hidden = data.status !== 'succeeded';
    message('detail-error', data.error ? `${data.error_code}: ${data.error}` : '');
    for (const button of $('file-list').querySelectorAll('button')) button.classList.toggle('selected', Number(button.dataset.resultId) === resultId);
    if (data.status === 'succeeded') {
      $('metadata').replaceChildren();
      const values = [['Тривалість', `${format(data.duration_seconds)} с`], ['Частота дискретизації', `${data.sample_rate_hz} Гц`], ['Канали', String(data.channel_count)], ['Кількість кадрів', String(data.frame_count)], ['Крок FFT', `${format(data.bin_width_hz)} Гц`], ['Фільтрація', data.filter ? `${data.filter.kind === 'lowpass' ? 'Низьких' : 'Високих'} частот · ${format(data.filter.cutoff_hz)} Гц` : 'Не застосовано']];
      for (const [label, value] of values) {const item = node('div'); item.append(node('dt', label), node('dd', value)); $('metadata').append(item);}
      $('channel').replaceChildren();
      for (const channel of data.channels) {const option = node('option', String(channel.channel_index + 1)); option.value = channel.channel_index; $('channel').append(option);}
      renderChannel();
    }
  } catch (error) {if (current === detailGeneration) message('result-error', error.message);}
}
$('channel').addEventListener('change', renderChannel);
function renderChannel() {
  if (!detail || detail.status !== 'succeeded') return;
  const channel = detail.channels[Number($('channel').value)];
  const peaks = $('peaks').querySelector('tbody'); peaks.replaceChildren();
  channel.peaks.forEach((peak, index) => {const row = node('tr'); row.append(node('td', String(index + 1)), node('td', format(peak.frequency_hz)), node('td', format(peak.amplitude, 6))); peaks.append(row);});
  $('no-peaks').hidden = channel.peaks.length > 0;
  const table = $('spectrum-table').querySelector('tbody'); table.replaceChildren();
  for (const [frequency, amplitude] of channel.points) {const row = node('tr'); row.append(node('td', format(frequency)), node('td', format(amplitude, 6))); table.append(row);}
  $('spectrum-caption').textContent = `Частота, Гц · Амплітуда · Канал ${channel.channel_index + 1}. Показано ${channel.points.length} точок із ${detail.spectrum_bin_count} бінів FFT; збережено екстремуми інтервалів і знайдені піки.`;
  const svg = $('spectrum'); svg.replaceChildren();
  const make = (tag, attrs, text) => {const el = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value); if (text !== undefined) el.textContent = text; svg.append(el); return el;};
  const maxX = detail.sample_rate_hz / 2, maxY = Math.max(...channel.points.map(point => point[1]), 0.000001);
  const x = frequency => 65 + frequency / maxX * 810, y = amplitude => 215 - amplitude / maxY * 180;
  for (let index = 0; index <= 4; index++) {const yy = 215 - index * 45; make('line', {x1:65, y1:yy, x2:875, y2:yy, stroke:'#e1e7f1'}); make('text', {x:55, y:yy + 4, 'text-anchor':'end', fill:'#718198', 'font-size':11}, format(maxY * index / 4, 3)); make('text', {x:65 + index * 202.5, y:240, 'text-anchor':'middle', fill:'#718198', 'font-size':11}, format(maxX * index / 4, 0));}
  make('polyline', {points:channel.points.map(point => `${x(point[0])},${y(point[1])}`).join(' '), fill:'none', stroke:'#244be2', 'stroke-width':1.5});
  for (const peak of channel.peaks) make('circle', {cx:x(peak.frequency_hz), cy:y(peak.amplitude), r:3, fill:'#dc643e'});
}
refreshHistory();
