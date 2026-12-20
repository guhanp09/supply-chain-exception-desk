"""Run three feed versions through the actual HTTP adapter and export a static walkthrough."""
import json
from pathlib import Path
from shutil import copyfile

import functions_framework
from supplyops.planning import PROJECT, load_snapshot, reviewed

HERE = Path(__file__).resolve().parent


def examples():
    original = [{k: row[k] for k in ('id', 'gap', 'severity')} for row in reviewed(load_snapshot())]
    cases = {'missing': original}
    cases.update({name: original + [{'id': 'PO-216', 'gap': gap, 'severity': 'Critical'}]
                  for name, gap in [('incorrect', 4), ('reconciled', 6)]})
    return {key: {'snapshot': '2026-12-17', 'queue': values} for key, values in cases.items()}


def replay():
    client = functions_framework.create_app(target='review_orders', source=str(HERE / 'main.py')).test_client()
    results = {}
    for name, payload in examples().items():
        response = client.post('/', json=payload)
        if response.status_code != 200:
            raise RuntimeError(f'Replay failed for {name}')
        results[name] = {'request': payload, 'response': response.get_json()}
    return results


if __name__ == '__main__':
    out = PROJECT / '_site'
    out.mkdir(exist_ok=True)
    results = replay()
    (out / 'handoff.json').write_text(json.dumps(results, indent=2) + '\n')
    for file in ('handoff.html', 'handoff.css', 'handoff.js'):
        copyfile(HERE / file, out / file)
