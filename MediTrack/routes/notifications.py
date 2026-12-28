from flask import Blueprint, request
from flask_login import current_user
from extensions import db
from models.notification import NotificationPreference, NotificationHistory
from routes.auth import api_response, role_required

notifications_bp = Blueprint('notifications', __name__, url_prefix='/api/notifications')


@notifications_bp.route('/preferences', methods=['GET', 'PUT'])
@role_required(['admin', 'pharmacist', 'staff'])
def notification_preferences():
    preference = NotificationPreference.query.filter_by(user_id=current_user.id).first()
    if request.method == 'GET':
        return api_response(True, 'Notification preferences retrieved.', data=(preference.to_dict() if preference else {
            'emailAlerts': True, 'stockAlerts': True, 'dailyDigest': True
        }))
    payload = request.get_json(silent=True) or {}
    fields = {'emailAlerts':'email_expiry', 'stockAlerts':'email_stock', 'dailyDigest':'daily_digest'}
    if not any(key in payload for key in fields):
        return api_response(False, 'Provide at least one notification preference.', error_code='VALIDATION_ERROR', status_code=400)
    if preference is None:
        preference = NotificationPreference(user_id=current_user.id)
        db.session.add(preference)
    for incoming, attribute in fields.items():
        if incoming in payload:
            if not isinstance(payload[incoming], bool):
                return api_response(False, f'{incoming} must be true or false.', error_code='VALIDATION_ERROR', status_code=400)
            setattr(preference, attribute, payload[incoming])
    db.session.commit()
    return api_response(True, 'Notification preferences saved.', data=preference.to_dict())


@notifications_bp.route('/history', methods=['GET'])
@role_required(['admin', 'pharmacist', 'staff'])
def notification_history():
    page = max(request.args.get('page', 1, type=int), 1)
    pagination = NotificationHistory.query.filter_by(user_id=current_user.id).order_by(
        NotificationHistory.created_at.desc()
    ).paginate(page=page, per_page=50, error_out=False)
    return api_response(True, 'Notification delivery history retrieved.', data={
        'items':[item.to_dict() for item in pagination.items],
        'page':pagination.page, 'pages':pagination.pages, 'total':pagination.total
    })
