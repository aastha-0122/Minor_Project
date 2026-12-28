from datetime import date, timedelta
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, Medicine, Batch, User, BatchStatusHistory, StockTransaction, AuditLog
from services.inventory_service import InventoryService


@pytest.fixture
def lifecycle_data():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        pharmacy = Pharmacy(name='Lifecycle Branch', city='Pune', pincode='411001')
        medicine = Medicine(name='Lifecycle Medicine', category='General')
        user = User(name='Pharmacist', email='staff@example.org', role='pharmacist')
        user.set_password('secure-pass')
        db.session.add_all([pharmacy, medicine, user])
        db.session.flush()
        batch = Batch(medicine_id=medicine.id, pharmacy_id=pharmacy.id, batch_number='LIFE-01',
                      manufacturing_date=date.today() - timedelta(days=30),
                      expiry_date=date.today() + timedelta(days=90), quantity=20, purchase_price=4.5)
        db.session.add(batch)
        db.session.commit()
        yield app, pharmacy.id, medicine.id, user.id, batch.id
        db.session.remove()
        db.drop_all()


def test_quarantined_stock_is_not_dispensed_or_available(lifecycle_data):
    app, pharmacy_id, medicine_id, user_id, batch_id = lifecycle_data
    with app.app_context():
        InventoryService.transition_batch_status(batch_id, 'Quarantined', 'Packaging inspection', user_id)
        batch = db.session.get(Batch, batch_id)
        assert batch.quantity == 20
        assert batch.lifecycle_status == 'Quarantined'
        assert db.session.get(Medicine, medicine_id).get_valid_stock(pharmacy_id) == 0
        with pytest.raises(ValueError, match='quarantined'):
            InventoryService.dispense_fefo(pharmacy_id, medicine_id, 1, target_batch_id=batch_id)


def test_invalid_transition_and_disposal_are_atomic(lifecycle_data):
    app, pharmacy_id, medicine_id, user_id, batch_id = lifecycle_data
    with app.app_context():
        with pytest.raises(ValueError, match='Invalid status transition'):
            InventoryService.transition_batch_status(batch_id, 'Disposed', 'Direct disposal', user_id)
        InventoryService.transition_batch_status(batch_id, 'Quarantined', 'Quality hold', user_id)
        batch = InventoryService.transition_batch_status(batch_id, 'Disposed', 'Failed quality check', user_id)
        assert batch.quantity == 0
        assert batch.lifecycle_status == 'Disposed'
        history = BatchStatusHistory.query.filter_by(batch_id=batch_id).order_by(BatchStatusHistory.id).all()
        assert [event.new_status for event in history] == ['Quarantined', 'Disposed']
        assert history[-1].quantity_at_action == 20
        assert history[-1].unit_value * history[-1].quantity_at_action == 90
        assert StockTransaction.query.filter_by(batch_id=batch_id, transaction_type='EXPIRED').one().quantity == -20
        assert AuditLog.query.filter_by(entity_type='Batch', entity_id=str(batch_id)).count() == 2
