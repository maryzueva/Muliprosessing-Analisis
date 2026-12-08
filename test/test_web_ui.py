"""Three real Chromium E2E scenarios for the local MLT-3 server."""
from __future__ import annotations

from pathlib import Path
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import pytest
from scipy.io import wavfile
if os.environ.get('MLT_WEB_TESTS') != '1':
    pytest.skip('Browser suite is opt-in: set MLT_WEB_TESTS=1', allow_module_level=True)
pytest.importorskip('flask')
playwright_api = pytest.importorskip('playwright.sync_api')
expect, sync_playwright = playwright_api.expect, playwright_api.sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'docs' / 'web_testing'


@pytest.fixture(scope='session')
def audio_files(tmp_path_factory):
    folder = tmp_path_factory.mktemp('web-audio')
    t = np.arange(8000) / 8000
    stereo = np.column_stack((.6 * np.sin(2 * np.pi * 440 * t),
                              .4 * np.sin(2 * np.pi * 880 * t)))
    mixed = .6 * np.sin(2 * np.pi * 440 * t) + .3 * np.sin(2 * np.pi * 1800 * t)
    wavfile.write(folder / 'stereo.wav', 8000, (stereo * 32767).astype(np.int16))
    wavfile.write(folder / 'mixed.wav', 8000, (mixed * 32767).astype(np.int16))
    (folder / 'broken.wav').write_bytes(b'This is not a WAV file')
    return folder


@pytest.fixture(scope='session')
def server_url(tmp_path_factory):
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    data = tmp_path_factory.mktemp('web-db')
    log = (EVIDENCE / 'server-test.log').open('w')
    process = subprocess.Popen(
        [sys.executable, '-m', 'web_ui', '--port', str(port), '--data-dir', str(data)],
        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
    )
    url = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic() + 20
        while True:
            if process.poll() is not None:
                raise RuntimeError('Server exited; see server-test.log')
            try:
                with urllib.request.urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        break
            except (OSError, urllib.error.URLError):
                if time.monotonic() > deadline:
                    raise RuntimeError('Server startup timed out')
                time.sleep(.1)
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        log.close()


@pytest.fixture
def page(request, server_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 1100}, locale='uk-UA')
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        page.set_default_timeout(20000)
        page.goto(server_url)
        try:
            yield page
        finally:
            context.tracing.stop(path=EVIDENCE / (request.node.name + '.trace.zip'))
            context.close()
            browser.close()


def start_and_wait(page, paths):
    page.get_by_label('WAV-файли').set_input_files([str(path) for path in paths])
    with page.expect_response(
        lambda response: response.url.endswith('/api/runs') and response.request.method == 'POST'
    ) as started:
        page.get_by_role('button', name='Почати аналіз').click()
    assert started.value.status == 202
    run_id = started.value.json()['run_id']
    expect(page.locator('#run-status')).to_have_attribute('data-state', 'completed', timeout=30000)
    expect(page.get_by_role('progressbar')).to_have_attribute('value', str(len(paths)))
    return run_id


def test_stereo_spectrum_peaks_and_history(page, audio_files):
    """TC-01: metadata, independent channels, FFT, ordered peaks and persisted history."""
    expect(page).to_have_title('MLT · Аналіз аудіо')
    start_and_wait(page, [audio_files / 'stereo.wav'])
    page.locator('#file-list button', has_text='stereo.wav').click()  # CSS
    expect(page.locator('#detail-name')).to_have_text('stereo.wav')
    # XPath: find the value corresponding to the metadata label.
    rate = page.locator("xpath=//dt[.='Частота дискретизації']/following-sibling::dd")
    expect(rate).to_have_text('8000 Гц')
    expect(page.locator("xpath=//dt[.='Канали']/following-sibling::dd")).to_have_text('2')
    expect(page.locator("xpath=//dt[.='Тривалість']/following-sibling::dd")).to_have_text('1 с')
    expect(page.locator('#metadata')).to_contain_text('Не застосовано')
    expect(page.get_by_role('img', name='Спектр FFT')).to_be_visible()
    expect(page.locator('#spectrum polyline')).to_have_count(1)
    rows = page.locator('#peaks tbody tr')
    expect(rows.first.locator('td').nth(1)).to_have_text('440')
    amplitudes = [float(text.replace(',', '.').replace('\u00a0', ''))
                  for text in rows.locator('td:nth-child(3)').all_text_contents()]
    assert amplitudes == sorted(amplitudes, reverse=True)
    assert amplitudes[0] == pytest.approx(.6, abs=.002)
    page.get_by_label('Канал', exact=True).select_option(index=1)  # label locator; select the second channel
    expect(rows.first.locator('td').nth(1)).to_have_text('880')
    page.locator('#detail').screenshot(path=EVIDENCE / 'tc01-stereo.png')
    page.reload()
    expect(page.locator('#file-list button', has_text='stereo.wav')).to_be_visible()
    page.locator('#file-list button', has_text='stereo.wav').click()
    expect(page.locator('#detail-name')).to_have_text('stereo.wav')


def test_highpass_filter_changes_dominant_frequency(page, audio_files):
    """TC-02: actual highpass configuration and expected dominant peak."""
    page.get_by_label('Фільтр', exact=True).select_option('highpass')
    expect(page.get_by_label('Частота зрізу, Гц')).to_be_visible()
    page.get_by_label('Частота зрізу, Гц').fill('1000')
    start_and_wait(page, [audio_files / 'mixed.wav'])
    page.locator('#file-list button', has_text='mixed.wav').click()
    expect(page.locator('#metadata')).to_contain_text('Високих частот · 1\u00a0000 Гц')
    expect(page.locator('#peaks tbody tr').first.locator('td').nth(1)).to_have_text('1\u00a0800')
    expect(page.locator('#detail-error')).to_be_hidden()
    page.get_by_text('Дані спектра', exact=True).click()  # text locator
    expect(page.locator('#spectrum-table tbody tr').first).to_be_visible()
    page.locator('#detail').screenshot(path=EVIDENCE / 'tc02-filter.png')


def test_bad_wav_does_not_interrupt_batch(page, audio_files):
    """TC-03: a corrupt WAV gets an error; the valid file still has a usable result."""
    start_and_wait(page, [audio_files / 'broken.wav', audio_files / 'stereo.wav'])
    expect(page.locator('#file-list button')).to_have_count(2)
    expect(page.locator('#run-counts')).to_have_text('Успішно: 1 · Помилки: 1')
    page.locator('#file-list button', has_text='broken.wav').click()
    expect(page.locator('#detail-status')).to_have_text('Помилка файла')
    expect(page.locator('#detail-error')).to_be_visible()
    expect(page.locator('#detail-error')).not_to_be_empty()
    expect(page.locator('#success-detail')).to_be_hidden()
    page.locator('#detail').screenshot(path=EVIDENCE / 'tc03-file-error.png')
    page.locator('#file-list button', has_text='stereo.wav').click()
    expect(page.locator('#success-detail')).to_be_visible()
    expect(page.locator('#detail-error')).to_be_hidden()
    expect(page.locator('#peaks tbody tr').first.locator('td').nth(1)).to_have_text('440')


def test_history_navigation_keeps_an_active_analysis_locked(page, audio_files):
    def run(run_id, status):
        return dict(run_id=run_id, status=status, created_at='2026-12-08T17:00:00Z',
                    expected_count=1, completed_count=int(status == 'completed'),
                    success_count=int(status == 'completed'), failure_count=0)

    old = run('old', 'completed')
    current = run('current', 'running')
    active = True
    page.route('**/api/runs', lambda route: route.fulfill(json={
        'runs': [current, old], 'active_run_id': 'current' if active else None,
    }))
    page.route('**/api/runs/*', lambda route: route.fulfill(json={
        'run': old if route.request.url.endswith('/old') else current,
        'active': active and route.request.url.endswith('/current'),
        'workers': [], 'results': [], 'files': [],
    }))
    page.reload()
    start = page.get_by_role('button', name='Почати аналіз')
    expect(start).to_be_disabled()
    page.locator('button[data-run-id="old"]').click()
    expect(page.locator('#run-status')).to_have_attribute('data-state', 'completed')
    expect(start).to_be_disabled()
    active = False
    expect(start).to_be_enabled()
    page.locator('button[data-run-id="current"]').click()
    expect(page.locator('#run-status')).to_have_attribute('data-state', 'interrupted')
    expect(start).to_be_enabled()
    page.get_by_label('WAV-файли').set_input_files(str(audio_files / 'stereo.wav'))
    page.get_by_label('Фільтр', exact=True).select_option('highpass')
    page.get_by_label('Частота зрізу, Гц').fill('')
    page.get_by_label('Фільтр', exact=True).select_option('none')
    expect(page.locator('#cutoff')).to_be_disabled()
    assert page.locator('#analysis-form').evaluate('(form) => form.checkValidity()')


def test_refresh_history_recovers_after_request_failure(page):
    pattern = '**/api/runs'
    page.route(pattern, lambda route: route.abort())
    refresh = page.get_by_role('button', name='Оновити історію')
    refresh.click()
    expect(page.locator('#history-error')).to_be_visible()
    expect(page.locator('#form-error')).to_be_hidden()
    page.unroute(pattern)
    with page.expect_response(lambda response: response.url.endswith('/api/runs')):
        refresh.click()
    expect(page.locator('#history-error')).to_be_hidden()
