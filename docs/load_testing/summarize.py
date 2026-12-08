"""Derive statistics and per-page Graph Results input strictly from raw JMeter JTL."""
from pathlib import Path
import collections
import csv
import json
import math
import statistics

HERE=Path(__file__).resolve().parent


def stats(rows):
    elapsed=[int(row['elapsed']) for row in rows]
    good=[int(row['elapsed']) for row in rows if row['success']=='true']
    start=min(int(row['timeStamp']) for row in rows)
    end=max(int(row['timeStamp'])+int(row['elapsed']) for row in rows)
    def percentile(values,p):return sorted(values)[max(0,math.ceil(len(values)*p)-1)] if values else None
    return {'samples':len(rows),'errors':len(rows)-len(good),
        'error_percent':round((len(rows)-len(good))*100/len(rows),3),
        'mean_ms':round(statistics.mean(elapsed),3),'median_ms':statistics.median(elapsed),
        'p95_ms':percentile(elapsed,.95),'deviation_ms':round(statistics.pstdev(elapsed),3),
        'successful_mean_ms':round(statistics.mean(good),3) if good else None,
        'successful_p95_ms':percentile(good,.95),
        'throughput_rps':round(len(rows)/max(.001,(end-start)/1000),3),
        'codes':dict(collections.Counter(row['responseCode'] for row in rows))}


def main():
    cases=json.loads((HERE/'cases.json').read_text())['cases']
    execution={entry['case']['name']:entry for entry in json.loads((HERE/'execution.json').read_text())}
    summary=[]
    for case in cases:
        path=HERE/'results'/(case['name']+'.jtl')
        with path.open(newline='') as stream:
            reader=csv.DictReader(stream);rows=list(reader);fields=reader.fieldnames
        counts=collections.Counter(row['threadName'] for row in rows)
        expected=case['users']*case['loops']*3
        pages={}
        for page in ['homepage','history','result']:
            selected=[row for row in rows if row['label']==case['name']+'/'+page]
            pages[page]=stats(selected)
            with (HERE/'results'/(case['name']+'_'+page+'.jtl')).open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fields);writer.writeheader();writer.writerows(selected)
        peak_rss=peak_cpu=0
        for sample in execution[case['name']]['resource_observations']:
            rss=cpu=0
            for line in sample['processes']:
                values=line.split()
                if len(values)==3:rss+=int(values[1]);cpu+=float(values[2].replace(',','.'))
            peak_rss=max(peak_rss,rss/1024);peak_cpu=max(peak_cpu,cpu)
        log=(HERE/'results'/(case['name']+'.log')).read_text(errors='replace')
        item={'case':case,**stats(rows),'expected_samples':expected,'seen_users':len(counts),
            'peak_active_threads_observed':max(int(row['allThreads']) for row in rows),
            'complete':len(rows)==expected and len(counts)==case['users'] and execution[case['name']]['returncode']==0,
            'generator_out_of_memory':('OutOfMemoryError' in log),
            'combined_peak_rss_mb':round(peak_rss,2),'combined_peak_cpu_percent':round(peak_cpu,1),'pages':pages}
        summary.append(item)
    control=next(item for item in summary if item['case']['model']=='control')
    if control['errors']:raise ValueError('Control had errors; do not claim a clean latency ranking')
    slowest=max(control['pages'],key=lambda name:control['pages'][name]['successful_mean_ms'])
    result={'cases':summary,'slowest_page_control':slowest,
        'ranking_rule':'Highest mean elapsed time among successful control_1 responses;20 sequential samples per page.',
        'percentile_method':'nearest rank','deviation':'population standard deviation of all elapsed milliseconds',
        'throughput':'samples / (last end - first start),requests per second; native Graph Results displays per minute.'}
    (HERE/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    baseline=Path('/tmp/kp4-load-baseline.log').read_text(errors='replace')
    volume=Path('/tmp/kp4-load-volume.log').read_text(errors='replace')
    error='sqlite3.OperationalError: database is locked'
    offset=baseline.index(error);start=baseline.rfind('Traceback',0,offset)
    excerpt=baseline[start:offset+len(error)].replace(str(HERE.parents[1]),'<repo>')
    (HERE/'diagnostics.json').write_text(json.dumps({'confirmed_error':error,
        'baseline_occurrences':baseline.count(error),'volume_occurrences':volume.count(error),
        'native_thread_failures':baseline.count("can't start new thread")+volume.count("can't start new thread"),
        'traceback_path_redacted':excerpt,
        'interpretation':'Concurrent ResultStore initialization reruns schema.sql including PRAGMA user_version write; HTTP500 observed under GET contention. No repair applied during these measurements.'},ensure_ascii=False,indent=2)+'\n')
    for item in summary:
        print(item['case']['name'],'samples',item['samples'],'users',item['seen_users'],'peak active',item['peak_active_threads_observed'],'errors%',item['error_percent'],'complete',item['complete'])
    print('Slowest clean-control HTML page:',slowest,control['pages'][slowest]['successful_mean_ms'],'ms')


if __name__=='__main__':main()
