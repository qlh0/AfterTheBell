"""Apply the reviewed scoring ledger and tabulate paired diary results."""
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
from statistics import mean


directory = Path(__file__).resolve().parent
rows = [json.loads(line) for line in (directory / 'diary-expansion-raw.jsonl').read_text(encoding='utf-8').splitlines()]
ledger = json.loads((directory / 'diary-expansion-review.json').read_text(encoding='utf-8'))
expected = set(product({row['case'] for row in rows}, (1, 2), (False, True), (False, True)))
observed = {(row['case'], row['repeat'], row['ordinary'], row['historical']) for row in rows}
assert len(rows) == len(observed) == len(expected) == 192 and observed == expected
assert Counter(row['group'] for row in rows) == {'present': 64, 'absent': 64, 'similar': 64}
assert set(map(int, ledger['absent'])) == {i for i, row in enumerate(rows, 1) if row['group'] == 'absent'}
for i, row in enumerate(rows, 1):
    edits = ledger['absent'] if row['group'] == 'absent' else ledger['positive_overrides']
    row['score'] = edits.get(str(i), row['provisional_score'])
    row['row'] = i
    row['passed'] = row['score'] in {'correct', 'correct_rejection'}

groups = []
comparisons = []
for ordinary in (True, False):
    for historical in (False, True):
        selected = [row for row in rows if row['ordinary'] == ordinary and row['historical'] == historical]
        scores = {name: dict(Counter(row['score'] for row in selected if row['group'] == name))
                  for name in ('present', 'absent', 'similar')}
        usage = [row for row in selected if row['has_usage']]
        single = [row for row in usage if row['attempts'] == 1]
        groups.append(dict(ordinary=ordinary, historical=historical, n=len(selected), scores=scores,
                           attempts=sum(row['attempts'] for row in selected),
                           sources=dict(Counter(row['source'] for row in selected)),
                           target_in_diary=sum(row['target_in_diary'] for row in selected),
                           target_in_other=sum(row['target_in_other'] for row in selected),
                           foil_in_diary=sum(row['foil_in_diary'] for row in selected),
                           mean_input_tokens=round(mean(r['input_tokens'] for r in usage), 1),
                           mean_output_tokens=round(mean(r['output_tokens'] for r in usage), 1),
                           usage_responses=len(usage), single_attempt_count=len(single),
                           single_attempt_mean_input_tokens=round(mean(r['input_tokens'] for r in single), 1)))
    per_case = defaultdict(Counter)
    for row in rows:
        if row['ordinary'] == ordinary:
            per_case[row['case']][row['historical']] += row['passed']
    for name in ('present', 'absent', 'similar', 'positives'):
        subset = [v for k, v in per_case.items() if k.startswith(name) or (name == 'positives' and not k.startswith('absent'))]
        comparisons.append(dict(ordinary=ordinary, scope=name, cases=len(subset),
                                improved=sum(v[True] > v[False] for v in subset),
                                tied=sum(v[True] == v[False] for v in subset),
                                declined=sum(v[True] < v[False] for v in subset)))

data = dict(groups=groups, paired_by_case=comparisons)
(directory / 'diary-expansion-summary.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
