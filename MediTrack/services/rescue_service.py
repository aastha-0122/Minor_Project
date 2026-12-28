from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from extensions import db
from models import Batch, Pharmacy, RescueRecommendation, StockTransaction
from services.analytics_service import AnalyticsService


class ExpiryRescueService:
    LOOKAHEAD_DAYS = 90
    RISK_THRESHOLD = 35

    @staticmethod
    def _distance(source, destination):
        if None in (source.latitude, source.longitude, destination.latitude, destination.longitude):
            return None
        lat1, lon1, lat2, lon2 = map(radians, (source.latitude, source.longitude, destination.latitude, destination.longitude))
        dlat, dlon = lat2-lat1, lon2-lon1
        a = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
        return round(6371 * 2 * asin(sqrt(a)), 1)

    @staticmethod
    def _demand(medicine_id, pharmacy_id):
        forecast = AnalyticsService.forecast_medicine_demand(medicine_id, pharmacy_id, 30)
        if forecast.get('forecast_available'):
            return float(forecast['daily_average_projected']), True
        cutoff = datetime.utcnow() - timedelta(days=90)
        transactions = StockTransaction.query.filter(
            StockTransaction.transaction_type == 'DISPENSE', StockTransaction.pharmacy_id == pharmacy_id,
            StockTransaction.created_at >= cutoff
        ).all()
        relevant = [tx for tx in transactions if tx.batch and tx.batch.medicine_id == medicine_id]
        return (sum(abs(tx.quantity) for tx in relevant) / 90.0, False)

    @classmethod
    def calculate_batch_risk(cls, batch, demand_getter=None):
        remaining_days = max((batch.expiry_date - date.today()).days, 0)
        rate, forecast_supported = (demand_getter(batch.medicine_id,batch.pharmacy_id) if demand_getter else cls._demand(batch.medicine_id, batch.pharmacy_id))
        expected_use = min(batch.quantity, rate * remaining_days)
        likely_waste = max(0, int(round(batch.quantity - expected_use)))
        waste_fraction = likely_waste / batch.quantity if batch.quantity else 0
        urgency = max(0.0, (cls.LOOKAHEAD_DAYS - min(remaining_days, cls.LOOKAHEAD_DAYS)) / cls.LOOKAHEAD_DAYS)
        score = min(100, int(round(waste_fraction * 80 + urgency * 20)))
        if forecast_supported:
            explanation = f'{batch.quantity} units remain, with about {remaining_days} shelf-life days and predicted use of {expected_use:.1f} units before expiry.'
            confidence = 'forecast'
        elif rate > 0:
            explanation = f'{batch.quantity} units remain; recent dispense history estimates {expected_use:.1f} units of use before expiry, but there is insufficient history for the forecast model.'
            confidence = 'limited'
        else:
            explanation = f'{batch.quantity} units remain with {remaining_days} shelf-life days. No usable dispense history was found, so this score is provisional and assumes no consumption.'
            confidence = 'low'
        return {'risk_score':score,'estimated_waste_units':likely_waste,'expected_use':expected_use,
                'remaining_days':remaining_days,'daily_rate':rate,'confidence':confidence,'explanation':explanation}

    @classmethod
    def analyze(cls, pharmacy_id=None, persist=True):
        today=date.today()
        query=Batch.query.filter(Batch.quantity>0,Batch.expiry_date>today,Batch.lifecycle_status=='Active')
        if pharmacy_id: query=query.filter_by(pharmacy_id=pharmacy_id)
        batches=query.order_by(Batch.expiry_date.asc()).all()
        all_pharmacies=Pharmacy.query.filter_by(is_active=True).all()
        high_risk=[]
        all_scores=[]
        recommendations=[]
        potential_units=0
        potential_value=0.0
        completed_units=0
        completed_value=0.0
        demand_cache={}
        def demand_for(medicine_id, branch_id):
            key=(medicine_id,branch_id)
            if key not in demand_cache: demand_cache[key]=cls._demand(medicine_id,branch_id)
            return demand_cache[key]
        for batch in batches:
            risk=cls.calculate_batch_risk(batch,demand_for)
            all_scores.append({**batch.to_dict(),**risk})
            if risk['risk_score'] >= cls.RISK_THRESHOLD:
                high_risk.append(all_scores[-1])
            if risk['estimated_waste_units'] <= 0:
                continue
            source=batch.pharmacy
            destinations=[]
            for destination in all_pharmacies:
                if destination.id == batch.pharmacy_id:
                    continue
                daily_rate, supported=demand_for(batch.medicine_id,destination.id)
                if daily_rate <= 0:
                    continue
                dest_stock=batch.medicine.get_valid_stock(destination.id)
                projected_use=daily_rate*risk['remaining_days']
                capacity=max(0,int(projected_use-dest_stock))
                quantity=min(risk['estimated_waste_units'],capacity)
                if quantity <= 0:
                    continue
                distance=cls._distance(source,destination)
                destinations.append({'pharmacy':destination,'quantity':quantity,'distance':distance,
                                     'daily_rate':daily_rate,'destination_stock':dest_stock,
                                     'projected_use':projected_use,'forecast_supported':supported})
            destinations.sort(key=lambda d:(-d['quantity'],d['distance'] is None,d['distance'] if d['distance'] is not None else float('inf')))
            remaining_recommendable=risk['estimated_waste_units']
            for option in destinations:
                active=RescueRecommendation.query.filter_by(
                    batch_id=batch.id,destination_pharmacy_id=option['pharmacy'].id
                ).filter(RescueRecommendation.status.in_(['Suggested','TransferRequested','Accepted'])).first()
                if active and active.status != 'Suggested':
                    recommendations.append(active)
                    if active.status in ('TransferRequested','Accepted'):
                        potential_units += active.recommended_quantity
                        potential_value += active.estimated_waste_value
                    remaining_recommendable=max(0,remaining_recommendable-active.recommended_quantity)
                    continue
                if remaining_recommendable <= 0:
                    break
                option_quantity=min(option['quantity'],remaining_recommendable)
                explanation=(f"Source likely uses about {risk['expected_use']:.1f} of {batch.quantity} units before expiry. "
                             f"Destination projects {option['projected_use']:.1f} units of demand over {risk['remaining_days']} days, "
                             f"with {option['destination_stock']} eligible units already on hand; suggested transfer is {option_quantity} units.")
                if not option['forecast_supported']:
                    explanation += ' Destination history is limited; verify the recommendation before approval.'
                if active:
                    active.recommended_quantity=option_quantity; active.risk_score=risk['risk_score']
                    active.estimated_waste_units=option_quantity; active.estimated_waste_value=option_quantity*batch.purchase_price
                    active.distance_km=option['distance']; active.explanation=explanation; active.confidence='forecast' if risk['confidence']=='forecast' and option['forecast_supported'] else 'limited'
                    rec=active
                elif persist:
                    rec=RescueRecommendation(batch_id=batch.id,source_pharmacy_id=batch.pharmacy_id,
                        destination_pharmacy_id=option['pharmacy'].id,recommended_quantity=option_quantity,
                        risk_score=risk['risk_score'],estimated_waste_units=option_quantity,
                        estimated_waste_value=option_quantity*batch.purchase_price,distance_km=option['distance'],
                        explanation=explanation,confidence='forecast' if risk['confidence']=='forecast' and option['forecast_supported'] else 'limited',status='Suggested')
                    db.session.add(rec)
                else:
                    recommendations.append({'batch':batch,'destination':option['pharmacy'],'quantity':option_quantity,
                        'risk_score':risk['risk_score'],'distance_km':option['distance'],'estimated_waste_units':option_quantity,
                        'estimated_waste_value':option_quantity*batch.purchase_price,'explanation':explanation,'confidence':risk['confidence']})
                    continue
                if persist: recommendations.append(rec)
                potential_units += option_quantity
                potential_value += option_quantity*batch.purchase_price
                remaining_recommendable -= option_quantity
        if persist:
            terminal=RescueRecommendation.query.filter(
                RescueRecommendation.status.in_(['Completed','Rejected'])
            )
            if pharmacy_id: terminal=terminal.filter_by(source_pharmacy_id=pharmacy_id)
            existing_ids={item.id for item in recommendations if isinstance(item,RescueRecommendation)}
            for item in terminal.order_by(RescueRecommendation.updated_at.desc()).limit(100).all():
                if item.id not in existing_ids: recommendations.append(item)
                if item.status=='Completed':
                    completed_units += item.estimated_waste_units
                    completed_value += item.estimated_waste_value
            db.session.commit()
        high_risk.sort(key=lambda item:(-item['risk_score'],item['days_remaining']))
        return {'batch_risk_scores':all_scores,'high_risk_batches':high_risk,'recommendations':[r.to_dict() if isinstance(r,RescueRecommendation) else r for r in recommendations],
                'potential_wastage_reduction':{'units':potential_units,'value':round(potential_value,2)},
                'completed_wastage_reduction':{'units':completed_units,'value':round(completed_value,2)},
                'risk_threshold':cls.RISK_THRESHOLD,'analyzed_at':datetime.utcnow().isoformat()}

    @staticmethod
    def update_recommendation_for_transfer(transfer_id, status):
        recommendation=RescueRecommendation.query.filter_by(transfer_id=transfer_id).first()
        if recommendation:
            mapping={'Rejected':'Rejected','Received':'Completed','Approved':'Accepted'}
            if status in mapping: recommendation.status=mapping[status]
