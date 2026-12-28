"""
MediTrack - Batch Management Routes
Handles batch registration, expiry monitoring, and deletion protection against historical transactions.
"""

from datetime import datetime, date
from flask import Blueprint, request
from extensions import db
from models.batch import Batch
from models.medicine import Medicine
from models.pharmacy import Pharmacy
from models.supplier import Supplier
from models.audit_log import AuditLog
from models.batch_status_history import BatchStatusHistory
from services.inventory_service import InventoryService
from routes.auth import api_response, role_required
from flask_login import current_user
import base64
from io import BytesIO

batches_bp = Blueprint('batches', __name__, url_prefix='/api/batches')

def _parse_batch_id(id_val):
    if isinstance(id_val, str) and id_val.upper().startswith('BAT-'):
        try:
            return int(id_val.split('-')[1])
        except (IndexError, ValueError):
            return None
    try:
        return int(id_val)
    except ValueError:
        return None

def _parse_med_id(id_val):
    if isinstance(id_val, str) and id_val.upper().startswith('MED-'):
        try:
            return int(id_val.split('-')[1])
        except (IndexError, ValueError):
            return None
    try:
        return int(id_val)
    except ValueError:
        return None


@batches_bp.route('', methods=['GET'])
def get_batches():
    """
    List batches with dynamic days-to-expiry calculation.
    Query params: pharmacy_id, medicine_id, status, search
    """
    pharmacy_id = request.args.get('pharmacy_id', type=int)
    medicine_id = request.args.get('medicine_id')
    status_filter = request.args.get('status', '').strip()
    search = request.args.get('q', '').strip()

    query = Batch.query

    if pharmacy_id:
        query = query.filter_by(pharmacy_id=pharmacy_id)

    if medicine_id:
        pk = _parse_med_id(medicine_id)
        if pk:
            query = query.filter_by(medicine_id=pk)

    if search:
        search_fmt = f"%{search}%"
        query = query.filter(Batch.batch_number.ilike(search_fmt))

    batches = query.order_by(Batch.expiry_date.asc()).all()
    results = [b.to_dict() for b in batches]

    if status_filter and status_filter != 'All':
        results = [r for r in results if r['expiry_status'].lower() == status_filter.lower()]

    return api_response(True, "Batches retrieved successfully.", data=results)


@batches_bp.route('/<batch_id>', methods=['GET'])
def get_batch(batch_id):
    """Retrieve specific batch record"""
    pk = _parse_batch_id(batch_id)
    if not pk:
        return api_response(False, "Invalid batch ID.", error_code="INVALID_ID", status_code=400)

    batch = db.session.get(Batch, pk)
    if not batch:
        return api_response(False, "Batch not found.", error_code="NOT_FOUND", status_code=404)

    return api_response(True, "Batch details retrieved.", data=batch.to_dict())


@batches_bp.route('/<batch_id>/status', methods=['PATCH'])
@role_required(['pharmacist', 'staff'])
def change_batch_status(batch_id):
    pk = _parse_batch_id(batch_id)
    if not pk:
        return api_response(False, 'Invalid batch ID.', error_code='INVALID_ID', status_code=400)
    payload = request.get_json(silent=True) or {}
    status = str(payload.get('status', '')).strip().title()
    try:
        batch = InventoryService.transition_batch_status(pk, status, payload.get('reason'), current_user.id)
        return api_response(True, f'Batch status changed to {status}.', data=batch.to_dict())
    except ValueError as exc:
        code = 'NOT_FOUND' if str(exc) == 'Batch not found.' else 'INVALID_STATUS_TRANSITION'
        return api_response(False, str(exc), error_code=code, status_code=404 if code == 'NOT_FOUND' else 400)


@batches_bp.route('/<batch_id>/status-history', methods=['GET'])
@role_required(['pharmacist', 'staff'])
def get_batch_status_history(batch_id):
    pk = _parse_batch_id(batch_id)
    if not pk:
        return api_response(False, 'Invalid batch ID.', error_code='INVALID_ID', status_code=400)
    batch = db.session.get(Batch, pk)
    if not batch:
        return api_response(False, 'Batch not found.', error_code='NOT_FOUND', status_code=404)
    history = BatchStatusHistory.query.filter_by(batch_id=pk).order_by(BatchStatusHistory.created_at.desc()).all()
    return api_response(True, 'Batch status history retrieved.', data=[item.to_dict() for item in history])


@batches_bp.route('/identify', methods=['POST'])
@role_required(['pharmacist', 'staff'])
def identify_batch():
    """Resolve a scanned opaque QR payload or a printed batch number."""
    payload = request.get_json(silent=True) or {}
    code = str(payload.get('code', '')).strip()
    if not code:
        return api_response(False, 'Scan or enter a batch code.', error_code='VALIDATION_ERROR', status_code=400)
    if code.upper().startswith('MEDITRACK:'):
        code = code.split(':', 1)[1].strip()
        batch = Batch.query.filter_by(qr_token=code).first()
    else:
        batch = Batch.query.filter(db.func.upper(Batch.batch_number) == code.upper()).first()
    if not batch:
        return api_response(False, 'No batch matches this code.', error_code='NOT_FOUND', status_code=404)
    return api_response(True, 'Batch identified.', data={
        'id': f'BAT-{batch.id}', 'batch_id': batch.id, 'batch_number': batch.batch_number,
        'medicine_id': f'MED-{batch.medicine_id}', 'medicine_name': batch.medicine.name,
        'pharmacy_id': batch.pharmacy_id, 'pharmacy_name': batch.pharmacy.name,
        'supplier_id': batch.supplier_id, 'manufacturing_date': batch.manufacturing_date.isoformat(),
        'expiry_date': batch.expiry_date.isoformat(), 'quantity': batch.quantity,
        'lifecycle_status': batch.lifecycle_status
    })


@batches_bp.route('/<batch_id>/label', methods=['GET'])
@role_required(['pharmacist', 'staff'])
def get_batch_label(batch_id):
    pk = _parse_batch_id(batch_id)
    batch = db.session.get(Batch, pk) if pk else None
    if not batch:
        return api_response(False, 'Batch not found.', error_code='NOT_FOUND', status_code=404)
    try:
        import qrcode
        image = qrcode.make(f'MEDITRACK:{batch.qr_token}')
        buffer = BytesIO()
        image.save(buffer, format='PNG')
    except ImportError:
        return api_response(False, 'QR label generation requires the qrcode package. Install project requirements.', error_code='DEPENDENCY_MISSING', status_code=503)
    return api_response(True, 'QR label generated.', data={
        'image': 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii'),
        'batch_number': batch.batch_number, 'medicine_name': batch.medicine.name,
        'expiry_date': batch.expiry_date.isoformat()
    })


@batches_bp.route('', methods=['POST'])
def create_batch():
    """
    Register a new batch and automatically log inward stock receipt transaction.
    Body: {
      "medicineId": 1 or "MED-1",
      "batchNumber": "AMX-2026-X1",
      "pharmacyId": 1,
      "mfgDate": "2025-01-01",
      "expiryDate": "2027-01-01",
      "quantity": 150,
      "purchasePrice": 12.50,
      "supplier": "Apollo Wholesale"
    }
    """
    payload = request.get_json(silent=True) or {}
    
    med_id_raw = payload.get('medicineId') or payload.get('medicine_id')
    med_pk = _parse_med_id(med_id_raw)
    batch_num = (payload.get('batchNumber') or payload.get('batch_number') or '').strip().upper()
    expiry_str = payload.get('expiryDate') or payload.get('expiry_date')

    if not med_pk:
        return api_response(False, "Valid medicine selection is required.", error_code="VALIDATION_ERROR", status_code=400)
    if not batch_num:
        return api_response(False, "Batch number is required.", error_code="VALIDATION_ERROR", status_code=400)
    if not expiry_str:
        return api_response(False, "Expiry date is mandatory.", error_code="VALIDATION_ERROR", status_code=400)

    # Resolve pharmacy from the database; require explicit branch selection.
    pharmacy_id = payload.get('pharmacyId') or payload.get('pharmacy_id')
    try:
        pharmacy_id = int(pharmacy_id)
    except (TypeError, ValueError):
        return api_response(False, "A valid pharmacy selection is required.", error_code="VALIDATION_ERROR", status_code=400)
    pharmacy = db.session.get(Pharmacy, pharmacy_id)
    if not pharmacy or not pharmacy.is_active:
        return api_response(False, "Selected pharmacy is unavailable.", error_code="INVALID_PHARMACY", status_code=400)

    try:
        qty = int(payload.get('quantity', 0))
        price = float(payload.get('purchasePrice', payload.get('purchase_price', 0.0)))
        exp_date = datetime.strptime(expiry_str, '%Y-%m-%d').date()
    except (ValueError, TypeError) as e:
        return api_response(False, f"Data format error: {str(e)}", error_code="VALIDATION_ERROR", status_code=400)

    mfg_str = payload.get('mfgDate') or payload.get('manufacturing_date')
    mfg_date = datetime.strptime(mfg_str, '%Y-%m-%d').date() if mfg_str else date.today()

    # Supplier selection must reference the supplier directory.
    supplier_id = payload.get('supplierId') or payload.get('supplier_id')
    try:
        supplier_id = int(supplier_id) if supplier_id not in (None, '') else None
    except (TypeError, ValueError):
        return api_response(False, "Select a supplier from the supplier directory.", error_code="INVALID_SUPPLIER", status_code=400)
    if supplier_id and not db.session.get(Supplier, supplier_id):
        return api_response(False, "Selected supplier does not exist.", error_code="INVALID_SUPPLIER", status_code=400)

    try:
        batch, txn = InventoryService.receive_stock(
            pharmacy_id=pharmacy_id,
            medicine_id=med_pk,
            batch_number=batch_num,
            quantity=qty,
            user_id=None,
            supplier_id=supplier_id,
            mfg_date=mfg_date,
            expiry_date=exp_date,
            purchase_price=price,
            remarks=f"Initial registration for Batch {batch_num}"
        )
    except ValueError as val_err:
        return api_response(False, str(val_err), error_code="BUSINESS_RULE_VIOLATION", status_code=400)

    return api_response(True, f"Batch {batch.batch_number} registered successfully.", data=batch.to_dict(), status_code=201)


@batches_bp.route('/<batch_id>', methods=['PUT'])
def update_batch(batch_id):
    """Update batch parameters (purchase price, expiry date, notes)"""
    pk = _parse_batch_id(batch_id)
    if not pk:
        return api_response(False, "Invalid batch ID.", error_code="INVALID_ID", status_code=400)

    batch = db.session.get(Batch, pk)
    if not batch:
        return api_response(False, "Batch not found.", error_code="NOT_FOUND", status_code=404)

    payload = request.get_json(silent=True) or {}
    
    if 'purchasePrice' in payload or 'purchase_price' in payload:
        try:
            batch.purchase_price = float(payload.get('purchasePrice') or payload.get('purchase_price'))
        except (ValueError, TypeError):
            pass

    if 'expiryDate' in payload or 'expiry_date' in payload:
        try:
            exp_str = payload.get('expiryDate') or payload.get('expiry_date')
            batch.expiry_date = datetime.strptime(exp_str, '%Y-%m-%d').date()
        except ValueError:
            pass

    if 'pharmacyId' in payload or 'pharmacy_id' in payload:
        try:
            pharmacy_id = int(payload.get('pharmacyId') or payload.get('pharmacy_id'))
        except (TypeError, ValueError):
            return api_response(False, "Invalid pharmacy selection.", error_code="VALIDATION_ERROR", status_code=400)
        pharmacy = db.session.get(Pharmacy, pharmacy_id)
        if not pharmacy or not pharmacy.is_active:
            return api_response(False, "Selected pharmacy is unavailable.", error_code="INVALID_PHARMACY", status_code=400)
        batch.pharmacy_id = pharmacy_id
    if 'supplierId' in payload or 'supplier_id' in payload:
        value = payload.get('supplierId') or payload.get('supplier_id')
        try:
            supplier_id = int(value) if value not in (None, '') else None
        except (TypeError, ValueError):
            return api_response(False, "Invalid supplier selection.", error_code="INVALID_SUPPLIER", status_code=400)
        if supplier_id and not db.session.get(Supplier, supplier_id):
            return api_response(False, "Selected supplier does not exist.", error_code="INVALID_SUPPLIER", status_code=400)
        batch.supplier_id = supplier_id

    if 'batchNumber' in payload or 'batch_number' in payload:
        batch.batch_number = (payload.get('batchNumber') or payload.get('batch_number')).strip().upper()

    batch.updated_at = datetime.utcnow()
    db.session.commit()

    return api_response(True, f"Batch {batch.batch_number} updated successfully.", data=batch.to_dict())


@batches_bp.route('/<batch_id>', methods=['DELETE'])
def delete_batch(batch_id):
    """
    Delete batch guard:
    Do not allow deletion of a batch that has historical transactions unless an
    administrator performs an appropriate archival operation (?archive=true).
    """
    pk = _parse_batch_id(batch_id)
    if not pk:
        return api_response(False, "Invalid batch ID.", error_code="INVALID_ID", status_code=400)

    batch = db.session.get(Batch, pk)
    if not batch:
        return api_response(False, "Batch not found.", error_code="NOT_FOUND", status_code=404)

    txn_count = batch.stock_transactions.count()
    status_history_count = batch.status_history.count()
    is_archive = request.args.get('archive', '').lower() == 'true'

    if (txn_count > 0 or status_history_count > 0) and not is_archive:
        return api_response(
            False,
            f"Cannot delete Batch {batch.batch_number}: It has {txn_count} stock transaction(s) and {status_history_count} status history record(s). Historical batches must be archived.",
            error_code="HISTORICAL_TRANSACTIONS_EXIST",
            status_code=400
        )

    batch_num = batch.batch_number
    db.session.delete(batch)
    db.session.commit()

    db.session.add(AuditLog(
        action="ARCHIVE_BATCH" if is_archive else "DELETE_BATCH",
        entity_type="Batch",
        entity_id=str(pk),
        details=f"Batch {batch_num} removed by operator (Archival: {is_archive})"
    ))
    db.session.commit()

    return api_response(True, f"Batch {batch_num} {'archived' if is_archive else 'deleted'} successfully.")
