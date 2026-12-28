from flask import Blueprint, request
from datetime import date
from flask_login import current_user
from extensions import db
from models import Batch, RescueRecommendation, TransferRequest, AuditLog
from services.rescue_service import ExpiryRescueService
from services.transfer_service import TransferService
from routes.auth import api_response, role_required

rescue_bp = Blueprint('rescue', __name__, url_prefix='/api/rescue')


@rescue_bp.route('', methods=['GET'])
@role_required(['pharmacist', 'admin'])
def rescue_dashboard():
    pharmacy_id=request.args.get('pharmacy_id',type=int)
    if not current_user.is_admin:
        if pharmacy_id and pharmacy_id != current_user.pharmacy_id:
            return api_response(False,'You can only view rescue results for your assigned pharmacy.',error_code='FORBIDDEN',status_code=403)
        pharmacy_id=current_user.pharmacy_id
    return api_response(True,'Expiry rescue analysis complete.',data=ExpiryRescueService.analyze(pharmacy_id,persist=True))


@rescue_bp.route('/recommendations/<int:recommendation_id>/transfer', methods=['POST'])
@role_required(['pharmacist', 'admin'])
def create_rescue_transfer(recommendation_id):
    recommendation=db.session.get(RescueRecommendation,recommendation_id)
    if not recommendation:
        return api_response(False,'Rescue recommendation not found.',error_code='NOT_FOUND',status_code=404)
    if not current_user.is_admin and current_user.pharmacy_id != recommendation.source_pharmacy_id:
        return api_response(False,'Only the source pharmacy can create this transfer request.',error_code='FORBIDDEN',status_code=403)
    if recommendation.status == 'TransferRequested' and recommendation.transfer_id:
        transfer=db.session.get(TransferRequest,recommendation.transfer_id)
        return api_response(True,'A transfer request already exists for this recommendation.',data=transfer.to_dict() if transfer else None)
    if recommendation.status != 'Suggested':
        return api_response(False,f'Recommendation is {recommendation.status} and cannot create another transfer.',error_code='INVALID_RECOMMENDATION_STATE',status_code=409)
    batch=recommendation.batch
    if not batch or batch.lifecycle_status != 'Active' or batch.expiry_date <= date.today() or batch.quantity <= 0:
        return api_response(False,'The recommended source batch is no longer eligible.',error_code='BATCH_INELIGIBLE',status_code=409)
    quantity=min(recommendation.recommended_quantity,batch.quantity)
    try:
        transfer=TransferService.create_request(
            source_pharmacy_id=recommendation.source_pharmacy_id,
            destination_pharmacy_id=recommendation.destination_pharmacy_id,
            lines=[{'medicine_id':batch.medicine_id,'quantity':quantity}],
            user_id=current_user.id,note=f'Expiry Rescue recommendation #{recommendation.id}: {recommendation.explanation}',
            request_key=f'rescue-{recommendation.id}'
        )
        recommendation.transfer_id=transfer.id
        recommendation.status='TransferRequested'
        db.session.add(AuditLog(user_id=current_user.id,action='RESCUE_TRANSFER_REQUESTED',entity_type='RescueRecommendation',
                                entity_id=str(recommendation.id),details=f'Created transfer request TR-{transfer.id}.'))
        db.session.commit()
        return api_response(True,'Transfer request created from the rescue recommendation.',data=transfer.to_dict(),status_code=201)
    except ValueError as exc:
        db.session.rollback()
        return api_response(False,str(exc),error_code='TRANSFER_RULE_VIOLATION',status_code=400)
