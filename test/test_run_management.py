"""Storage guarantees behind the protected Postman lifecycle endpoints."""
from pathlib import Path

import pytest

from audio_contracts import FileJob
from batch_proc import process_file
from result_store import ResultStore
import result_store.store as storage

FIXTURE = Path(__file__).resolve().parents[1] / 'docs/api_testing/fixtures/stereo.wav'


def save_run(store, count=1):
    run_id=store.create_run(expected_count=count, worker_count=1)
    ids=[store.save_result(run_id,process_file(FileJob(str(i),FIXTURE))) for i in range(count)]
    store.finish_run(run_id)
    return run_id,ids


def test_labels_persist_and_delete_cascades_without_touching_source(tmp_path):
    database=tmp_path/'history.sqlite3'
    original=FIXTURE.read_bytes()
    with ResultStore(database) as store:
        run,ids=save_run(store)
        before=store.load_result(ids[0]).packet.peaks_by_channel
        store.update_run(run,{'title':'Postman','note':'verified'})
        store.update_run(run,{'title':'Renamed'})
        assert store.load_result(ids[0]).packet.peaks_by_channel==before
    with ResultStore(database) as store:
        assert store.get_run(run)['title']=='Renamed'
        assert store.get_run(run)['note']=='verified'
        store.delete_run(run)
        assert store.list_runs()==[]
        assert store.connection.execute('SELECT count(*) FROM run_metadata').fetchone()[0]==0
        assert store.connection.execute('SELECT count(*) FROM spectral_peak').fetchone()[0]==0
        assert list(store.artifact_dir.iterdir())==[]
        with pytest.raises(KeyError):store.load_result(ids[0])
    assert FIXTURE.read_bytes()==original


def test_running_delete_and_invalid_patch_leave_state_unchanged(tmp_path):
    with ResultStore(tmp_path/'history.sqlite3') as store:
        run=store.create_run(expected_count=0)
        with pytest.raises(ValueError,match='running'):store.delete_run(run)
        for patch in ({}, {'worker_count':4}, {'title':None}, {'title':'x'*121}, {'note':'x'*2001}):
            with pytest.raises(ValueError):store.update_run(run,patch)
        assert store.get_run(run)['title']==''
        assert store.get_run(run)['status']=='running'


def test_staging_failure_restores_artifacts_and_sql(tmp_path,monkeypatch):
    with ResultStore(tmp_path/'history.sqlite3') as store:
        run,ids=save_run(store,count=2)
        names=sorted(p.name for p in store.artifact_dir.glob('*.npz'))
        real_replace=storage.replace
        calls=0
        def fail_second(source,target):
            nonlocal calls
            calls+=1
            if calls==2:raise OSError('simulated staging failure')
            return real_replace(source,target)
        monkeypatch.setattr(storage,'replace',fail_second)
        with pytest.raises(OSError,match='staging'):store.delete_run(run)
        assert store.get_run(run)['completed_count']==2
        assert sorted(p.name for p in store.artifact_dir.iterdir())==names
        assert all(store.load_result(result).succeeded for result in ids)
