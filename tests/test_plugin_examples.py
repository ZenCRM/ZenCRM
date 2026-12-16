"""Exercise the examples without a provider account or a running server."""
import hashlib
import hmac
import json
import runpy
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class WebhookExampleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name) / 'events.sqlite'
        self.key = 'test-webhook-key'
        with patch.dict('os.environ', ZENCRM_WEBHOOK_KEY=self.key, ZENCRM_APP_ID='example',
                        APP_EVENT_DATABASE=str(self.database)):
            example = runpy.run_path(str(ROOT / 'plugins/examples/remote/webhook.py'))
        self.client = example['app'].test_client()

    def send(self, payload, delivery=None):
        raw = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = hmac.new(self.key.encode(), timestamp.encode() + b'.' + raw, hashlib.sha256)
        headers = {'X-ZenCRM-Timestamp': timestamp, 'X-ZenCRM-Signature': 'sha256=' + signature.hexdigest()}
        if delivery is not None:
            headers['X-ZenCRM-Delivery'] = delivery
        return self.client.post('/events', headers=headers, data=raw, content_type='application/json')

    def test_missing_or_mismatched_delivery_is_rejected(self):
        self.assertEqual(self.send({'app_id': 'example'}).status_code, 400)
        for delivery in ('', ' ', 'other'):
            result = self.send({'app_id': 'example', 'delivery_id': 'd1'}, delivery)
            self.assertEqual(result.status_code, 400)
        self.assertFalse(self.database.exists())

    def test_retry_persists_once_and_closes_database(self):
        event = {'app_id': 'example', 'delivery_id': 'd1'}
        self.assertEqual(self.client.post('/events', json=event).status_code, 401)
        for _ in range(2):
            self.assertEqual(self.send(event, 'd1').status_code, 204)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute('SELECT id FROM events').fetchall(), [('d1',)])
        self.database.unlink()
