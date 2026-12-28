from datetime import date, timedelta
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, Medicine, Batch


@pytest.fixture
def availability_client():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        near = Pharmacy(name='Nearby Pharmacy', city='Pune', pincode='411001', latitude=18.52, longitude=73.85)
        far = Pharmacy(name='Far Pharmacy', city='Pune', pincode='411002', latitude=19.0, longitude=74.0)
        medicine = Medicine(name='Map Medicine', generic_name='MapDrug', category='General')
        db.session.add_all([near, far, medicine]); db.session.flush()
        db.session.add_all([
            Batch(medicine_id=medicine.id, pharmacy_id=near.id, batch_number='NEAR-01', manufacturing_date=date.today(), expiry_date=date.today()+timedelta(days=100), quantity=8),
            Batch(medicine_id=medicine.id, pharmacy_id=far.id, batch_number='FAR-01', manufacturing_date=date.today(), expiry_date=date.today()+timedelta(days=100), quantity=100)
        ])
        db.session.commit()
        yield app.test_client()
        db.session.remove(); db.drop_all()


def test_public_availability_sorts_by_distance_and_masks_exact_limited_quantity(availability_client):
    response = availability_client.get('/api/availability?medicine=MapDrug&latitude=18.521&longitude=73.851')
    assert response.status_code == 200
    rows = response.get_json()['data']
    assert rows[0]['pharmacyName'] == 'Nearby Pharmacy'
    assert rows[0]['distance_km'] < rows[1]['distance_km']
    assert rows[0]['approxQuantity'] == 'Limited quantity'
    assert 'quantity' not in rows[0]
    assert rows[1]['approxQuantity'] == '50+ units'
