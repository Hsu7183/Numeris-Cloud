"""Cross-check the bit-sliced exhaustive solver with independent set intersections."""
from __future__ import annotations
from itertools import combinations
from pathlib import Path
import json
import random
import subprocess
import math
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_539_best_eight import ROOT, find_pwsh, read_source, validate_result

out = ROOT / 'outputs/539-frequency-top8/optimized/verification'
out.mkdir(parents=True, exist_ok=True)
rng = random.Random(539308)
for size, n, trials in [(size,n,trials) for size in (5,6) for n,trials in [(8,7),(12,79),(14,145)]]:
    draws = [rng.sample(range(n), size) for _ in range(trials)]
    source_path, result_path = out / f'input-{size}-{n}.json', out / f'result-{size}-{n}.json'
    source_path.write_text(json.dumps({'number_count': n, 'draws': draws}), encoding='utf-8')
    subprocess.run([find_pwsh(), '-NoProfile', '-File', str(ROOT / 'scripts/search_539_best_eight.ps1'),
                    '-InputPath', str(source_path), '-OutputPath', str(result_path), '-Threads', '2'], check=True, cwd=ROOT)
    result = json.loads(result_path.read_text(encoding='utf-8-sig'))
    assert result['Complete'] and result['CheckedCandidates'] == math.comb(n,8)
    expected = {target: {'count': -1, 'ties': 0, 'numbers': None} for target in range(size-2,size+1)}
    for candidate in combinations(range(n),8):
        members = set(candidate)
        counts = {target: 0 for target in range(size-2,size+1)}
        for row in draws:
            hit = len(members.intersection(row))
            if hit in counts: counts[hit] += 1
        for target, count in counts.items():
            best = expected[target]
            if count > best['count']:
                best.update(count=count, ties=1, numbers=[n+1 for n in candidate])
            elif count == best['count']:
                best['ties'] += 1
    for group in result['Sets']:
        best = expected[group['Target']]
        assert (group['MatchCount'],group['TiedOptima'],group['Numbers']) == (best['count'],best['ties'],best['numbers'])
# A 49-ball analytic case exercises bits above 39, six-hit scoring and tie counts.
n=49
source_path,result_path=out/'input-49-six.json',out/'result-49-six.json'
source_path.write_text(json.dumps({'number_count':49,'draws':[[43,44,45,46,47,48]]*7}),encoding='utf-8')
subprocess.run([find_pwsh(),'-NoProfile','-File',str(ROOT/'scripts/search_539_best_eight.ps1'),'-InputPath',str(source_path),'-OutputPath',str(result_path),'-Threads','2'],check=True,cwd=ROOT)
result=json.loads(result_path.read_text(encoding='utf-8-sig'))
assert result['Complete'] and result['CheckedCandidates']==math.comb(49,8)
for group in result['Sets']:
    target=group['Target']
    assert group['MatchCount']==7
    assert group['TiedOptima']==math.comb(6,target)*math.comb(43,8-target)
    assert group['Numbers']==list(range(1,9-target))+list(range(44,44+target))
payload = json.loads((ROOT / 'docs/data/539-best-eight.json').read_text(encoding='utf-8'))
validate_result(payload, read_source())
print('PASS: all maxima, tied-optimum counts and chosen numbers match independent Python enumeration on six 5/6-ball fixtures plus the full 49-ball analytic case; all 308 production hit records verified.')
