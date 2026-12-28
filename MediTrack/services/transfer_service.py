from datetime import datetime, date
import uuid
from extensions import db
from sqlalchemy.exc import IntegrityError
from models import (TransferRequest, TransferLine, TransferAllocation, Pharmacy, Medicine,
                    TransferEvent, RescueRecommendation, Batch, StockTransaction, AuditLog)


class TransferService:
    @staticmethod
    def create_request(source_pharmacy_id, destination_pharmacy_id, lines, user_id, note=None, request_key=None):
        if not source_pharmacy_id or not destination_pharmacy_id or int(source_pharmacy_id) == int(destination_pharmacy_id):
            raise ValueError('Choose two different pharmacy branches.')
        source = db.session.get(Pharmacy, int(source_pharmacy_id))
        destination = db.session.get(Pharmacy, int(destination_pharmacy_id))
        if not source or not destination or not source.is_active or not destination.is_active:
            raise ValueError('Both pharmacies must exist and be active.')
        if not lines:
            raise ValueError('Add at least one medicine to the transfer request.')
        seen = set()
        clean_lines = []
        for item in lines:
            try:
                medicine_id, quantity = int(item['medicine_id']), int(item['quantity'])
            except (KeyError, ValueError, TypeError):
                raise ValueError('Each transfer line needs a valid medicine and quantity.')
            if medicine_id in seen:
                raise ValueError('A medicine can only appear once in a transfer request.')
            if quantity <= 0:
                raise ValueError('Transfer quantities must be positive.')
            if not db.session.get(Medicine, medicine_id):
                raise ValueError(f'Medicine {medicine_id} was not found.')
            seen.add(medicine_id)
            clean_lines.append((medicine_id, quantity))
        key = (request_key or '').strip() or str(uuid.uuid4())
        existing = TransferRequest.query.filter_by(request_key=key).first()
        if existing:
            return existing
        try:
            transfer = TransferRequest(
                source_pharmacy_id=source.id, destination_pharmacy_id=destination.id,
                requested_by=user_id, request_key=key, status='Requested',
                request_note=(note or '').strip() or None, requested_at=datetime.utcnow()
            )
            db.session.add(transfer)
            db.session.flush()
            for medicine_id, quantity in clean_lines:
                db.session.add(TransferLine(transfer_id=transfer.id, medicine_id=medicine_id, requested_quantity=quantity))
            db.session.add(TransferEvent(transfer=transfer, status='Requested', user_id=user_id, details=transfer.request_note))
            db.session.add(AuditLog(user_id=user_id, action='TRANSFER_REQUESTED', entity_type='Transfer',
                                    entity_id=str(transfer.id), details=f'{source.name} -> {destination.name}; {len(clean_lines)} medicine line(s).'))
            db.session.commit()
            return transfer
        except IntegrityError:
            db.session.rollback()
            if request_key:
                duplicate = TransferRequest.query.filter_by(request_key=request_key).first()
                if duplicate:
                    return duplicate
            raise
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def approve(transfer_id, user_id):
        try:
            transfer = TransferRequest.query.filter_by(id=transfer_id).with_for_update().first()
            if not transfer:
                raise ValueError('Transfer request not found.')
            if transfer.status != 'Requested':
                raise ValueError(f'Transfer is {transfer.status}; only Requested transfers can be approved.')
            today = date.today()
            for line in transfer.lines:
                batches = Batch.query.filter(
                    Batch.pharmacy_id == transfer.source_pharmacy_id,
                    Batch.medicine_id == line.medicine_id,
                    Batch.lifecycle_status == 'Active',
                    Batch.expiry_date > today,
                    Batch.quantity > 0
                ).order_by(Batch.expiry_date.asc(), Batch.id.asc()).with_for_update().all()
                available = sum(batch.quantity for batch in batches)
                if available < line.requested_quantity:
                    raise ValueError(f'Insufficient eligible stock for {line.medicine.name}; requested {line.requested_quantity}, available {available}.')
                remaining = line.requested_quantity
                for batch in batches:
                    if remaining <= 0:
                        break
                    quantity = min(batch.quantity, remaining)
                    batch.quantity -= quantity
                    remaining -= quantity
                    allocation = TransferAllocation(
                        line=line, source_batch_id=batch.id, batch_number=batch.batch_number,
                        manufacturing_date=batch.manufacturing_date, expiry_date=batch.expiry_date,
                        supplier_id=batch.supplier_id, purchase_price=batch.purchase_price, quantity=quantity
                    )
                    db.session.add(allocation)
                    db.session.add(StockTransaction(
                        batch_id=batch.id, pharmacy_id=transfer.source_pharmacy_id, user_id=user_id,
                        transaction_type='ADJUSTMENT', quantity=-quantity,
                        remarks=f'Transfer TR-{transfer.id} approved; FEFO allocation.', created_at=datetime.utcnow()
                    ))
            transfer.status = 'Approved'
            transfer.approved_by = user_id
            transfer.approved_at = datetime.utcnow()
            recommendation=RescueRecommendation.query.filter_by(transfer_id=transfer.id).first()
            if recommendation: recommendation.status='Accepted'
            db.session.add(TransferEvent(transfer=transfer, status='Approved', user_id=user_id, details='Stock deducted using FEFO.'))
            db.session.add(AuditLog(user_id=user_id, action='TRANSFER_APPROVED', entity_type='Transfer',
                                    entity_id=str(transfer.id), details='Sender stock deducted using FEFO and held for dispatch.'))
            db.session.commit()
            return transfer
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def reject(transfer_id, user_id, reason):
        reason = (reason or '').strip()
        if not reason:
            raise ValueError('A rejection reason is required.')
        try:
            transfer = TransferRequest.query.filter_by(id=transfer_id).with_for_update().first()
            if not transfer:
                raise ValueError('Transfer request not found.')
            if transfer.status != 'Requested':
                raise ValueError(f'Transfer is {transfer.status}; only Requested transfers can be rejected.')
            transfer.status = 'Rejected'
            transfer.rejected_by = user_id
            transfer.rejection_reason = reason
            recommendation=RescueRecommendation.query.filter_by(transfer_id=transfer.id).first()
            if recommendation: recommendation.status='Rejected'
            db.session.add(TransferEvent(transfer=transfer, status='Rejected', user_id=user_id, details=reason))
            db.session.add(AuditLog(user_id=user_id, action='TRANSFER_REJECTED', entity_type='Transfer', entity_id=str(transfer.id), details=reason))
            db.session.commit()
            return transfer
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def dispatch(transfer_id, user_id):
        try:
            transfer = TransferRequest.query.filter_by(id=transfer_id).with_for_update().first()
            if not transfer:
                raise ValueError('Transfer request not found.')
            if transfer.status != 'Approved':
                raise ValueError(f'Transfer is {transfer.status}; only Approved transfers can be dispatched.')
            transfer.status = 'In Transit'
            transfer.in_transit_at = datetime.utcnow()
            db.session.add(TransferEvent(transfer=transfer, status='In Transit', user_id=user_id, details='Shipment dispatched.'))
            db.session.add(AuditLog(user_id=user_id, action='TRANSFER_IN_TRANSIT', entity_type='Transfer', entity_id=str(transfer.id), details='Shipment dispatched by sending pharmacy.'))
            db.session.commit()
            return transfer
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def receive(transfer_id, user_id):
        try:
            transfer = TransferRequest.query.filter_by(id=transfer_id).with_for_update().first()
            if not transfer:
                raise ValueError('Transfer request not found.')
            if transfer.status != 'In Transit':
                raise ValueError(f'Transfer is {transfer.status}; only In Transit transfers can be received.')
            for line in transfer.lines:
                received = 0
                for allocation in line.allocations:
                    if allocation.expiry_date <= date.today():
                        raise ValueError(f'Batch {allocation.batch_number} expired before receipt; quarantine and resolve this shipment instead.')
                    destination_batch = Batch.query.filter_by(
                        pharmacy_id=transfer.destination_pharmacy_id, medicine_id=line.medicine_id,
                        batch_number=allocation.batch_number
                    ).with_for_update().first()
                    if destination_batch:
                        if destination_batch.expiry_date != allocation.expiry_date or destination_batch.manufacturing_date != allocation.manufacturing_date:
                            raise ValueError(f'Destination batch {allocation.batch_number} has conflicting lot dates.')
                        if destination_batch.lifecycle_status != 'Active':
                            raise ValueError(f'Destination batch {allocation.batch_number} is {destination_batch.lifecycle_status.lower()}.')
                        destination_batch.quantity += allocation.quantity
                        if allocation.supplier_id and not destination_batch.supplier_id:
                            destination_batch.supplier_id = allocation.supplier_id
                    else:
                        destination_batch = Batch(
                            medicine_id=line.medicine_id, pharmacy_id=transfer.destination_pharmacy_id,
                            supplier_id=allocation.supplier_id, batch_number=allocation.batch_number,
                            manufacturing_date=allocation.manufacturing_date, expiry_date=allocation.expiry_date,
                            quantity=allocation.quantity, purchase_price=allocation.purchase_price,
                            lifecycle_status='Active'
                        )
                        db.session.add(destination_batch)
                        db.session.flush()
                    allocation.destination_batch_id = destination_batch.id
                    db.session.add(StockTransaction(
                        batch_id=destination_batch.id, pharmacy_id=transfer.destination_pharmacy_id, user_id=user_id,
                        transaction_type='RECEIVE', quantity=allocation.quantity,
                        remarks=f'Transfer TR-{transfer.id} received; source lot {allocation.batch_number}.', created_at=datetime.utcnow()
                    ))
                    received += allocation.quantity
                line.received_quantity = received
            transfer.status = 'Received'
            transfer.received_at = datetime.utcnow()
            recommendation=RescueRecommendation.query.filter_by(transfer_id=transfer.id).first()
            if recommendation: recommendation.status='Completed'
            db.session.add(TransferEvent(transfer=transfer, status='Received', user_id=user_id, details='All allocated batch quantities were confirmed.'))
            db.session.add(AuditLog(user_id=user_id, action='TRANSFER_RECEIVED', entity_type='Transfer', entity_id=str(transfer.id), details='Destination confirmed all FEFO allocations.'))
            db.session.commit()
            return transfer
        except Exception:
            db.session.rollback()
            raise
