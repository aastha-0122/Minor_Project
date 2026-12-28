from datetime import datetime, timedelta
import hashlib
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, User, Alert, PasswordResetToken, NotificationHistory, NotificationPreference
from services.email_service import EmailService


@pytest.fixture
def notification_client():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        pharmacy = Pharmacy(name='Mail Branch', city='Pune', pincode='411001')
        user = User(name='Mail User', email='mail@example.org', role='pharmacist')
        user.set_password('old-password')
        db.session.add_all([pharmacy, user])
        db.session.flush()
        user.pharmacy_id = pharmacy.id
        db.session.commit()
        yield app.test_client(), user.id, pharmacy.id
        db.session.remove()
        db.drop_all()


def test_forgot_password_response_does_not_enumerate_and_reset_is_one_time(notification_client, monkeypatch):
    client, user_id, _ = notification_client
    captured = {}
    monkeypatch.setattr(EmailService, 'send_password_reset', lambda user, token: captured.update(token=token))
    known = client.post('/api/auth/forgot-password', json={'email':'mail@example.org'})
    unknown = client.post('/api/auth/forgot-password', json={'email':'unknown@example.org'})
    assert known.status_code == unknown.status_code == 200
    assert known.get_json()['message'] == unknown.get_json()['message']
    token = captured['token']
    changed = client.post('/api/auth/reset-password', json={'token':token,'password':'new-password-123'})
    assert changed.status_code == 200
    reused = client.post('/api/auth/reset-password', json={'token':token,'password':'another-password'})
    assert reused.status_code == 400
    with client.application.app_context():
        assert db.session.get(User, user_id).check_password('new-password-123')


def test_expired_reset_token_is_rejected(notification_client):
    client, user_id, _ = notification_client
    with client.application.app_context():
        token = PasswordResetToken(user_id=user_id, token_hash=hashlib.sha256(b'raw-token').hexdigest(), expires_at=datetime.utcnow()-timedelta(minutes=1))
        db.session.add(token); db.session.commit()
    response = client.post('/api/auth/reset-password', json={'token':'raw-token','password':'new-password-123'})
    assert response.status_code == 400


def test_notification_preferences_and_delivery_deduplicate(notification_client, monkeypatch):
    client, user_id, pharmacy_id = notification_client
    login = client.post('/api/auth/login', json={'email':'mail@example.org','password':'old-password'})
    assert login.status_code == 200
    saved = client.put('/api/notifications/preferences', json={'emailAlerts':False,'stockAlerts':True,'dailyDigest':False})
    assert saved.status_code == 200
    with client.application.app_context():
        db.session.add(Alert(pharmacy_id=pharmacy_id, alert_type='LOW_STOCK', message='Low supply.', is_read=False))
        db.session.commit()
    monkeypatch.setattr(EmailService, 'send', lambda *args: None)
    sent = EmailService.dispatch_inventory_notifications(client.application)
    assert sent == 1  # one stock alert; the daily digest is disabled
    second = EmailService.dispatch_inventory_notifications(client.application)
    assert second == 0
    with client.application.app_context():
        assert NotificationHistory.query.filter_by(user_id=user_id, status='SENT').count() == 1
        assert NotificationPreference.query.filter_by(user_id=user_id).one().daily_digest is False
