from datetime import datetime
from extensions import db


class RescueRecommendation(db.Model):
    __tablename__ = 'rescue_recommendations'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='RESTRICT'), nullable=False, index=True)
    source_pharmacy_id = db.Column(db.Integer, db.ForeignKey('pharmacies.id', ondelete='RESTRICT'), nullable=False, index=True)
    destination_pharmacy_id = db.Column(db.Integer, db.ForeignKey('pharmacies.id', ondelete='RESTRICT'), nullable=False, index=True)
    recommended_quantity = db.Column(db.Integer, nullable=False)
    risk_score = db.Column(db.Integer, nullable=False)
    estimated_waste_units = db.Column(db.Integer, nullable=False)
    estimated_waste_value = db.Column(db.Float, nullable=False, default=0)
    distance_km = db.Column(db.Float, nullable=True)
    explanation = db.Column(db.Text, nullable=False)
    confidence = db.Column(db.String(16), nullable=False, default='low')
    status = db.Column(db.String(24), nullable=False, default='Suggested', index=True)
    transfer_id = db.Column(db.Integer, db.ForeignKey('transfer_requests.id', ondelete='SET NULL'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    batch = db.relationship('Batch')
    source_pharmacy = db.relationship('Pharmacy', foreign_keys=[source_pharmacy_id])
    destination_pharmacy = db.relationship('Pharmacy', foreign_keys=[destination_pharmacy_id])
    transfer = db.relationship('TransferRequest')

    def to_dict(self):
        batch = self.batch
        return {
            'id':self.id,'batch_id':self.batch_id,'batch_number':batch.batch_number if batch else '',
            'medicine_id':batch.medicine_id if batch else None,'medicine_name':batch.medicine.name if batch and batch.medicine else '',
            'expiry_date':batch.expiry_date.isoformat() if batch and batch.expiry_date else None,
            'days_remaining':batch.days_remaining if batch else None,'batch_quantity':batch.quantity if batch else 0,
            'source_pharmacy_id':self.source_pharmacy_id,'source_pharmacy':self.source_pharmacy.name if self.source_pharmacy else '',
            'destination_pharmacy_id':self.destination_pharmacy_id,'destination_pharmacy':self.destination_pharmacy.name if self.destination_pharmacy else '',
            'destination_city':self.destination_pharmacy.city if self.destination_pharmacy else '',
            'destination_latitude':self.destination_pharmacy.latitude if self.destination_pharmacy else None,
            'destination_longitude':self.destination_pharmacy.longitude if self.destination_pharmacy else None,
            'recommended_quantity':self.recommended_quantity,'risk_score':self.risk_score,
            'estimated_waste_units':self.estimated_waste_units,'estimated_waste_value':float(self.estimated_waste_value or 0),
            'distance_km':self.distance_km,'explanation':self.explanation,'confidence':self.confidence,
            'status':self.status,'transfer_id':self.transfer_id,'created_at':self.created_at.isoformat() if self.created_at else None
        }
