import json
import re
from datetime import date, datetime, time
from urllib.parse import urlsplit
from decimal import Decimal, InvalidOperation
from flask import Blueprint, request, jsonify, abort
from flask_jwt_extended import jwt_required
from ..extensions import db
from ..models.workspace import CustomField, CustomValue
from ..utils.deletion import current_user, is_admin
from ..utils.permissions import has_permission, MODULES

custom_fields_bp = Blueprint('custom_fields', __name__)


def entities():
    from ..models.client import Client
    from ..models.lead import Lead
    from ..models.contact import Contact
    from ..models.task import Task
    from ..models.meeting import Meeting
    from ..models.service import Service
    from ..models.service_catalog import ServiceCatalog
    from ..models.document import Document
    from ..models.offer import Offer
    from ..models.template import Template
    from ..models.user import User
    from ..models.project import Project
    return dict(clients=Client, leads=Lead, contacts=Contact, tasks=Task,
                meetings=Meeting, services=Service, service_catalog=ServiceCatalog,
                documents=Document, offers=Offer, templates=Template, users=User, projects=Project)


CHOICES = ('select', 'multiselect', 'radio')
KINDS = CHOICES + ('text', 'textarea', 'number', 'date', 'boolean', 'integer', 'currency',
                   'percent', 'rating', 'email', 'phone', 'url', 'time', 'datetime', 'color')


def definition(data, field=None):
    if not isinstance(data, dict):
        return None
    kind = data.get('kind', field.kind if field else None)
    entity = data.get('entity', field.entity if field else None)
    label = data.get('label', field.label if field else '')
    if (kind not in KINDS or not isinstance(entity, str) or entity not in entities()
            or not isinstance(label, str) or not 1 <= len(label.strip()) <= 120):
        return None
    options = []
    if kind in CHOICES:
        raw = data.get('options', field.options if field else None)
        if not isinstance(raw, list) or not 1 <= len(raw) <= 100:
            return None
        for item in raw:
            if not isinstance(item, str) or not 1 <= len(item.strip()) <= 100 or len(item.splitlines()) != 1:
                return None
            options.append(item.strip())
        if len(set(options)) != len(options):
            return None
    return dict(kind=kind, entity=entity, label=label.strip(), options=options,
                required=bool(data.get('required', field.required if field else False)))


def decoded(field, value):
    if field.kind == 'multiselect':
        return json.loads(value) if value else []
    return value


def normalized(field, value):
    kind = field.kind
    if value is None or value == '' or (kind == 'multiselect' and value == []):
        if field.required:
            raise ValueError()
        return ''
    if kind == 'multiselect':
        if (not isinstance(value, list) or len(value) > len(field.options)
                or any(item not in field.options for item in value) or len(set(value)) != len(value)):
            raise ValueError()
        return json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (str, int, float, bool)):
        raise ValueError()
    value = str(value)
    if len(value) > 10000 or (field.required and not value.strip()):
        raise ValueError()
    if kind in ('text', 'textarea'):
        return value
    value = value.strip()
    if kind in CHOICES and value not in field.options:
        raise ValueError()
    if kind in ('number', 'integer', 'currency', 'percent'):
        value = value.replace(',', '.')
        number = Decimal(value)
        if not number.is_finite() or '_' in value:
            raise ValueError()
        if kind == 'integer' and not re.fullmatch(r'-?[0-9]+', value):
            raise ValueError()
        if kind == 'currency' and not re.fullmatch(r'-?[0-9]+(?:\.[0-9]{1,2})?', value):
            raise ValueError()
        if kind == 'percent' and not 0 <= number <= 100:
            raise ValueError()
    elif kind == 'date':
        date.fromisoformat(value)
    elif kind in ('datetime', 'time'):
        if not re.fullmatch((r'\d{4}-\d\d-\d\dT' if kind == 'datetime' else '') + r'\d\d:\d\d', value):
            raise ValueError()
        (datetime if kind == 'datetime' else time).fromisoformat(value)
    elif kind == 'boolean':
        value = value.lower()
        if value not in ('true', 'false'):
            raise ValueError()
    elif kind == 'rating' and value not in ('1', '2', '3', '4', '5'):
        raise ValueError()
    elif kind == 'color' and not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError()
    elif kind == 'email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise ValueError()
    elif kind == 'phone' and (not re.fullmatch(r'\+?[0-9 ().-]{3,32}', value) or not re.search(r'\d', value)):
        raise ValueError()
    elif kind == 'url':
        url = urlsplit(value)
        if url.scheme not in ('http', 'https') or not url.hostname or re.search(r'\s', value):
            raise ValueError()
    return value


@custom_fields_bp.before_request
@jwt_required()
def authorize():
    user = current_user()
    if not user or not user.is_active:
        abort(403)


@custom_fields_bp.route('', methods=['GET', 'POST'])
def definitions():
    if request.method == 'GET':
        return jsonify([f.to_dict() for f in CustomField.query.order_by(CustomField.id).all()])
    if not is_admin():
        abort(403)
    attrs = definition(request.get_json())
    if not attrs:
        return jsonify(error='Nieprawidłowa definicja pola'), 400
    field = CustomField(**attrs)
    db.session.add(field)
    db.session.commit()
    return jsonify(field.to_dict()), 201


@custom_fields_bp.route('/<int:field_id>', methods=['PUT'])
def update_definition(field_id):
    if not is_admin():
        abort(403)
    field = db.get_or_404(CustomField, field_id)
    attrs = definition(request.get_json(), field)
    if not attrs:
        return jsonify(error='Nieprawidłowa definicja pola'), 400
    used = CustomValue.query.filter_by(field_id=field.id).filter(CustomValue.value != '')
    if (field.entity != attrs['entity'] or field.kind != attrs['kind']) and used.first():
        return jsonify(error='Nie można zmienić typu ani modułu pola z zapisanymi wartościami.'), 409
    if set(field.options or []) - set(attrs['options']):
        for row in used:
            selected = decoded(field, row.value) if field.kind == 'multiselect' else [row.value]
            if set(selected) - set(attrs['options']):
                return jsonify(error='Nie można usunąć opcji używanej w rekordach.'), 409
    for key, value in attrs.items():
        setattr(field, key, value)
    db.session.commit()
    return jsonify(field.to_dict()), 200


@custom_fields_bp.route('/<int:field_id>', methods=['DELETE'])
def remove_definition(field_id):
    if not is_admin():
        abort(403)
    field = db.get_or_404(CustomField, field_id)
    CustomValue.query.filter_by(field_id=field_id).delete()
    db.session.delete(field)
    db.session.commit()
    return jsonify(ok=True)


@custom_fields_bp.route('/<entity>/values', methods=['GET'])
def entity_values(entity):
    model = entities().get(entity)
    if model is None:
        abort(404)
    if entity == 'users' and not is_admin():
        abort(403)
    fields = CustomField.query.filter_by(entity=entity).all()
    if not fields:
        return jsonify({})
    field_ids = {f.id: f for f in fields}
    query = CustomValue.query.filter(CustomValue.field_id.in_(list(field_ids)))
    ids_arg = request.args.get('ids')
    if ids_arg:
        try:
            record_ids = [int(x) for x in ids_arg.split(',') if x.strip()]
            if record_ids:
                query = query.filter(CustomValue.record_id.in_(record_ids))
        except ValueError:
            pass
    rows = query.all()
    res = {}
    for r in rows:
        rec_key = str(r.record_id)
        if rec_key not in res:
            res[rec_key] = {}
        res[rec_key][str(r.field_id)] = decoded(field_ids[r.field_id], r.value)
    return jsonify(res)



@custom_fields_bp.route('/<entity>/<int:record_id>', methods=['GET', 'PUT'])
def values(entity, record_id):
    model = entities().get(entity)
    if model is None:
        abort(404)
    record = db.get_or_404(model, record_id)
    if getattr(record, 'deleted_at', None):
        abort(404)
    if entity == 'users' and not is_admin() and current_user().id != record_id:
        abort(403)
    if request.method == 'PUT' and not (is_admin() or (entity in MODULES and has_permission(current_user(), f'{entity}.edit')) or (entity == 'users' and current_user().id == record_id)):
        abort(403)
    fields = CustomField.query.filter_by(entity=entity).all()
    if request.method == 'PUT':
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify(error='Nieprawidłowa wartość pola własnego'), 400
        clean = {}
        try:
            for field in fields:
                if str(field.id) in data:
                    clean[field.id] = normalized(field, data[str(field.id)])
        except (ValueError, InvalidOperation):
            return jsonify(error='Nieprawidłowa wartość pola własnego', field_id=field.id), 400
        for field_id, value in clean.items():
            row = CustomValue.query.filter_by(field_id=field_id, record_id=record_id).first()
            if row is None:
                row = CustomValue(field_id=field_id, record_id=record_id)
                db.session.add(row)
            row.value = value
        db.session.commit()
    if not fields:
        return jsonify({})
    rows = CustomValue.query.filter(CustomValue.field_id.in_([f.id for f in fields]), CustomValue.record_id == record_id).all()
    by_id = {f.id: f for f in fields}
    return jsonify({str(row.field_id): decoded(by_id[row.field_id], row.value) for row in rows})
