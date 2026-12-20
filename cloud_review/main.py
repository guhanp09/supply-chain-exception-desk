"""Read-only, synthetic order reconciliation for the Cloud Run functions runtime."""
import json
import re

import functions_framework
from flask import jsonify
from supplyops.pilot import pilot_readout, reconcile_pilot
from supplyops.planning import PROJECT, load_snapshot, reviewed

AUDIT = json.loads((PROJECT / 'data' / 'pilot-audit.json').read_text())
EXPECTED = {row['id']: row for row in AUDIT['expected_cases']}
MAX_BYTES = 32768


def validate(body):
    if not isinstance(body, dict) or set(body) != {'snapshot', 'queue'}:
        raise ValueError('Provide a snapshot date and the complete queue.')
    if body['snapshot'] != AUDIT['snapshot']:
        raise ValueError('The date must match the pinned pilot register.')
    queue = body['queue']
    if not isinstance(queue, list) or not 1 <= len(queue) <= 100:
        raise ValueError('Use between 1 and 100 queue rows.')
    ids = set()
    for row in queue:
        if not isinstance(row, dict) or set(row) != {'id', 'gap', 'severity'}:
            raise ValueError('Each row needs only id, gap and severity.')
        code = row['id']
        if not isinstance(code, str) or not re.fullmatch(r'PO-[0-9]{3,6}', code) or code in ids:
            raise ValueError('Use unique purchase order IDs such as PO-104.')
        if type(row['gap']) is not int or not 0 <= row['gap'] <= 1000000:
            raise ValueError('Use a non-negative integer shortage of at most one million units.')
        if row['severity'] not in ('Covered', 'Watch', 'Critical'):
            raise ValueError('Unknown severity.')
        ids.add(code)
    return queue


def brief(queue, checks):
    report = reconcile_pilot(AUDIT, queue, checks)
    observed = {row['id']: row for row in queue}
    actions = []
    today = report['snapshot']
    next_day = report['next_review_by']

    def task(order, cause, action, owner, urgent):
        actions.append(dict(order=order, cause=cause, action=action, owner=owner,
                            due=today if urgent else next_day, urgent=urgent))

    for row in report['missing']:
        task(row['id'], f"Missing from the queue. The register shows a shortage of {row['shortage']} units.",
             'Confirm the source record, restore the row and rerun all five checks.', row['owner'], row['critical'])
    for code in report['disagreement']:
        ref, actual = EXPECTED[code], observed[code]
        critical = 'critical' if ref['critical'] else 'noncritical'
        note = (f"Queue shows {actual['gap']} units short ({actual['severity'].lower()}). "
                f"Register shows {ref['shortage']} units short ({critical}).")
        task(code, note, 'Reconcile the quantity and severity with the order owner, then rerun the audit.',
             ref['owner'], ref['critical'] or actual['severity'] == 'Critical')
    for code in report['unexpected']:
        task(code, 'Order absent from the audit register.', 'Verify the source and isolate the unmatched row.',
             AUDIT['source_owner'], True)
    for check in checks:
        if not check['passed']:
            task('Control', check['name'], 'Keep writes disabled and rerun the failed control.', 'Engineering', True)
    blockers = [gate['name'] for gate in report['gates'] if not gate['passed']]
    if not blockers:
        task('Decision', 'Every audited order matches the queue.', 'Keep the current process until the sponsor approves a read-only pilot.',
             'Program sponsor', False)
    actions.sort(key=lambda a: (not a['urgent'], a['order'], a['cause']))
    return {'snapshot': today, 'recommendation': 'Hold rollout' if blockers else 'Request sponsor approval',
            'owner': report['decision_owner'], 'review_by': next_day, 'failures': blockers,
            'gates': report['gates'], 'actions': actions, 'can_change_orders': False}


@functions_framework.http
def review_orders(request):
    if request.method != 'POST':
        return jsonify(error='Use POST.'), 405, {'Allow': 'POST'}
    if request.mimetype != 'application/json':
        return jsonify(error='Send application/json.'), 415
    if request.content_length is None or request.content_length > MAX_BYTES:
        return jsonify(error='A body of at most 32 KiB with a known length is required.'), 413
    try:
        queue = validate(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    # The caller cannot supply the authority limits, reference cases or control results.
    checks = pilot_readout(AUDIT, reviewed(load_snapshot()))['checks']
    if len(checks) != 5:
        return jsonify(error='Control suite incomplete. Keep the current process.'), 503
    return jsonify(brief(queue, checks)), 200, {'Cache-Control': 'no-store'}
