"""Read-only invoices: an explicitly authorized account or an accessible CRM customer."""
import re
from datetime import date
from flask import abort

STATUSES = {'issued', 'sent', 'paid', 'partial', 'rejected'}


def filters(params):
    from .business import positive
    page = positive(params.get('page'), 1)
    if page > 1000000:
        abort(400)
    number = params.get('number', '')
    status = params.get('status', '')
    if not isinstance(number, str) or len(number) > 120 or any(ord(c) < 32 for c in number):
        abort(400)
    if not isinstance(status, str) or (status and status not in STATUSES):
        abort(400)
    dates = []
    for key in ('date_from', 'date_to'):
        value = params.get(key, '')
        if not isinstance(value, str):
            abort(400)
        if value:
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                    raise ValueError()
                date.fromisoformat(value)
            except ValueError:
                abort(400, description='Podaj poprawny zakres dat wystawienia.')
        dates.append(value)
    if bool(dates[0]) != bool(dates[1]) or (dates[0] and dates[0] > dates[1]):
        abort(400, description='Podaj obie daty; data początkowa nie może być późniejsza od końcowej.')
    return {'page': page, 'number': number.strip(), 'status': status,
            'date_from': dates[0], 'date_to': dates[1]}


def public_invoice(value, detail=False):
    from .business import positive, label, rows
    result = {'id': positive(value.get('id')), 'number': label(value.get('number')),
              'status': label(value.get('status')), 'total': label(value.get('price_gross'), 40),
              'net': label(value.get('price_net'), 40), 'tax': label(value.get('price_tax'), 40),
              'paid': label(value.get('paid'), 40), 'currency': label(value.get('currency'), 10),
              'date': label(value.get('issue_date'), 10), 'due_date': label(value.get('payment_to'), 10),
              'buyer': label(value.get('buyer_name')), 'kind': label(value.get('kind'), 40)}
    if detail:
        result.update({'buyer_tax_no': label(value.get('buyer_tax_no'), 80),
                       'seller': label(value.get('seller_name')), 'sell_date': label(value.get('sell_date'), 10),
                       'positions': [{'name': label(item.get('name')), 'quantity': label(item.get('quantity'), 40),
                                      'unit': label(item.get('quantity_unit'), 40),
                                      'net': label(item.get('total_price_net'), 40),
                                      'total': label(item.get('total_price_gross'), 40),
                                      'tax': label(item.get('tax'), 20)}
                                     for item in rows(value.get('positions') or [], 500)]})
    return result


def run(adapter, client, operation, params):
    from .business import external_client, invoice_matches, positive, rows, label, can_view_all_invoices
    scope = params.get('scope', 'client')
    if scope not in ('client', 'all'):
        abort(400)
    account_wide = scope == 'all'
    if account_wide:
        if not can_view_all_invoices(adapter.user) or not getattr(adapter, 'invoice_account_wide', False):
            abort(403)
        adapter.check()
    selected = filters(params) if operation == 'invoices' else None
    invoice_id = positive(params.get('invoice_id')) if operation != 'invoices' else None
    external_id = None if account_wide else external_client(adapter, client)
    if external_id is None and not account_wide:
        if operation != 'invoices':
            abort(404)
        return {'items': [], 'page': selected['page'], 'has_more': False,
                'message': 'Nie znaleziono klienta w Fakturowni.'}
    if operation != 'invoices':
        invoice = adapter.fetch('GET', f'/invoices/{invoice_id}.json')
        if (not isinstance(invoice, dict) or (not account_wide and not invoice_matches(invoice, client, external_id))
                or str(invoice.get('id', '')) != str(invoice_id)):
            abort(404)
        if operation == 'pdf':
            return adapter.fetch('GET', f'/invoices/{invoice_id}.pdf', binary=True)
        return {'invoice': public_invoice(invoice, detail=True)}
    query = {'page': selected['page'], 'per_page': 25,
             'period': 'all', 'order': 'issue_date.desc'}
    if not account_wide:
        query['client_id'] = external_id
    for key in ('number', 'status'):
        if selected[key]:
            query[key] = selected[key]
    if selected['date_from']:
        query.update(period='more', date_from=selected['date_from'], date_to=selected['date_to'])
    invoices = rows(adapter.fetch('GET', '/invoices.json', params=query))
    # Repeat filters locally: a provider ignoring a filter must never widen visibility.
    def matches(item):
        return ((account_wide or invoice_matches(item, client, external_id))
                and (not selected['number'] or label(item.get('number')) == selected['number'])
                and (not selected['status'] or item.get('status') == selected['status'])
                and (not selected['date_from'] or selected['date_from'] <= label(item.get('issue_date'), 10) <= selected['date_to']))
    return {'items': [public_invoice(item) for item in invoices if matches(item)],
            'page': selected['page'], 'has_more': len(invoices) >= 25 and selected['page'] < 1000000}
