"""SMTP delivery and scheduled inventory notification dispatch."""
from datetime import datetime, timedelta, date
from email.message import EmailMessage
import smtplib
import ssl
from flask import current_app
from extensions import db
from models import Alert, User, NotificationPreference, NotificationHistory


class EmailService:
    @staticmethod
    def send(recipient, subject, body):
        cfg = current_app.config
        username, password = cfg.get('MAIL_USERNAME'), cfg.get('MAIL_PASSWORD')
        if not username or not password:
            raise RuntimeError('SMTP username and password are not configured.')
        message = EmailMessage()
        message['Subject'] = subject
        message['From'] = cfg.get('MAIL_DEFAULT_SENDER') or username
        message['To'] = recipient
        message.set_content(body)
        context = ssl.create_default_context()
        with smtplib.SMTP(cfg['MAIL_SERVER'], cfg['MAIL_PORT'], timeout=20) as server:
            if cfg.get('MAIL_USE_TLS', True):
                server.starttls(context=context)
            server.login(username, password)
            server.send_message(message)

    @staticmethod
    def _preference(user):
        return NotificationPreference.query.filter_by(user_id=user.id).first()

    @classmethod
    def _deliver(cls, user, kind, subject, body, event_key, alert_id=None):
        record = NotificationHistory.query.filter_by(event_key=event_key).first()
        if record and record.status == 'SENT':
            return False
        if record:
            record.status = 'PENDING'
            record.detail = None
            record.created_at = datetime.utcnow()
        else:
            record = NotificationHistory(
                user_id=user.id, alert_id=alert_id, event_key=event_key,
                notification_type=kind, recipient=user.email, subject=subject,
                status='PENDING', created_at=datetime.utcnow()
            )
            db.session.add(record)
        db.session.flush()
        try:
            cls.send(user.email, subject, body)
            record.status = 'SENT'
            record.detail = 'SMTP server accepted the message.'
        except Exception as exc:
            record.status = 'FAILED'
            record.detail = str(exc)[:500]
        return record.status == 'SENT'

    @classmethod
    def dispatch_inventory_notifications(cls, app=None):
        def run():
            sent = 0
            alerts = Alert.query.filter_by(is_read=False).order_by(Alert.created_at.asc()).all()
            for alert in alerts:
                stock_alert = alert.alert_type in ('LOW_STOCK', 'OUT_OF_STOCK')
                kind = 'STOCK_ALERT' if stock_alert else 'EXPIRY_ALERT'
                subject = f'MediTrack {"stock" if stock_alert else "expiry"} alert: {alert.alert_type.replace("_", " ")}'
                recipients = User.query.filter_by(pharmacy_id=alert.pharmacy_id, is_active=True).all()
                for user in recipients:
                    pref = cls._preference(user)
                    enabled = (pref.email_stock if pref else True) if stock_alert else (pref.email_expiry if pref else True)
                    if enabled:
                        key = f'alert:{alert.id}:user:{user.id}'
                        sent += int(cls._deliver(user, kind, subject, alert.message, key, alert.id))

            today_key = date.today().isoformat()
            users = User.query.filter(User.is_active.is_(True), User.pharmacy_id.isnot(None)).all()
            for user in users:
                pref = cls._preference(user)
                if pref and not pref.daily_digest:
                    continue
                key = f'digest:{today_key}:user:{user.id}'
                if NotificationHistory.query.filter_by(event_key=key).first():
                    continue
                user_alerts = Alert.query.filter_by(pharmacy_id=user.pharmacy_id, is_read=False).all()
                if not user_alerts:
                    body = 'No active expiry or stock alerts were found for your pharmacy today.'
                else:
                    body = 'Daily MediTrack inventory digest\n\n' + '\n'.join(
                        f'- {a.alert_type.replace("_", " ")}: {a.message}' for a in user_alerts
                    )
                sent += int(cls._deliver(user, 'DAILY_DIGEST', 'MediTrack daily pharmacy digest', body, key))
            db.session.commit()
            return sent
        if app:
            with app.app_context():
                return run()
        return run()

    @classmethod
    def send_password_reset(cls, user, raw_token):
        base = current_app.config.get('FRONTEND_BASE_URL', '').rstrip('/')
        link = f'{base}/reset-password.html?token={raw_token}'
        subject = 'Reset your MediTrack password'
        body = f'Use this one-time link within {current_app.config["PASSWORD_RESET_TTL_MINUTES"]} minutes to reset your password:\n\n{link}\n\nIf you did not request this, you can ignore this message.'
        try:
            cls.send(user.email, subject, body)
            status, detail = 'SENT', 'SMTP server accepted the message.'
        except Exception as exc:
            status, detail = 'FAILED', str(exc)[:500]
        db.session.add(NotificationHistory(
            user_id=user.id, notification_type='PASSWORD_RESET', recipient=user.email,
            subject=subject, status=status, detail=detail, created_at=datetime.utcnow()
        ))
        db.session.commit()
