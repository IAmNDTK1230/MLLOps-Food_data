"""Explicit isolated browser fixture. No database, cloud, operator or live API access."""

import os

import streamlit as st

if os.getenv('FOODY_ISOLATED_UI_FIXTURE') != 'true':
    raise RuntimeError('Test-only UI must be explicitly isolated')

from app import ordering
from src.ordering.public_reviews import DemoReview

os.environ['FOODY_PUBLIC_ORDERING_DEMO'] = 'true'
state = st.query_params.get('state', 'DELIVERED')
if state not in {'PENDING','PREPARING','DELIVERING','DELIVERED'}:
    raise ValueError('Unknown isolated fixture state')
st.session_state.setdefault('ordering_restaurant', '1803')
st.session_state.setdefault('ordering_order_id', 'ISOLATED-REVIEW')
st.session_state.setdefault('ordering_order_secrets', {'ISOLATED-REVIEW':'isolated-fixture-capability'})


def request(method, path, *, payload=None, headers=None):
    if path == '/ordering/restaurants' and method == 'GET':
        return [{'restaurant_id':'1803','restaurant_name':'ISOLATED UI · AZ Tea'}]
    if path == '/ordering/orders/ISOLATED-REVIEW/public-review':
        assert headers['X-Foody-Order-Secret'] == 'isolated-fixture-capability'
        if method == 'GET':
            return {'review':st.session_state.get('isolated_review')}
        assert method == 'POST'
        review = DemoReview(**payload)
        result = {'order_id':'ISOLATED-REVIEW','stored':True,**review.model_dump()}
        st.session_state.setdefault('isolated_review', result)
        return st.session_state['isolated_review']
    if path == '/ordering/orders/ISOLATED-REVIEW' and method == 'GET':
        return {'order_id':'ISOLATED-REVIEW','status':state,'restaurant_name':'ISOLATED UI · AZ Tea',
                'total_amount':22000,'public_review_eligible':state=='DELIVERED','created_at':'2026-11-28T00:00:00Z',
                'delivered_at':'2026-11-28T00:01:00Z' if state=='DELIVERED' else None}
    raise AssertionError('No network or live writes allowed from isolated fixture')


ordering.api_call = request
ordering.main()
