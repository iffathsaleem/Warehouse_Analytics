import csv,sys
from pathlib import Path
root=Path(sys.argv[1])
def read(name):
    with (root/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
history=sorted(read('history'),key=lambda r:r['event_timestamp'])
offset=0
print('split,rows,positives,rule_matches,equal_stock_demand,chronological_match')
for name in ('train','validation','test'):
    rows=read(name)
    block=history[offset:offset+len(rows)]
    offset+=len(rows)
    def key(r): return tuple(r[k] for k in rows[0])
    pairs=[(float(r['Actual_Demand'])-float(r['Current_Stock_Level']),int(r['Target'])) for r in rows]
    print(name,len(rows),sum(y for d,y in pairs),sum((d>0)==y for d,y in pairs),sum(d==0 for d,y in pairs),sorted(map(key,rows))==sorted(map(key,block)),sep=',')
assert offset==len(history)
