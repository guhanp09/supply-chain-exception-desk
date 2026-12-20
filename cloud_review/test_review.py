"""Exercise the framework with real HTTP requests and the actual staged entry point."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import functions_framework
from cloud_review.package import stage
from cloud_review.replay import examples, replay, HERE
from supplyops.pilot import pilot_readout
from supplyops.planning import load_snapshot, reviewed
from cloud_review.main import AUDIT, brief


class OrderReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = functions_framework.create_app(target='review_orders', source=str(HERE / 'main.py')).test_client()

    def run_case(self, body):
        reply = self.client.post('/', json=body)
        self.assertEqual(reply.status_code, 200)
        self.assertFalse(reply.json['can_change_orders'])
        return reply.json

    def test_current_feed_maintains_original_decision(self):
        answer = self.run_case(examples()['missing'])
        base = pilot_readout(AUDIT, reviewed(load_snapshot()))
        self.assertEqual(answer['gates'], base['gates'])
        self.assertEqual(answer['recommendation'], 'Hold rollout')
        self.assertEqual(answer['actions'][0]['order'], 'PO-216')
        self.assertEqual(answer['actions'][0]['owner'], 'Supply Operations')
        self.assertEqual(answer['actions'][0]['due'], answer['snapshot'])

    def test_recovered_row_must_match_the_source(self):
        result = self.run_case(examples()['incorrect'])
        self.assertEqual(result['failures'], ['Shortage and severity agreement'])
        self.assertIn('4 units', result['actions'][0]['cause'])
        self.assertEqual(result['recommendation'], 'Hold rollout')

    def test_good_data_requests_human_decision(self):
        result = self.run_case(examples()['reconciled'])
        self.assertEqual(result['recommendation'], 'Request sponsor approval')
        self.assertEqual(result['actions'][0]['owner'], 'Program sponsor')
        self.assertEqual(result['actions'][0]['due'], '2026-12-18')

    def test_severity_cannot_hide_critical_gap(self):
        body = examples()['reconciled']
        body['queue'][-1]['severity'] = 'Watch'
        result = self.run_case(body)
        self.assertTrue(result['actions'][0]['urgent'])
        self.assertEqual(result['recommendation'], 'Hold rollout')

    def test_unmatched_rows_cannot_inflate_coverage(self):
        body = examples()['missing']
        body['queue'].append({'id': 'PO-900', 'gap': 0, 'severity': 'Covered'})
        result = self.run_case(body)
        self.assertEqual(result['gates'][0]['value'], '10/11 cases')
        self.assertIn('Source reconciliation', result['failures'])
        self.assertEqual(len(result['actions']), 2)

    def test_failed_policy_holds_even_a_clean_queue(self):
        result = brief(examples()['reconciled']['queue'], [{'name': 'Wrong approver', 'passed': False}])
        self.assertEqual(result['recommendation'], 'Hold rollout')
        self.assertEqual(result['actions'][0]['owner'], 'Engineering')

    def test_malformed_requests_have_no_recommendation(self):
        source = examples()['missing']
        cases = [[], {}, {**source, 'snapshot':'2026-12-15'}, {**source, 'override':True},
                 {**source, 'queue':[]}, {**source, 'queue':source['queue'] * 2}]
        for k, v in [('gap', False), ('gap', -1), ('severity', 'Normal'), ('id', '../PO-001'), ('owner','Admin')]:
            edited = deepcopy(source)
            edited['queue'][0][k] = v
            cases.append(edited)
        for case in cases:
            with self.subTest(case=case):
                reply = self.client.post('/', json=case)
                self.assertEqual(reply.status_code, 400)
                self.assertNotIn('recommendation', reply.json)

    def test_only_bounded_json_posts(self):
        self.assertEqual(self.client.get('/').status_code, 405)
        self.assertEqual(self.client.post('/', data='hello').status_code, 415)
        self.assertEqual(self.client.post('/', json={'payload':'x'*32768}).status_code, 413)
        self.assertEqual(self.client.post('/', data=b'{', content_type='application/json').status_code, 400)

    def test_ordering_cannot_change_decision_or_handoffs(self):
        body = examples()['missing']
        start = self.run_case(body)
        body['queue'].reverse()
        self.assertEqual(start, self.run_case(body))

    def test_isolated_package_and_walkthrough_agree(self):
        runner = """
import functions_framework, sys, json
client = functions_framework.create_app('review_orders', source='main.py').test_client()
print(json.dumps({key:client.post('/', json=case).json for key,case in json.load(sys.stdin).items()}))
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'stage'
            stage(folder)
            proc = subprocess.run([sys.executable, '-E', '-c', runner], cwd=folder, text=True,
                                  capture_output=True, input=json.dumps(examples()), check=True)
            self.assertEqual(json.loads(proc.stdout), {k: v['response'] for k, v in replay().items()})


if __name__ == '__main__':
    unittest.main()
