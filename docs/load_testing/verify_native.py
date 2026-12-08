"""Cross-check native JMeter Graph Results counters against independently parsed JTL."""
from pathlib import Path
import csv
import json
import re

HERE=Path(__file__).resolve().parent
summary=json.loads((HERE/'summary.json').read_text())
expected={c['case']['name']+'_'+page:values for c in summary['cases'] for page,values in c['pages'].items()}
observed=list(csv.DictReader((HERE/'native-graph-metrics.tsv').open(),delimiter='\t'))
assert len(observed)==len(expected)==21
checks=[]
for row in observed:
    reference=expected[row['graph']]
    def number(text):return float(re.sub(r'[^0-9.,-]','',text).replace(',','.'))
    assert int(row['samples'])==reference['samples'],row['graph']
    assert abs(number(row['average_ms'])-reference['mean_ms'])<1.01,row['graph']
    assert abs(number(row['deviation_ms'])-reference['deviation_ms'])<1.01,row['graph']
    assert abs(number(row['throughput_per_minute'])-reference['throughput_rps']*60)<.05,row['graph']
    assert (HERE/'screenshots'/('graph-'+row['graph']+'.png')).is_file()
    checks.append({'graph':row['graph'],'samples':int(row['samples']),'native_mean_ms':number(row['average_ms']),
        'native_deviation_ms':number(row['deviation_ms']),'native_throughput_per_minute':number(row['throughput_per_minute']),'matches_jtl':True})
(HERE/'native-verification.json').write_text(json.dumps(checks,indent=2)+'\n')
print('All21 native Graph Results counters match raw JTL (integer display/rounded rates accounted for).')
