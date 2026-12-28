from datetime import datetime
from extensions import db


class TransferRequest(db.Model):
    __tablename__ = 'transfer_requests'
    id = db.Column(db.Integer, primary_key=True)
    source_pharmacy_id = db.Column(db.Integer, db.ForeignKey('pharmacies.id', ondelete='RESTRICT'), nullable=False, index=True)
    destination_pharmacy_id = db.Column(db.Integer, db.ForeignKey('pharmacies.id', ondelete='RESTRICT'), nullable=False, index=True)
    requested_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    rejected_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    request_key = db.Column(db.String(80), nullable=False, unique=True, index=True)
    status = db.Column(db.String(20), nullable=False, default='Requested', index=True)
    request_note = db.Column(db.Text, nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    requested_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    in_transit_at = db.Column(db.DateTime, nullable=True)
    received_at = db.Column(db.DateTime, nullable=True)
    source_pharmacy = db.relationship('Pharmacy', foreign_keys=[source_pharmacy_id])
    destination_pharmacy = db.relationship('Pharmacy', foreign_keys=[destination_pharmacy_id])
    requester = db.relationship('User', foreign_keys=[requested_by])
    approver = db.relationship('User', foreign_keys=[approved_by])
    lines = db.relationship('TransferLine', back_populates='transfer', cascade='all, delete-orphan', order_by='TransferLine.id')
    events = db.relationship('TransferEvent', back_populates='transfer', cascade='all, delete-orphan', order_by='TransferEvent.created_at')

    def to_dict(self):
        return {
            'id':self.id,'status':self.status,'request_key':self.request_key,
            'source_pharmacy_id':self.source_pharmacy_id,'source_pharmacy':self.source_pharmacy.name if self.source_pharmacy else '',
            'destination_pharmacy_id':self.destination_pharmacy_id,'destination_pharmacy':self.destination_pharmacy.name if self.destination_pharmacy else '',
            'requested_by':self.requested_by,'requested_by_name':self.requester.name if self.requester else 'System',
            'approved_by':self.approved_by,'request_note':self.request_note,'rejection_reason':self.rejection_reason,
            'requested_at':self.requested_at.isoformat() if self.requested_at else None,
            'approved_at':self.approved_at.isoformat() if self.approved_at else None,
            'in_transit_at':self.in_transit_at.isoformat() if self.in_transit_at else None,
            'received_at':self.received_at.isoformat() if self.received_at else None,
            'lines':[line.to_dict() for line in self.lines], 'history':[event.to_dict() for event in self.events]
        }


class TransferLine(db.Model):
    __tablename__ = 'transfer_lines'
    id = db.Column(db.Integer, primary_key=True)
    transfer_id = db.Column(db.Integer, db.ForeignKey('transfer_requests.id', ondelete='CASCADE'), nullable=False, index=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id', ondelete='RESTRICT'), nullable=False)
    requested_quantity = db.Column(db.Integer, nullable=False)
    received_quantity = db.Column(db.Integer, nullable=False, default=0)
    transfer = db.relationship('TransferRequest', back_populates='lines')
    medicine = db.relationship('Medicine')
    allocations = db.relationship('TransferAllocation', back_populates='line', cascade='all, delete-orphan')

    def to_dict(self):
        return {'id':self.id,'medicine_id':self.medicine_id,'medicine_name':self.medicine.name if self.medicine else '',
                'requested_quantity':self.requested_quantity,'received_quantity':self.received_quantity,
                'allocations':[allocation.to_dict() for allocation in self.allocations]}


class TransferAllocation(db.Model):
    __tablename__ = 'transfer_allocations'
    id = db.Column(db.Integer, primary_key=True)
    line_id = db.Column(db.Integer, db.ForeignKey('transfer_lines.id', ondelete='CASCADE'), nullable=False, index=True)
    source_batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='RESTRICT'), nullable=False)
    destination_batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='SET NULL'), nullable=True)
    batch_number = db.Column(db.String(100), nullable=False)
    manufacturing_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey('suppliers.id', ondelete='SET NULL'), nullable=True)
    purchase_price = db.Column(db.Float, nullable=False, default=0)
    quantity = db.Column(db.Integer, nullable=False)
    line = db.relationship('TransferLine', back_populates='allocations')
    source_batch = db.relationship('Batch', foreign_keys=[source_batch_id])
    destination_batch = db.relationship('Batch', foreign_keys=[destination_batch_id])

    def to_dict(self):
        return {'id':self.id,'source_batch_id':self.source_batch_id,'destination_batch_id':self.destination_batch_id,
                'batch_number':self.batch_number,'manufacturing_date':self.manufacturing_date.isoformat(),
                'expiry_date':self.expiry_date.isoformat(),'supplier_id':self.supplier_id,
                'purchase_price':float(self.purchase_price),'quantity':self.quantity}


class TransferEvent(db.Model):
    __tablename__ = 'transfer_events'
    id = db.Column(db.Integer, primary_key=True)
    transfer_id = db.Column(db.Integer, db.ForeignKey('transfer_requests.id', ondelete='CASCADE'), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    transfer = db.relationship('TransferRequest', back_populates='events')
    user = db.relationship('User')

    def to_dict(self):
        return {'status':self.status,'user_name':self.user.name if self.user else 'System',
                'details':self.details,'created_at':self.created_at.isoformat() if self.created_at else None}
