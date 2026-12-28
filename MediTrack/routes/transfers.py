from flask import Blueprint, request
from flask_login import current_user
from models import TransferRequest
from services.transfer_service import TransferService
from routes.auth import api_response, role_required

transfers_bp = Blueprint('transfers', __name__, url_prefix='/api/transfers')


def _can_view(transfer):
    return current_user.is_admin or current_user.pharmacy_id in (transfer.source_pharmacy_id, transfer.destination_pharmacy_id)


@transfers_bp.route('', methods=['GET', 'POST'])
@role_required(['pharmacist', 'staff'])
def transfers():
    if request.method == 'GET':
        query = TransferRequest.query
        if not current_user.is_admin:
            query = query.filter((TransferRequest.source_pharmacy_id == current_user.pharmacy_id) |
                                 (TransferRequest.destination_pharmacy_id == current_user.pharmacy_id))
        rows = query.order_by(TransferRequest.requested_at.desc()).limit(200).all()
        return api_response(True, 'Transfers retrieved.', data=[row.to_dict() for row in rows])
    payload = request.get_json(silent=True) or {}
    destination_id = payload.get('destinationPharmacyId') or current_user.pharmacy_id
    try: destination_id = int(destination_id) if destination_id is not None else None
    except (TypeError, ValueError): return api_response(False, 'Invalid destination pharmacy.', error_code='VALIDATION_ERROR', status_code=400)
    if not current_user.is_admin and destination_id != current_user.pharmacy_id:
        return api_response(False, 'A branch user can only request stock for their assigned pharmacy.', error_code='FORBIDDEN', status_code=403)
    try:
        transfer = TransferService.create_request(
            source_pharmacy_id=payload.get('sourcePharmacyId'), destination_pharmacy_id=destination_id,
            lines=payload.get('lines') or [], user_id=current_user.id, note=payload.get('note'),
            request_key=request.headers.get('Idempotency-Key') or payload.get('requestKey')
        )
        return api_response(True, 'Transfer request submitted.', data=transfer.to_dict(), status_code=201)
    except ValueError as exc:
        return api_response(False, str(exc), error_code='VALIDATION_ERROR', status_code=400)


@transfers_bp.route('/<int:transfer_id>', methods=['GET'])
@role_required(['pharmacist', 'staff'])
def get_transfer(transfer_id):
    transfer = TransferRequest.query.get(transfer_id)
    if not transfer:
        return api_response(False, 'Transfer not found.', error_code='NOT_FOUND', status_code=404)
    if not _can_view(transfer):
        return api_response(False, 'You are not assigned to either branch in this transfer.', error_code='FORBIDDEN', status_code=403)
    return api_response(True, 'Transfer retrieved.', data=transfer.to_dict())


def _sender_check(transfer):
    return current_user.is_admin or current_user.pharmacy_id == transfer.source_pharmacy_id


def _receiver_check(transfer):
    return current_user.is_admin or current_user.pharmacy_id == transfer.destination_pharmacy_id


@transfers_bp.route('/<int:transfer_id>/approve', methods=['POST'])
@role_required(['pharmacist'])
def approve_transfer(transfer_id):
    transfer = TransferRequest.query.get(transfer_id)
    if not transfer: return api_response(False, 'Transfer not found.', error_code='NOT_FOUND', status_code=404)
    if not _sender_check(transfer): return api_response(False, 'Only the sending pharmacy can approve this request.', error_code='FORBIDDEN', status_code=403)
    try: return api_response(True, 'Transfer approved and stock allocated by FEFO.', data=TransferService.approve(transfer_id, current_user.id).to_dict())
    except ValueError as exc: return api_response(False, str(exc), error_code='TRANSFER_RULE_VIOLATION', status_code=400)


@transfers_bp.route('/<int:transfer_id>/reject', methods=['POST'])
@role_required(['pharmacist'])
def reject_transfer(transfer_id):
    transfer = TransferRequest.query.get(transfer_id)
    if not transfer: return api_response(False, 'Transfer not found.', error_code='NOT_FOUND', status_code=404)
    if not _sender_check(transfer): return api_response(False, 'Only the sending pharmacy can reject this request.', error_code='FORBIDDEN', status_code=403)
    payload = request.get_json(silent=True) or {}
    try: return api_response(True, 'Transfer request rejected.', data=TransferService.reject(transfer_id, current_user.id, payload.get('reason')).to_dict())
    except ValueError as exc: return api_response(False, str(exc), error_code='TRANSFER_RULE_VIOLATION', status_code=400)


@transfers_bp.route('/<int:transfer_id>/dispatch', methods=['POST'])
@role_required(['pharmacist'])
def dispatch_transfer(transfer_id):
    transfer = TransferRequest.query.get(transfer_id)
    if not transfer: return api_response(False, 'Transfer not found.', error_code='NOT_FOUND', status_code=404)
    if not _sender_check(transfer): return api_response(False, 'Only the sending pharmacy can dispatch this transfer.', error_code='FORBIDDEN', status_code=403)
    try: return api_response(True, 'Transfer marked In Transit.', data=TransferService.dispatch(transfer_id, current_user.id).to_dict())
    except ValueError as exc: return api_response(False, str(exc), error_code='TRANSFER_RULE_VIOLATION', status_code=400)


@transfers_bp.route('/<int:transfer_id>/receive', methods=['POST'])
@role_required(['pharmacist'])
def receive_transfer(transfer_id):
    transfer = TransferRequest.query.get(transfer_id)
    if not transfer: return api_response(False, 'Transfer not found.', error_code='NOT_FOUND', status_code=404)
    if not _receiver_check(transfer): return api_response(False, 'Only the receiving pharmacy can confirm receipt.', error_code='FORBIDDEN', status_code=403)
    try: return api_response(True, 'Transfer receipt confirmed and destination stock posted.', data=TransferService.receive(transfer_id, current_user.id).to_dict())
    except ValueError as exc: return api_response(False, str(exc), error_code='TRANSFER_RULE_VIOLATION', status_code=400)
