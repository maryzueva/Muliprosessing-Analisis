"""Run real CLI JMeter cases sequentially and retain raw JTL plus host observations."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
HERE=ROOT/'docs/load_testing'
RESULTS=HERE/'results'
JMETER=Path(os.environ.get('JMETER_HOME','/tmp/apache-jmeter-5.6.3'))


def listener_pid(port):
    result=subprocess.run(['lsof','-tiTCP:'+str(port),'-sTCP:LISTEN'],capture_output=True,text=True)
    return int(result.stdout.strip().splitlines()[0])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',nargs='*')
    args=parser.parse_args()
    cases=json.loads((HERE/'cases.json').read_text())['cases']
    if args.cases:
        cases=[case for case in cases if case['name'] in args.cases]
        if {case['name'] for case in cases} != set(args.cases):raise ValueError('Unknown case')
    for port in (8020,8021):
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/history',timeout=10) as response:
            assert response.status==200
    server_pids={port:listener_pid(port) for port in (8020,8021)}
    observations=json.loads((HERE/'execution.json').read_text()) if (HERE/'execution.json').exists() else []
    for case in cases:
        name=case['name'];jtl=RESULTS/(name+'.jtl')
        if jtl.exists():raise RuntimeError('Refusing to overwrite measured JTL: '+name)
        command=['java','-Xms128m','-Xmx512m','-Xss256k','-Djava.awt.headless=true',
            '-jar',str(JMETER/'bin/ApacheJMeter.jar'),'-n','-t',str(HERE/'plans'/(name+'.jmx')),
            '-l',str(jtl),'-j',str(RESULTS/(name+'.log')),
            '-Jjmeter.save.saveservice.thread_counts=true','-Jjmeter.save.saveservice.hostname=false',
            '-Jsummariser.interval=10']
        print('START '+name+' users='+str(case['users'])+' ramp='+str(case['ramp']),flush=True)
        started=time.monotonic();measurements=[];interrupted=False
        with (RESULTS/(name+'-console.txt')).open('w') as log:
            process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            while process.poll() is None:
                sample=subprocess.run(['ps','-o','pid=,rss=,%cpu=','-p',f'{process.pid},{server_pids[case["port"]]}'],capture_output=True,text=True)
                measurements.append({'elapsed_s':round(time.monotonic()-started,3),'processes':sample.stdout.strip().splitlines()})
                if time.monotonic()-started>300:
                    process.terminate();interrupted=True
                    try:process.wait(timeout=20)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
                    break
                time.sleep(2)
        entry={'case':case,'command':command,'returncode':process.returncode,'interrupted':interrupted,
            'wall_seconds':round(time.monotonic()-started,3),'resource_observations':measurements}
        observations.append(entry)
        (HERE/'execution.json').write_text(json.dumps(observations,indent=2)+'\n')
        print('DONE '+name+' code='+str(process.returncode)+' wall='+str(entry['wall_seconds']),flush=True)
        time.sleep(3)
    print(f'All {len(cases)} selected real JMeter cases executed.',flush=True)


if __name__=='__main__':main()
