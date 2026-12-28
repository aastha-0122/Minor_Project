"""Pharmacy and supplier directory APIs."""
import math
import re
from flask import Blueprint, request
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import Pharmacy, Supplier, Batch, User, StockTransaction, Alert, AuditLog
from routes.auth import api_response, role_required, require_auth

partners_bp = Blueprint('partners', __name__, url_prefix='/api')


def _text(payload, key, required=False, max_length=None):
    value = payload.get(key)
    if value is None:
        return None
    value = str(value).strip()
    if required and not value:
        raise ValueError(f"{key} is required.")
    if max_length and len(value) > max_length:
        raise ValueError(f"{key} must be at most {max_length} characters.")
    return value or None


def _coordinate(value, label, low, high):
    if value in (None, ''):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a valid number.")
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return result


def _audit(action, entity, entity_id, details):
    from flask_login import current_user
    db.session.add(AuditLog(
        user_id=current_user.id if current_user.is_authenticated else None,
        action=action, entity_type=entity, entity_id=str(entity_id), details=details
    ))


@partners_bp.route('/pharmacies', methods=['GET'])
@require_auth
def get_pharmacies():
    active = request.args.get('active')
    query = Pharmacy.query
    if active is not None:
        query = query.filter_by(is_active=active.lower() not in ('0', 'false', 'no'))
    return api_response(True, "Pharmacies retrieved.", data=[p.to_dict() for p in query.order_by(Pharmacy.name).all()])


@partners_bp.route('/pharmacies', methods=['POST'])
@role_required(['admin'])
def create_pharmacy():
    payload = request.get_json(silent=True) or {}
    try:
        pharmacy = Pharmacy(
            name=_text(payload, 'name', True, 150),
            address=_text(payload, 'address', max_length=255),
            city=_text(payload, 'city', True, 100),
            state=_text(payload, 'state', max_length=100),
            pincode=_text(payload, 'pincode', True, 20),
            contact=_text(payload, 'contact', max_length=50),
            latitude=_coordinate(payload.get('latitude'), 'latitude', -90, 90),
            longitude=_coordinate(payload.get('longitude'), 'longitude', -180, 180),
            is_active=bool(payload.get('is_active', True))
        )
        db.session.add(pharmacy)
        db.session.flush()
        _audit('CREATE_PHARMACY', 'Pharmacy', pharmacy.id, f"Created pharmacy {pharmacy.name}.")
        db.session.commit()
        return api_response(True, "Pharmacy created.", data=pharmacy.to_dict(), status_code=201)
    except ValueError as exc:
        db.session.rollback()
        return api_response(False, str(exc), error_code='VALIDATION_ERROR', status_code=400)


@partners_bp.route('/pharmacies/<int:pk>', methods=['GET', 'PUT', 'DELETE'])
@role_required(['admin'])
def pharmacy_detail(pk):
    pharmacy = db.session.get(Pharmacy, pk)
    if not pharmacy:
        return api_response(False, "Pharmacy not found.", error_code='NOT_FOUND', status_code=404)
    if request.method == 'GET':
        return api_response(True, "Pharmacy retrieved.", data=pharmacy.to_dict())
    if request.method == 'DELETE':
        # Keep historical references and records intact; deactivate instead.
        if pharmacy.batches.count() or pharmacy.users.count() or pharmacy.stock_transactions.count() or pharmacy.alerts.count():
            pharmacy.is_active = False
            _audit('DEACTIVATE_PHARMACY', 'Pharmacy', pk, f"Deactivated {pharmacy.name}; historical records retained.")
            db.session.commit()
            return api_response(True, "Pharmacy has linked records and was deactivated to preserve history.", data=pharmacy.to_dict())
        db.session.delete(pharmacy)
        _audit('DELETE_PHARMACY', 'Pharmacy', pk, f"Deleted pharmacy {pharmacy.name}.")
        db.session.commit()
        return api_response(True, "Pharmacy deleted.")
    payload = request.get_json(silent=True) or {}
    try:
        for key, max_len in [('name',150), ('address',255), ('city',100), ('state',100), ('pincode',20), ('contact',50)]:
            if key in payload:
                value = _text(payload, key, key in ('name','city','pincode'), max_len)
                if value is not None:
                    setattr(pharmacy, key, value)
        if 'latitude' in payload:
            pharmacy.latitude = _coordinate(payload['latitude'], 'latitude', -90, 90)
        if 'longitude' in payload:
            pharmacy.longitude = _coordinate(payload['longitude'], 'longitude', -180, 180)
        if 'is_active' in payload:
            pharmacy.is_active = bool(payload['is_active'])
        _audit('UPDATE_PHARMACY', 'Pharmacy', pk, f"Updated pharmacy {pharmacy.name}.")
        db.session.commit()
        return api_response(True, "Pharmacy updated.", data=pharmacy.to_dict())
    except ValueError as exc:
        db.session.rollback()
        return api_response(False, str(exc), error_code='VALIDATION_ERROR', status_code=400)


@partners_bp.route('/suppliers', methods=['GET'])
@require_auth
def get_suppliers():
    return api_response(True, "Suppliers retrieved.", data=[s.to_dict() for s in Supplier.query.order_by(Supplier.name).all()])


@partners_bp.route('/suppliers', methods=['POST'])
@role_required(['admin'])
def create_supplier():
    payload = request.get_json(silent=True) or {}
    try:
        name = _text(payload, 'name', True, 150)
        email = _text(payload, 'email', max_length=120)
        if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            raise ValueError("email must be a valid email address.")
        supplier = Supplier(name=name, email=email, contact=_text(payload, 'contact', max_length=50),
                            address=_text(payload, 'address', max_length=255))
        db.session.add(supplier)
        db.session.flush()
        _audit('CREATE_SUPPLIER', 'Supplier', supplier.id, f"Created supplier {supplier.name}.")
        db.session.commit()
        return api_response(True, "Supplier created.", data=supplier.to_dict(), status_code=201)
    except ValueError as exc:
        db.session.rollback()
        return api_response(False, str(exc), error_code='VALIDATION_ERROR', status_code=400)


@partners_bp.route('/suppliers/<int:pk>', methods=['GET', 'PUT', 'DELETE'])
@role_required(['admin'])
def supplier_detail(pk):
    supplier = db.session.get(Supplier, pk)
    if not supplier:
        return api_response(False, "Supplier not found.", error_code='NOT_FOUND', status_code=404)
    if request.method == 'GET':
        return api_response(True, "Supplier retrieved.", data=supplier.to_dict())
    if request.method == 'DELETE':
        if supplier.batches.count():
            return api_response(False, "Supplier has batch history and cannot be deleted.", error_code='RECORD_IN_USE', status_code=409)
        db.session.delete(supplier)
        _audit('DELETE_SUPPLIER', 'Supplier', pk, f"Deleted supplier {supplier.name}.")
        db.session.commit()
        return api_response(True, "Supplier deleted.")
    payload = request.get_json(silent=True) or {}
    try:
        if 'name' in payload: supplier.name = _text(payload, 'name', True, 150)
        if 'contact' in payload: supplier.contact = _text(payload, 'contact', max_length=50)
        if 'address' in payload: supplier.address = _text(payload, 'address', max_length=255)
        if 'email' in payload:
            email = _text(payload, 'email', max_length=120)
            if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
                raise ValueError("email must be a valid email address.")
            supplier.email = email
        _audit('UPDATE_SUPPLIER', 'Supplier', pk, f"Updated supplier {supplier.name}.")
        db.session.commit()
        return api_response(True, "Supplier updated.", data=supplier.to_dict())
    except ValueError as exc:
        db.session.rollback()
        return api_response(False, str(exc), error_code='VALIDATION_ERROR', status_code=400)
