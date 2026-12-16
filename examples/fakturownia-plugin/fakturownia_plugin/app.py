"""Independent HTTP application. Infrastructure adapters are mandatory."""
from pathlib import Path
import json
from urllib.parse import urlsplit
from flask import Flask, Response, jsonify, request
from .contracts import PluginError


def create_app(authenticator, service, crm_origin):
    parts = urlsplit(crm_origin)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or parts.path or parts.query or parts.fragment:
        raise ValueError('Provide the exact HTTPS origin of the trusted CRM.')
    app = Flask(__name__, static_folder=str(Path(__file__).parent / 'static'), static_url_path='/static')
    app.config['MAX_CONTENT_LENGTH'] = 16384

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            f"frame-ancestors {crm_origin}; object-src 'none'; base-uri 'none'; form-action 'self'")
        return response

    @app.errorhandler(PluginError)
    def error(value):
        return jsonify(error=str(value)), value.status

    @app.get('/')
    def index():
        return app.send_static_file('index.html')

    @app.get('/runtime.js')
    def runtime_config():
        # Public configuration, never session identifiers or credentials.
        return Response('window.ZenPluginExample = ' + json.dumps({'hostOrigin': crm_origin}) + ';', mimetype='application/javascript')

    @app.get('/api/session')
    def session_info():
        session = authenticator.authenticate(request, mutation=False)
        service.crm.check(session, all_invoices=False, client_id=None)
        return jsonify(csrf_token=authenticator.csrf_token(session))

    @app.route('/api/connection', methods=['GET', 'PUT'])
    def connection():
        session = authenticator.authenticate(request, mutation=request.method == 'PUT')
        if request.method == 'GET':
            return jsonify(service.connection_status(session))
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise PluginError(400, 'Nieprawidłowe dane ustawień.')
        return jsonify(service.save_connection(session, payload))

    def params():
        if any(len(request.args.getlist(key)) != 1 for key in request.args):
            raise PluginError(400, 'Powtórzone parametry.')
        return request.args.to_dict()

    @app.get('/api/invoices')
    def invoices():
        session = authenticator.authenticate(request, mutation=False)
        return jsonify(service.list_invoices(session, params()))

    @app.get('/api/invoices/<int:invoice_id>')
    def invoice(invoice_id):
        session = authenticator.authenticate(request, mutation=False)
        return jsonify(service.detail(session, invoice_id, params()))

    return app
