"""Functional contracts for the real HTML pages measured by JMeter."""
from pathlib import Path
import pytest
pytest.importorskip('flask')
from web_ui import create_app
from result_store import ResultStore
from batch_proc import process_file
from audio_contracts import FileJob

FIXTURE=Path(__file__).resolve().parents[1]/'docs/api_testing/fixtures/stereo.wav'


def seed(folder):
    with ResultStore(folder/'history.sqlite3') as store:
        run=store.create_run(expected_count=1,worker_count=1)
        result=process_file(FileJob('html-fixture',FIXTURE,'stereo.wav'))
        result_id=store.save_result(run,result)
        store.finish_run(run)
        store.update_run(run,{'title':'<script>alert(1)</script>'})
        artifact=next(store.artifact_dir.glob('*.npz'))
    return result_id,artifact


def test_empty_history_is_html_with_navigation(tmp_path):
    client=create_app(tmp_path).test_client()
    response=client.get('/history')
    assert response.status_code==200
    assert response.mimetype=='text/html'
    assert 'Збережених запусків поки немає.' in response.get_data(as_text=True)
    assert 'href="/"' in response.get_data(as_text=True)


def test_real_history_and_result_html_escape_labels(tmp_path):
    result_id,_=seed(tmp_path)
    client=create_app(tmp_path).test_client()
    history=client.get('/history').get_data(as_text=True)
    assert f'/results/{result_id}' in history
    assert '&lt;script&gt;' in history and '<script>alert(1)' not in history
    result=client.get(f'/results/{result_id}')
    assert result.status_code==200 and result.mimetype=='text/html'
    text=result.get_data(as_text=True)
    for value in ['stereo.wav','8000','440.0','880.0','Не застосовано']:
        assert value in text
    assert text.count('<polyline ')==2
    assert result.headers['Cache-Control']=='no-store'


def test_missing_result_or_artifact_preserves_error_status_in_html(tmp_path):
    result_id,artifact=seed(tmp_path)
    client=create_app(tmp_path).test_client()
    assert client.get('/results/999999').status_code==404
    artifact.unlink()
    response=client.get(f'/results/{result_id}')
    assert response.status_code==500 and response.mimetype=='text/html'
    assert 'Результат недоступний' in response.get_data(as_text=True)
