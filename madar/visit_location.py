from math import asin, cos, radians, sin, sqrt
from time import time

from madar import core, procurement_storage as st

RADIUS_METERS = 100
MAX_ACCURACY_METERS = 50


def required(db, company, *, postgres=False):
    setting = st.one(db,'SELECT required FROM visit_location_policies WHERE company=?',(company,),postgres=postgres)
    return bool(setting and setting['required'])


def set_policy(db, company, user, data, *, postgres=False):
    if not st.one(db, 'SELECT id FROM companies WHERE id=?', (company,),postgres=postgres):
        raise core.Problem(404, 'company_not_found')
    if set(data) != {'required'} or type(data['required']) is not bool:
        raise core.Problem(400, 'invalid_location_policy')
    enabled = data['required']
    if enabled != required(db, company,postgres=postgres):
        st.execute(db,"""INSERT INTO visit_location_policies VALUES (?,?)
                      ON CONFLICT(company) DO UPDATE SET required=excluded.required""", (company, int(enabled)),postgres=postgres)
        st.audit(db, company, user, 'visit.location_policy_changed', company,
                   {'required':enabled},postgres=postgres)
    return {'required':enabled, 'radius': RADIUS_METERS}


def distance_meters(latitude, longitude, site):
    a, b = radians(latitude), radians(site['latitude'])
    delta_lon = radians(longitude - site['longitude'])
    haversine = sin((a-b)/2)**2 + cos(a)*cos(b)*sin(delta_lon/2)**2
    return 2 * 6_371_000 * asin(sqrt(min(1, max(0, haversine))))


def validate(db, company, customer, value, *, postgres=False):
    if not required(db, company,postgres=postgres):
        return None
    if value is None:
        raise core.Problem(400, 'visit_location_required')
    if not isinstance(value, dict) or set(value) != {'latitude','longitude','accuracy','captured_at'}:
        raise core.Problem(400, 'invalid_visit_location')
    latitude, longitude, accuracy, captured_at = (value[key] for key in (
        'latitude','longitude','accuracy','captured_at'))
    if (type(latitude) not in (int,float) or not -90 <= latitude <= 90
            or type(longitude) not in (int,float) or not -180 <= longitude <= 180):
        raise core.Problem(400, 'invalid_visit_location')
    if type(accuracy) not in (int,float) or not 0 < accuracy <= MAX_ACCURACY_METERS:
        raise core.Problem(400, 'visit_location_inaccurate')
    now = time() * 1000
    if type(captured_at) not in (int,float) or not now - 120_000 <= captured_at <= now + 15_000:
        raise core.Problem(400, 'visit_location_expired')
    site = st.one(db,'SELECT latitude,longitude FROM customer_visit_sites WHERE company=? AND customer=?',(company,customer),postgres=postgres)
    distance = distance_meters(latitude, longitude, site) if site is not None else 0
    if distance > RADIUS_METERS:
        raise core.Problem(409, 'visit_outside_radius')
    return distance, accuracy, (latitude,longitude) if site is None else None


def persist(db, company, customer, visit, validation, *, postgres=False):
    if validation is None:
        return
    distance, accuracy, anchor = validation
    if anchor is not None:
        st.execute(db,'INSERT INTO customer_visit_sites(company,customer,first_visit,latitude,longitude) VALUES (?,?,?,?,?)',(company,customer,visit,*anchor),postgres=postgres)
    st.execute(db,'INSERT INTO visit_location_checks(company,visit,distance,accuracy) VALUES (?,?,?,?)',(company,visit,distance,accuracy),postgres=postgres)
