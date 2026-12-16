import unittest
from flask_jwt_extended import create_access_token

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.client import Client
from app.models.user import User


class CustomFieldsTest(unittest.TestCase):
    def setUp(self):
        class TestConfig(Config):
            TESTING = True
            SQLALCHEMY_DATABASE_URI = 'sqlite://'
            JWT_SECRET_KEY = 'test-secret-key-with-at-least-32-bytes'

        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        admin = User(email='admin@test.local', password_hash='unused', first_name='Admin', last_name='Test', role='admin')
        client = Client(name='Klient z polami')
        db.session.add_all([admin, client])
        db.session.commit()
        self.admin_id = admin.id
        self.client_id = client.id
        self.client = self.app.test_client()
        self.headers = {'Authorization': 'Bearer ' + create_access_token(identity=str(self.admin_id))}

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_custom_fields_crud_and_values(self):
        # 1. Initially empty
        res = self.client.get('/api/custom-fields', headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), [])

        # Values for record with 0 fields
        res = self.client.get(f'/api/custom-fields/clients/{self.client_id}', headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {})

        # 2. Create boolean, number, text fields
        bool_field = self.client.post('/api/custom-fields', json={
            'entity': 'clients', 'label': 'Zgoda marketingowa', 'kind': 'boolean'
        }, headers=self.headers).get_json()
        num_field = self.client.post('/api/custom-fields', json={
            'entity': 'clients', 'label': 'Rabat procentowy', 'kind': 'number'
        }, headers=self.headers).get_json()
        text_field = self.client.post('/api/custom-fields', json={
            'entity': 'clients', 'label': 'Numer umowy', 'kind': 'text'
        }, headers=self.headers).get_json()

        # 3. Save values with boolean true/false and comma-separated float
        res = self.client.put(f'/api/custom-fields/clients/{self.client_id}', json={
            str(bool_field['id']): True,
            str(num_field['id']): '15,5',
            str(text_field['id']): 'UM/2026/01',
        }, headers=self.headers)
        self.assertEqual(res.status_code, 200)

        # 4. Read values back
        values = self.client.get(f'/api/custom-fields/clients/{self.client_id}', headers=self.headers).get_json()
        self.assertEqual(values[str(bool_field['id'])], 'true')
        self.assertEqual(values[str(num_field['id'])], '15.5')
        self.assertEqual(values[str(text_field['id'])], 'UM/2026/01')

        # 5. Delete field
        del_res = self.client.delete(f'/api/custom-fields/{bool_field["id"]}', headers=self.headers)
        self.assertEqual(del_res.status_code, 200)
        values_after = self.client.get(f'/api/custom-fields/clients/{self.client_id}', headers=self.headers).get_json()
        self.assertNotIn(str(bool_field['id']), values_after)

    def create_field(self, kind, **kwargs):
        return self.client.post('/api/custom-fields', headers=self.headers,
                                json=dict(entity='clients', label=kind, kind=kind, **kwargs))

    def put_values(self, data):
        return self.client.put(f'/api/custom-fields/clients/{self.client_id}', headers=self.headers, json=data)

    def test_choice_options_and_existing_values(self):
        for options in (None, [], [' '], [' A', 'A'], [1], ['a' * 101], [str(i) for i in range(101)]):
            self.assertEqual(self.create_field('select', options=options).status_code, 400)
        for kind in ('select', 'multiselect', 'radio'):
            with self.subTest(kind=kind):
                field = self.create_field(kind, options=[' A ', 'B, C', 'D'], required=True).get_json()
                self.assertEqual(field['options'], ['A', 'B, C', 'D'])
                key = str(field['id'])
                value = ['B, C', 'A'] if kind == 'multiselect' else 'A'
                for invalid in ('', None, [], ['A', 'A'], ['E'], 'E', 123):
                    self.assertEqual(self.put_values({key: invalid}).status_code, 400)
                self.assertEqual(self.put_values({key: value}).get_json()[key], value)
                rows = self.client.get('/api/custom-fields/clients/values', headers=self.headers).get_json()
                self.assertEqual(rows[str(self.client_id)][key], value)
                url = '/api/custom-fields/' + key
                for change in ({'options': ['B, C']}, {'kind': 'text'}, {'entity': 'tasks'}):
                    self.assertEqual(self.client.put(url, headers=self.headers, json=change).status_code, 409)
                update = {'options': ['B, C', 'A', 'New'], 'required': False}
                self.assertEqual(self.client.put(url, headers=self.headers, json=update).status_code, 200)
                self.assertEqual(self.put_values({key: ''}).get_json()[key], [] if kind == 'multiselect' else '')

    def test_typed_values(self):
        for kind, good, bad in [
            ('integer', '-12', '1.2'), ('percent', '0', '101'), ('currency', '12,30', '12.349'),
            ('rating', '5', '0'), ('color', '#Abc123', '#ff'), ('time', '21:30', '24:05'),
            ('datetime', '2026-02-28T15:40', '2026-02-29T15:40'),
            ('email', 'mail@example.com', 'abc'), ('phone', '+48 111 222 333', 'abc'),
            ('url', 'https://example.com', 'javascript:alert(1)'),
        ]:
            with self.subTest(kind=kind):
                key = str(self.create_field(kind).get_json()['id'])
                self.assertEqual(self.put_values({key: good}).get_json()[key], good.replace(',', '.'))
                self.assertEqual(self.put_values({key: bad}).status_code, 400)
                self.assertEqual(self.put_values({key: None}).get_json()[key], '')


if __name__ == '__main__':
    unittest.main()
