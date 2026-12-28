from datetime import datetime
from extensions import db


class BatchStatusHistory(db.Model):
    __tablename__ = 'batch_status_history'

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='RESTRICT'), nullable=False, index=True)
    previous_status = db.Column(db.String(20), nullable=False)
    new_status = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    quantity_at_action = db.Column(db.Integer, nullable=False)
    unit_value = db.Column(db.Float, nullable=False, default=0)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    batch = db.relationship('Batch', back_populates='status_history')
    user = db.relationship('User')

    def to_dict(self):
        return {
            'id': self.id, 'batch_id': self.batch_id,
            'previous_status': self.previous_status, 'new_status': self.new_status,
            'reason': self.reason, 'quantity_at_action': self.quantity_at_action,
            'unit_value': float(self.unit_value or 0), 'user_id': self.user_id,
            'user_name': self.user.name if self.user else 'System',
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }
