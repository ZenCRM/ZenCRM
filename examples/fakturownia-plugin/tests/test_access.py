import unittest
from fakturownia_plugin.contracts import Connection, PluginError, Session
from fakturownia_plugin.service import InvoiceService


class CRM:
    allowed = True
    full_account_allowed = True
    def check(self, session, *, all_invoices, client_id):
        if not self.allowed:
            raise PluginError(403, 'Cofnięto dostęp.')
        if all_invoices and not self.full_account_allowed:
            raise PluginError(403, 'Brak uprawnienia do wszystkich faktur.')
        if client_id is not None:
            if client_id != 7:
                raise PluginError(404, 'Brak klienta.')
            return {'id': 7, 'email': 'demo@example.invalid'}


class Vault:
    def get(self, owner):
        return Connection('example', 'synthetic-test-key') if owner == ('crm-one', 'user-one', 'grant-one') else None
    def check_revision(self, owner, revision):
        if not self.get(owner) or revision != 1:
            raise PluginError(409, 'Zmieniono połączenie.')


class Provider:
    def __init__(self, crm):
        self.crm, self.revoke, self.called = crm, False, False
    def customer(self, connection, client):
        return 99
    def invoices(self, connection, query):
        self.called = True
        if self.revoke:
            self.crm.allowed = False
        return [{'id': 1, 'client_id': 99, 'number': 'FV/1'},
                {'id': 2, 'client_id': 100, 'number': 'FV/2'}]
    def invoice(self, connection, invoice_id):
        return {'id': invoice_id, 'client_id': 100, 'number': 'FV/2'}


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.session = Session('crm-one', 'user-one', 'grant-one', 'synthetic-token')
        self.crm = CRM()
        self.provider = Provider(self.crm)
        self.service = InvoiceService(self.crm, Vault(), self.provider)

    def test_zero_amounts_and_quantities_are_not_missing(self):
        from fakturownia_plugin.provider import public_invoice
        result = public_invoice({'price_gross': 0, 'positions': [
            {'quantity': 0, 'total_price_gross': 0}]}, detail=True)
        self.assertEqual(result['total'], '0')
        self.assertEqual(result['positions'], [{'name': '', 'quantity': '0', 'total': '0'}])
        self.assertEqual(result['buyer'], '')

    def test_ignored_provider_filter_does_not_expose_other_customer(self):
        result = self.service.list_invoices(self.session, {'client_id': 7})
        self.assertEqual([row['id'] for row in result['items']], ['1'])
        with self.assertRaises(PluginError) as error:
            self.service.detail(self.session, 2, {'client_id': 7})
        self.assertEqual(error.exception.status, 404)

    def test_revocation_during_io_discards_returned_invoices(self):
        self.provider.revoke = True
        with self.assertRaises(PluginError) as error:
            self.service.list_invoices(self.session, {'scope': 'all'})
        self.assertEqual(error.exception.status, 403)

    def test_foreign_client_rejected_before_provider_call(self):
        with self.assertRaises(PluginError) as error:
            self.service.list_invoices(self.session, {'client_id': 8})
        self.assertEqual(error.exception.status, 404)
        self.assertFalse(self.provider.called)

    def test_full_account_requires_explicit_permission_before_provider_call(self):
        self.crm.full_account_allowed = False
        with self.assertRaises(PluginError) as error:
            self.service.list_invoices(self.session, {'scope': 'all'})
        self.assertEqual(error.exception.status, 403)
        self.assertFalse(self.provider.called)

    def test_credentials_not_shared_between_installations_or_users(self):
        for session in [Session('crm-two', 'user-one', 'grant-one', 'synthetic-token'),
                        Session('crm-one', 'user-two', 'grant-one', 'synthetic-token')]:
            with self.assertRaises(PluginError) as error:
                self.service.list_invoices(session, {'scope': 'all'})
            self.assertEqual(error.exception.status, 409)
        self.assertFalse(self.provider.called)
