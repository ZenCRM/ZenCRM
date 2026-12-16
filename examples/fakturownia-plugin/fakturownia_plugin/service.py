"""Own application logic; CRM is accessed only through a narrow authorization port."""
from datetime import date
from .contracts import Connection, PluginError
from .provider import account_name, public_invoice


def positive(value):
    if isinstance(value, bool) or not str(value).isdigit() or not 1 <= int(value) <= 1000000000:
        raise PluginError(400, 'Nieprawidłowy identyfikator lub strona.')
    return int(value)


class InvoiceService:
    def __init__(self, crm, vault, provider):
        self.crm, self.vault, self.provider = crm, vault, provider

    def connection_status(self, session):
        self.crm.check(session, all_invoices=False, client_id=None)
        value = self.vault.get(session.owner)
        return {'connected': value is not None, 'account': value.account if value else '',
                'revision': value.revision if value else 0}

    def save_connection(self, session, data):
        self.crm.check(session, all_invoices=False, client_id=None)
        if set(data) != {'account', 'api_token', 'revision'} or type(data['revision']) is not int:
            raise PluginError(400, 'Nieprawidłowe ustawienia.')
        account = account_name(data['account'])
        token = data['api_token']
        if not isinstance(token, str) or len(token) > 4096 or any(ord(c) < 32 for c in token):
            raise PluginError(400, 'Nieprawidłowy klucz API.')
        old = self.vault.get(session.owner)
        if not token:
            if not old or old.account != account:
                raise PluginError(400, 'Podaj klucz API dla tego konta.')
            token = old.api_token
        self.vault.save(session.owner, Connection(account, token), data['revision'])
        return self.connection_status(session)

    def _scope(self, session, params):
        scope = params.get('scope', 'client')
        if scope not in ('all', 'client') or (scope == 'all' and params.get('client_id') is not None):
            raise PluginError(400, 'Nieprawidłowy zakres faktur.')
        client_id = positive(params.get('client_id')) if scope == 'client' else None
        def check():
            return self.crm.check(session, all_invoices=scope == 'all', client_id=client_id)
        client = check()
        connection = self.vault.get(session.owner)
        if not connection:
            raise PluginError(409, 'Najpierw zapisz połączenie w ustawieniach pluginu.')
        # Recheck both authorization and credentials around every external request.
        def guarded(operation):
            check()
            self.vault.check_revision(session.owner, connection.revision)
            value = operation()
            check()
            self.vault.check_revision(session.owner, connection.revision)
            return value
        customer = None if scope == 'all' else guarded(lambda: self.provider.customer(connection, client))
        return connection, customer, guarded

    def list_invoices(self, session, params):
        if set(params) - {'scope', 'client_id', 'page', 'number', 'status', 'date_from', 'date_to'}:
            raise PluginError(400, 'Nieprawidłowe filtry.')
        page = positive(params.get('page', 1))
        number, status = params.get('number', ''), params.get('status', '')
        if not isinstance(number, str) or len(number) > 120 or any(ord(c) < 32 for c in number):
            raise PluginError(400, 'Nieprawidłowy numer faktury.')
        if not isinstance(status, str) or status not in ('', 'issued', 'sent', 'paid', 'partial', 'rejected'):
            raise PluginError(400, 'Nieprawidłowy status.')
        start, end = params.get('date_from', ''), params.get('date_to', '')
        if not isinstance(start, str) or not isinstance(end, str) or bool(start) != bool(end):
            raise PluginError(400, 'Podaj obie daty.')
        if start:
            try:
                if date.fromisoformat(start).isoformat() != start or date.fromisoformat(end).isoformat() != end or start > end:
                    raise ValueError()
            except ValueError:
                raise PluginError(400, 'Nieprawidłowy zakres dat.') from None
        connection, customer, guarded = self._scope(session, params)
        query = {'page': page, 'per_page': 25, 'period': 'all', 'order': 'issue_date.desc'}
        if customer is not None:
            query['client_id'] = customer
        if number:
            query['number'] = number.strip()
        if status:
            query['status'] = status
        if start:
            query.update(period='more', date_from=start, date_to=end)
        values = guarded(lambda: self.provider.invoices(connection, query))
        # Even an ignored provider filter must not widen client visibility.
        values_public = [public_invoice(row) for row in values
                         if (customer is None or str(row.get('client_id')) == str(customer))
                         and (not number or str(row.get('number') or '') == number.strip())
                         and (not status or row.get('status') == status)
                         and (not start or start <= str(row.get('issue_date') or '') <= end)]
        return {'items': values_public, 'page': page, 'has_more': len(values) >= 25}

    def detail(self, session, invoice_id, params):
        if set(params) - {'scope', 'client_id'}:
            raise PluginError(400, 'Nieprawidłowe parametry.')
        invoice_id = positive(invoice_id)
        connection, customer, guarded = self._scope(session, params)
        value = guarded(lambda: self.provider.invoice(connection, invoice_id))
        if customer is not None and str(value.get('client_id')) != str(customer):
            raise PluginError(404, 'Nie znaleziono faktury.')
        return {'invoice': public_invoice(value, detail=True)}
