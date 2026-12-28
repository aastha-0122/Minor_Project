from datetime import date, datetime, timedelta
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, Medicine, Batch, User, StockTransaction, RescueRecommendation
from services.rescue_service import ExpiryRescueService
from services.transfer_service import TransferService


@pytest.fixture
def rescue_data():
    app=create_app('testing')
    with app.app_context():
        db.create_all()
        source=Pharmacy(name='Rescue Source',city='Pune',pincode='411001',latitude=18.52,longitude=73.85)
        destination=Pharmacy(name='Rescue Destination',city='Mumbai',pincode='400001',latitude=19.07,longitude=72.87)
        medicine=Medicine(name='Rescue Medicine',category='General')
        user=User(name='Rescue Pharmacist',email='rescue@example.org',role='pharmacist')
        user.set_password('secure-pass')
        db.session.add_all([source,destination,medicine,user]);db.session.flush();user.pharmacy_id=source.id
        source_batch=Batch(medicine_id=medicine.id,pharmacy_id=source.id,batch_number='RESCUE-01',
            manufacturing_date=date.today()-timedelta(days=120),expiry_date=date.today()+timedelta(days=20),quantity=100,purchase_price=5)
        destination_batch=Batch(medicine_id=medicine.id,pharmacy_id=destination.id,batch_number='DEST-01',
            manufacturing_date=date.today()-timedelta(days=60),expiry_date=date.today()+timedelta(days=300),quantity=2,purchase_price=5)
        db.session.add_all([source_batch,destination_batch]);db.session.flush()
        for offset,quantity in ((60,4),(45,5),(30,6),(15,7),(1,8)):
            db.session.add(StockTransaction(batch_id=destination_batch.id,pharmacy_id=destination.id,
                transaction_type='DISPENSE',quantity=quantity,created_at=datetime.utcnow()-timedelta(days=offset)))
        db.session.commit()
        yield app,source.id,destination.id,medicine.id,user.id,source_batch.id
        db.session.remove();db.drop_all()


def test_rescue_ranks_and_persists_transfer_suggestion(rescue_data):
    app,source_id,destination_id,medicine_id,user_id,batch_id=rescue_data
    with app.app_context():
        result=ExpiryRescueService.analyze(source_id)
        assert result['high_risk_batches'][0]['risk_score'] >= 35
        recommendation=result['recommendations'][0]
        assert recommendation['destination_pharmacy_id']==destination_id
        assert recommendation['recommended_quantity']>0
        assert recommendation['distance_km'] is not None
        assert result['potential_wastage_reduction']['units']==recommendation['recommended_quantity']
        repeated=ExpiryRescueService.analyze(source_id)
        assert len(repeated['recommendations'])==1
        rec=RescueRecommendation.query.get(recommendation['id'])
        transfer=TransferService.create_request(source_id,destination_id,[{'medicine_id':medicine_id,'quantity':rec.recommended_quantity}],user_id,request_key=f'rescue-{rec.id}')
        rec.transfer_id=transfer.id;rec.status='TransferRequested';db.session.commit()
        TransferService.approve(transfer.id,user_id)
        assert rec.status=='Accepted'
        TransferService.dispatch(transfer.id,user_id)
        TransferService.receive(transfer.id,user_id)
        assert rec.status=='Completed'
