"""Provider-specific URLs and response mapping live exclusively in the plugin."""
import re
from .contracts import PluginError


def account_name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', value):
        raise PluginError(400, 'Podaj nazwę konta, np. moja-firma, bez pełnego URL.')
    return value


def rows(value):
    if not isinstance(value, list) or len(value) > 1000 or any(not isinstance(row, dict) for row in value):
        raise PluginError(502, 'Nieprawidłowa odpowiedź Fakturowni.')
    return value


def display(value, limit=500):
    return str(value if value is not None else '')[:limit]


def public_invoice(value, *, detail=False):
    # Explicit fields: no API tokens, private provider metadata or HTML.
    fields = {'id': 'id', 'number': 'number', 'status': 'status', 'buyer': 'buyer_name',
              'total': 'price_gross', 'currency': 'currency', 'date': 'issue_date',
              'due_date': 'payment_to'}
    result = {key: display(value.get(source)) for key, source in fields.items()}
    if detail:
        result['positions'] = [
            {'name': display(row.get('name')),
             'quantity': display(row.get('quantity'), 40),
             'total': display(row.get('total_price_gross'), 40)}
            for row in rows(value.get('positions') or [])]
    return result


class Fakturownia:
    def __init__(self, transport):
        self.transport = transport

    def _get(self, connection, path, params):
        # Only the official account subdomain; arbitrary URLs are not accepted.
        origin = 'https://' + account_name(connection.account) + '.fakturownia.pl'
        return self.transport.get_json(origin + path, params={**params, 'api_token': connection.api_token})

    def customer(self, connection, client):
        tax_no = re.sub(r'[^A-Z0-9]', '', str(client.get('tax_no') or '').upper())
        email = str(client.get('email') or '').strip().casefold()
        if not tax_no and not email:
            raise PluginError(409, 'Klient nie ma NIP-u ani e-maila do dopasowania.')
        key, wanted = ('tax_no', tax_no) if tax_no else ('email', email)
        result = rows(self._get(connection, '/clients.json', {key: wanted}))
        def matches(row):
            if tax_no:
                return re.sub(r'[^A-Z0-9]', '', str(row.get('tax_no') or '').upper()) == tax_no
            return str(row.get('email') or '').strip().casefold() == email
        matches_found = [row for row in result if matches(row)]
        if len(matches_found) != 1 or not str(matches_found[0].get('id') or '').isdigit():
            raise PluginError(409, 'Brak jednoznacznego dopasowania klienta w Fakturowni.')
        return int(matches_found[0]['id'])

    def invoices(self, connection, query):
        return rows(self._get(connection, '/invoices.json', query))

    def invoice(self, connection, invoice_id):
        value = self._get(connection, f'/invoices/{invoice_id}.json', {})
        if not isinstance(value, dict) or str(value.get('id')) != str(invoice_id):
            raise PluginError(404, 'Nie znaleziono faktury.')
        return value
