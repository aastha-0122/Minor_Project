from datetime import date, timedelta
import pytest
from extensions import db
from app import create_app
from models import Pharmacy, Medicine, Batch, User, TransferRequest, StockTransaction, AuditLog
from services.transfer_service import TransferService


@pytest.fixture
def transfer_data():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        source = Pharmacy(name='Sender', city='Pune', pincode='411001')
        destination = Pharmacy(name='Receiver', city='Pune', pincode='411002')
        medicine = Medicine(name='Transfer Medicine', category='General')
        user = User(name='Pharmacist', email='transfer@example.org', role='pharmacist')
        user.set_password('password-123')
        db.session.add_all([source, destination, medicine, user]); db.session.flush()
        early = Batch(medicine_id=medicine.id, pharmacy_id=source.id, batch_number='LOT-EARLY',
                      manufacturing_date=date.today()-timedelta(days=10), expiry_date=date.today()+timedelta(days=30), quantity=10, purchase_price=2.0)
        later = Batch(medicine_id=medicine.id, pharmacy_id=source.id, batch_number='LOT-LATER',
                      manufacturing_date=date.today()-timedelta(days=5), expiry_date=date.today()+timedelta(days=100), quantity=10, purchase_price=3.0)
        excluded = Batch(medicine_id=medicine.id, pharmacy_id=source.id, batch_number='LOT-QUARANTINE',
                         manufacturing_date=date.today()-timedelta(days=5), expiry_date=date.today()+timedelta(days=20), quantity=50, lifecycle_status='Quarantined', purchase_price=1.0)
        db.session.add_all([early,later,excluded]); db.session.commit()
        yield app, source.id, destination.id, medicine.id, user.id, early.id, later.id, excluded.id
        db.session.remove(); db.drop_all()


def test_fefo_transfer_lifecycle_and_batch_traceability(transfer_data):
    app, source_id, destination_id, medicine_id, user_id, early_id, later_id, excluded_id = transfer_data
    with app.app_context():
        first = TransferService.create_request(source_id,destination_id,[{'medicine_id':medicine_id,'quantity':15}],user_id,request_key='demo-transfer-01')
        repeated = TransferService.create_request(source_id,destination_id,[{'medicine_id':medicine_id,'quantity':15}],user_id,request_key='demo-transfer-01')
        assert first.id == repeated.id
        approved = TransferService.approve(first.id,user_id)
        assert approved.status == 'Approved'
        assert [a.batch_number for a in approved.lines[0].allocations] == ['LOT-EARLY','LOT-LATER']
        assert db.session.get(Batch,early_id).quantity == 0
        assert db.session.get(Batch,later_id).quantity == 5
        assert db.session.get(Batch,excluded_id).quantity == 50
        with pytest.raises(ValueError, match='only Requested'):
            TransferService.approve(first.id,user_id)
        TransferService.dispatch(first.id,user_id)
        received = TransferService.receive(first.id,user_id)
        assert received.status == 'Received'
        assert [a.batch_number for a in received.lines[0].allocations] == ['LOT-EARLY','LOT-LATER']
        destination_lots = Batch.query.filter_by(pharmacy_id=destination_id,medicine_id=medicine_id).order_by(Batch.expiry_date).all()
        assert [(b.batch_number,b.quantity) for b in destination_lots] == [('LOT-EARLY',10),('LOT-LATER',5)]
        assert [event.status for event in received.events] == ['Requested','Approved','In Transit','Received']
        assert StockTransaction.query.filter_by(pharmacy_id=source_id,transaction_type='ADJUSTMENT').count() == 2
        assert StockTransaction.query.filter_by(pharmacy_id=destination_id,transaction_type='RECEIVE').count() == 2
        assert AuditLog.query.filter_by(entity_type='Transfer',entity_id=str(first.id)).count() == 4


def test_insufficient_transfer_approval_rolls_back_all_stock(transfer_data):
    app, source_id, destination_id, medicine_id, user_id, early_id, later_id, _ = transfer_data
    with app.app_context():
        request = TransferService.create_request(source_id,destination_id,[{'medicine_id':medicine_id,'quantity':25}],user_id)
        with pytest.raises(ValueError, match='Insufficient eligible stock'):
            TransferService.approve(request.id,user_id)
        assert db.session.get(Batch,early_id).quantity == 10
        assert db.session.get(Batch,later_id).quantity == 10
        assert TransferRequest.query.get(request.id).status == 'Requested'
