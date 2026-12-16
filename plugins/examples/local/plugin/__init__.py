"""Independent plugin: its only CRM dependency is the public host SDK."""
import json
from flask import Flask, jsonify, request


def create_plugin(host):
    app = Flask(__name__)

    @app.get('/view')
    def view():
        prefix = host.base_path
        return ('<!doctype html><html lang="pl"><meta charset="utf-8"><title>Moi klienci</title>'
                '<link rel="stylesheet" href="'+prefix+'/static/style.css">'
                '<script src="'+prefix+'/bootstrap/config.js"></script>'
                '<script src="'+prefix+'/static/sdk.js"></script>'
                '<script defer src="'+prefix+'/static/main.js"></script>'
                '<h1>Moi klienci</h1>'
                '<form id="filters"><input type="search" id="search" maxlength="120" '
                'aria-label="Nazwa klienta" placeholder="Nazwa klienta"><button>Szukaj</button></form>'
                '<p id="status" role="status">Łączenie…</p><ul id="clients"></ul>'
                '<nav><button id="previous" disabled>Poprzednia</button>'
                '<button id="next" disabled>Następna</button></nav></html>')

    @app.get('/bootstrap/config.js')
    def configuration():
        origin = host.base_url.split('/plugins-local/')[0]
        return 'window.pluginHostOrigin='+json.dumps(origin)+';', 200, {'Content-Type': 'application/javascript'}

    @app.get('/api/clients')
    def clients():
        # The SDK intersects admin approval, user consent and record ownership.
        page = request.args.get('page', '1')
        search = request.args.get('search', '').strip()
        if not page.isascii() or not page.isdigit() or len(page) > 6 or not 1 <= int(page) <= 100000 or len(search) > 120:
            return jsonify(error='Nieprawidłowa strona lub wyszukiwana nazwa.'), 400
        return jsonify(host.current().call('clients.list', {'limit': 25, 'page': int(page), 'search': search}))

    return app
