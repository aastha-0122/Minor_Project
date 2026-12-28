from datetime import date, timedelta
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, Supplier, Medicine, Batch, User


@pytest.fixture
def client():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        pharmacy = Pharmacy(name='Original Branch', city='Mumbai', pincode='400001')
        admin = User(name='Admin', email='admin@example.org', role='admin')
        admin.set_password('secure-pass')
        db.session.add_all([pharmacy, admin])
        db.session.commit()
        test_client = app.test_client()
        yield test_client
        db.session.remove()
        db.drop_all()


def _login(client):
    response = client.post('/api/auth/login', json={'email': 'admin@example.org', 'password': 'secure-pass'})
    assert response.status_code == 200


def test_partner_mutations_require_admin(client):
    response = client.post('/api/suppliers', json={'name': 'New Supplier'})
    assert response.status_code == 401


def test_pharmacy_and_supplier_crud_and_batch_relationship(client):
    _login(client)
    pharmacy_response = client.post('/api/pharmacies', json={
        'name': 'West Branch', 'city': 'Pune', 'pincode': '411001',
        'latitude': 18.5204, 'longitude': 73.8567
    })
    assert pharmacy_response.status_code == 201
    pharmacy = pharmacy_response.get_json()['data']

    supplier_response = client.post('/api/suppliers', json={
        'name': 'Verified Distributor', 'email': 'sales@example.org', 'contact': '555-0100'
    })
    assert supplier_response.status_code == 201
    supplier = supplier_response.get_json()['data']

    with client.application.app_context():
        medicine = Medicine(name='Test Medicine', category='General')
        db.session.add(medicine)
        db.session.commit()
        medicine_id = medicine.id

    batch_response = client.post('/api/batches', json={
        'medicineId': medicine_id, 'batchNumber': 'TEST-01', 'pharmacyId': pharmacy['id'],
        'supplierId': supplier['id'], 'mfgDate': date.today().isoformat(),
        'expiryDate': (date.today() + timedelta(days=365)).isoformat(),
        'quantity': 25, 'purchasePrice': 3.5
    })
    assert batch_response.status_code == 201
    assert batch_response.get_json()['data']['supplier_id'] == supplier['id']
    with client.application.app_context():
        batch_record = Batch.query.filter_by(batch_number='TEST-01').one()
        token = batch_record.qr_token
        assert token not in batch_record.to_dict().values()
    identified = client.post('/api/batches/identify', json={'code': f'MEDITRACK:{token}'})
    assert identified.status_code == 200, identified.get_json()
    assert identified.get_json()['data']['batch_number'] == 'TEST-01'

    updated = client.put(f"/api/pharmacies/{pharmacy['id']}", json={'contact': '555-0199'})
    assert updated.status_code == 200
    assert updated.get_json()['data']['contact'] == '555-0199'

    deleted = client.delete(f"/api/pharmacies/{pharmacy['id']}")
    assert deleted.status_code == 200
    assert deleted.get_json()['data']['is_active'] is False
    with client.application.app_context():
        assert db.session.get(Batch, batch_response.get_json()['data']['raw_id']) is not None
        assert db.session.get(Supplier, supplier['id']) is not None


def test_coordinates_are_validated(client):
    _login(client)
    response = client.post('/api/pharmacies', json={
        'name': 'Invalid Coordinates', 'city': 'Mumbai', 'pincode': '400001', 'latitude': 120
    })
    assert response.status_code == 400
    assert response.get_json()['error_code'] == 'VALIDATION_ERROR'
