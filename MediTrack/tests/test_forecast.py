from datetime import date, datetime, timedelta
import pytest
from app import create_app
from extensions import db
from models import Pharmacy, Medicine, Batch, StockTransaction
from services.analytics_service import AnalyticsService


@pytest.fixture
def forecast_data():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        pharmacy=Pharmacy(name='Forecast Pharmacy',city='Pune',pincode='411001')
        medicine=Medicine(name='Forecast Medicine',category='General')
        db.session.add_all([pharmacy,medicine]); db.session.flush()
        batch=Batch(medicine_id=medicine.id,pharmacy_id=pharmacy.id,batch_number='FC-01',
                    manufacturing_date=date.today()-timedelta(days=30),expiry_date=date.today()+timedelta(days=300),quantity=25,purchase_price=2)
        db.session.add(batch); db.session.commit()
        yield app, pharmacy.id, medicine.id, batch.id
        db.session.remove(); db.drop_all()


def test_forecast_requires_spread_history(forecast_data):
    app, pharmacy_id, medicine_id, batch_id=forecast_data
    with app.app_context():
        for offset in (5,2,1):
            db.session.add(StockTransaction(batch_id=batch_id,pharmacy_id=pharmacy_id,transaction_type='DISPENSE',quantity=2,created_at=datetime.utcnow()-timedelta(days=offset)))
        db.session.commit()
        forecast=AnalyticsService.forecast_medicine_demand(medicine_id,pharmacy_id,30)
        assert forecast['forecast_available'] is False
        assert forecast['history_days'] < 14


def test_forecast_returns_daily_series_and_stockout_estimate(forecast_data):
    app, pharmacy_id, medicine_id, batch_id=forecast_data
    with app.app_context():
        for offset,quantity in ((60,4),(45,5),(30,6),(15,7),(1,8)):
            db.session.add(StockTransaction(batch_id=batch_id,pharmacy_id=pharmacy_id,transaction_type='DISPENSE',quantity=quantity,created_at=datetime.utcnow()-timedelta(days=offset)))
        db.session.commit()
        forecast=AnalyticsService.forecast_medicine_demand(medicine_id,pharmacy_id,30)
        assert forecast['forecast_available'] is True
        assert len(forecast['daily_forecast']) == 30
        assert forecast['current_eligible_stock'] == 25
        assert forecast['estimated_days_remaining'] is not None
        assert forecast['predicted_stockout_date']
        assert forecast['confidence_interval_supported'] is False
