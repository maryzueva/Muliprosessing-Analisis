"""Drive seven genuine browser actions through Playwright's Codegen recorder.

The private recorder bridge is pinned to Playwright 1.65.3. The generated file
is written by Playwright, never reconstructed from a hand-written template.
"""
from pathlib import Path
import json
import numpy as np
from scipy.io import wavfile
from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent
fixture = HERE / 'fixtures' / 'stereo.wav'
fixture.parent.mkdir(exist_ok=True)
t = np.arange(8000) / 8000
samples = np.column_stack((.6 * np.sin(2 * np.pi * 440 * t), .4 * np.sin(2 * np.pi * 880 * t)))
wavfile.write(fixture, 8000, (samples * 32767).astype(np.int16))

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context(viewport={'width': 1440, 'height': 1100}, locale='uk-UA')
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    context._sync(context._impl_obj._show_recorder({
        'language': 'python', 'mode': 'recording',
        'outputFile': str(HERE / 'recording_raw.py'),
        'handleSIGINT': False,
    }))
    page = context.new_page()
    page.set_default_timeout(30000)
    page.goto('http://127.0.0.1:8000/')  # 1
    page.get_by_label('WAV-файли').set_input_files(str(fixture))  # 2
    page.get_by_label('Кількість процесів').select_option(value='1')  # 3
    page.get_by_label('Фільтр', exact=True).select_option(value='lowpass')  # 4
    page.get_by_role('button', name='Почати аналіз').click()  # 5
    expect(page.locator('#run-status')).to_have_attribute('data-state', 'completed', timeout=30000)
    page.locator('#file-list button', has_text='stereo.wav').click()  # 6
    expect(page.locator('#detail-name')).to_have_text('stereo.wav')
    page.get_by_text('Дані спектра', exact=True).click()  # 7
    expect(page.locator('#spectrum-table tbody tr').first).to_be_visible()
    page.screenshot(path=HERE / 'recorder-result.png', full_page=True)
    context.tracing.stop(path=HERE / 'recording.trace.zip')
    context.close()
    browser.close()
print((HERE / 'recording_raw.py').read_text())
