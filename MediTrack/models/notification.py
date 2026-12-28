from datetime import datetime
from extensions import db


class NotificationPreference(db.Model):
    __tablename__ = 'notification_preferences'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True, index=True)
    email_expiry = db.Column(db.Boolean, nullable=False, default=True)
    email_stock = db.Column(db.Boolean, nullable=False, default=True)
    daily_digest = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = db.relationship('User')

    def to_dict(self):
        return {'emailAlerts': self.email_expiry, 'stockAlerts': self.email_stock,
                'dailyDigest': self.daily_digest, 'updated_at': self.updated_at.isoformat() if self.updated_at else None}


class NotificationHistory(db.Model):
    __tablename__ = 'notification_history'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    alert_id = db.Column(db.Integer, db.ForeignKey('alerts.id', ondelete='SET NULL'), nullable=True, index=True)
    event_key = db.Column(db.String(160), nullable=True, unique=True, index=True)
    notification_type = db.Column(db.String(32), nullable=False)
    recipient = db.Column(db.String(160), nullable=True)
    subject = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(16), nullable=False)
    detail = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    user = db.relationship('User')
    alert = db.relationship('Alert')

    def to_dict(self):
        return {'id':self.id,'type':self.notification_type,'subject':self.subject,
                'status':self.status,'detail':self.detail,'created_at':self.created_at.isoformat() if self.created_at else None}


class PasswordResetToken(db.Model):
    __tablename__ = 'password_reset_tokens'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user = db.relationship('User')
