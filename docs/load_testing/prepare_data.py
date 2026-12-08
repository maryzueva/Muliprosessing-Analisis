"""Create isolated baseline/volume databases with one genuine FFT result each."""
from pathlib import Path
import json
import sqlite3
from audio_contracts import FileJob
from batch_proc import process_file
from result_store import ResultStore

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'.mlt-web'/'load-testing'

def prepare(name,extra):
 folder=PRIVATE/name;folder.mkdir(parents=True,exist_ok=True)
 database=folder/'history.sqlite3'
 if database.exists():raise RuntimeError('Use a new data directory; existing measurement data must not be overwritten')
 with ResultStore(database) as store:
  with store.connection:
   store.connection.executemany(
    "INSERT INTO analysis_run(run_id,status,expected_count,worker_count,parent_pid,finished_at,peak_json) "
    "VALUES(?,'completed',0,1,1,'2026-12-08T00:00:00Z','{}')",
    [(f'volume-{i:05d}',) for i in range(extra)])
  run=store.create_run(expected_count=1,worker_count=1)
  result=process_file(FileJob('load-fixture',ROOT/'docs/api_testing/fixtures/stereo.wav','stereo.wav'))
  assert result.succeeded
  result_id=store.save_result(run,result);assert result_id==1
  store.finish_run(run);store.update_run(run,{'title':'JMeter · WAV spectrum'})
 return {'dataset':name,'synthetic_empty_runs':extra,'total_runs':extra+1,'result_id':result_id,
         'frame_count':result.packet.frame_count,'sample_rate_hz':result.packet.sample_rate_hz,'channel_count':result.packet.channel_count}

if __name__=='__main__':
 data=[prepare('baseline',0),prepare('volume',10000)]
 (ROOT/'docs/load_testing/datasets.json').write_text(json.dumps(data,indent=2)+'\n')
 print('Prepared isolated baseline1 / volume10001 runs; genuine stereo WAV result id1.')
