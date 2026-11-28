"""Focused lamp/cart/review presentation contracts; no production writes."""

from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest
from test_final_system_regression import cart_app as shared_cart
from test_final_system_regression import isolated_db as shared_db
from test_public_review_sync import delivered

from app import ordering as web
from src.ordering.public_reviews import DemoReview
from src.ordering.sentiment import overall_sentiment


@pytest.fixture
def cart_app(monkeypatch):
    return shared_cart.__wrapped__(monkeypatch)


@pytest.fixture
def isolated_db(monkeypatch):
    return shared_db.__wrapped__(monkeypatch)


def test_postgres_original_comment_outbox_and_idempotency(isolated_db):
    from src.ordering.public_review_sync import save_pg_review

    oid = delivered(isolated_db)
    text = '  Trà ngon.\n Giao hàng tốt!  '
    review = DemoReview(comment=text)
    with isolated_db() as c:
        a = save_pg_review(c, oid, review)
        b = save_pg_review(c, oid, review)
        assert a['comment'] == b['comment'] == text
        assert a['rating'] is None and b['idempotent_replay']
        payloads = c.execute('SELECT payload FROM online_event_outbox WHERE event_id=%s', (a['event_id'],)).fetchall()
        assert len(payloads) == 1 and payloads[0][0]['review']['review_text'] == text
        assert payloads[0][0]['review']['rating'] is None


def test_cart_header_opens_existing_cart_and_returns(cart_app):
    app = cart_app
    app.button(key='add_tea').click().run()
    app.button(key='plus_tea').click().run()
    assert app.button(key='open_cart').label == '🛒 Giỏ hàng · 2'
    app.button(key='open_cart').click().run()
    assert app.session_state['ordering_cart_open']
    assert any(x.value == '44.000 ₫' for x in app.metric)
    assert not any(b.key.startswith('add_') for b in app.button)
    app.button(key='close_cart').click().run()
    assert app.session_state['ordering_cart']['tea']['quantity'] == 2
    assert app.button(key='add_tea')


def test_empty_cart_header_and_no_duplicate_theme_button(cart_app):
    cart_app.button(key='open_cart').click().run()
    assert any('Chọn món ngon' in c.value for c in cart_app.caption)
    assert not any(b.key == 'toggle_theme' for b in cart_app.button)
    assert not any(b.label == 'Đặt đơn' for b in cart_app.button)


def test_lamp_value_changes_and_persists_on_rerun(cart_app, monkeypatch):
    from src.ui.teammate_ordering import lamp

    event = {'n': 1, 'on': False}
    monkeypatch.setattr(lamp, 'theme_lamp', lambda **kw: event.copy())
    cart_app.run()
    assert cart_app.session_state['ordering_dark']
    cart_app.run()
    assert cart_app.session_state['ordering_dark']
    event.update(n=2, on=True)
    cart_app.run()
    assert not cart_app.session_state['ordering_dark']


def test_double_click_add_and_rerun_never_duplicate(monkeypatch):
    session = {}
    monkeypatch.setattr(web, 'st', SimpleNamespace(session_state=session))
    item = {'item_name': 'Trà'}
    v = {'variant_id': 'v', 'variant_name': 'L', 'unit_price': 22000}
    assert web._add_cart_item('1803', item, v, now=1)
    assert not web._add_cart_item('1803', item, v, now=1.1)
    assert web._cart()['v']['quantity'] == 1
    assert web._add_cart_item('1803', item, v, now=2)
    assert web._cart()['v']['quantity'] == 2


@pytest.mark.parametrize('labels,expected', [
    (['positive'], 'POSITIVE'), (['positive', 'positive'], 'POSITIVE'),
    (['negative'], 'NEGATIVE'), (['negative', 'negative'], 'NEGATIVE'),
    (['positive', 'negative'], 'NEUTRAL'), (['neutral'], 'NEUTRAL'),
    (['positive', 'neutral'], 'NEUTRAL'), (['negative', 'neutral'], 'NEUTRAL'),
    ([], 'NEUTRAL'), (['not_mentioned'], 'NEUTRAL'),
])
def test_accepted_overall_rules(labels, expected):
    assert overall_sentiment([{'sentiment': label, 'score': 0.28} for label in labels])[0] == expected


@pytest.mark.parametrize('rating', [None, 1, 2, 3, 4, 5])
def test_original_comment_and_rating_preserved(rating):
    text = '  Trà ngon.\n Đóng gói tốt!  '
    review = DemoReview(rating=rating, comment=text)
    assert review.rating == rating and review.comment == text
    assert all(v is None for v in review.aspects.model_dump().values())


def test_legacy_customer_aspects_remain_separate():
    x = DemoReview(rating=4, aspects={'food': 2}, comment='Gốc')
    assert x.aspects.food == 2 and 'overall_sentiment' not in x.model_dump()
    assert 'predicted_aspects' not in x.model_dump()


def test_rating_only_review_never_fakes_or_queues_sentiment(monkeypatch):
    monkeypatch.setattr('src.ordering.review_analysis.read_analysis', lambda _: pytest.fail('Empty text must not queue inference'))
    app = AppTest.from_string("""
from src.ui.recent_reviews import render_reviews
render_reviews([], [{'review_id':'rated','review_text':'','rating':5,'created_at':'2026-11-28T00:00:00Z','customer_aspect_ratings':{}}], 'AZ Tea')
""").run()
    assert not app.exception
    assert any('Chưa có bình luận để phân tích.' in c.value for c in app.caption)
    assert not any('Cảm xúc tổng thể' in m.value for m in app.markdown)


def test_review_form_only_stars_comment_and_actions():
    app = AppTest.from_string("from app.ordering import _public_review_dialog\n_public_review_dialog('ISOLATED')").run(timeout=15)
    assert not app.exception and not app.selectbox
    assert len(app.text_area) == 1
    assert {b.label for b in app.button} == {'Gửi đánh giá', 'Để sau'}
    assert 'review_stars_ISOLATED' in app.session_state
    assert app.session_state['review_stars_ISOLATED'] is None


@pytest.mark.parametrize('overall', ['POSITIVE','NEGATIVE','NEUTRAL','NOT_RELEVANT'])
def test_unified_review_shows_actual_derived_overall(overall, monkeypatch):
    monkeypatch.setattr('src.ui.review_projection.projection_version', lambda: 'fixture')
    monkeypatch.setattr('src.ui.review_projection.cached_gate', lambda *_: {'relevance_label':'NOT_RELEVANT' if overall=='NOT_RELEVANT' else 'RELEVANT'})
    aspects = [] if overall in {'NEUTRAL','NOT_RELEVANT'} else [{'label':'FOOD#QUALITY','sentiment':overall.lower()}]
    monkeypatch.setattr('src.ordering.review_analysis.read_analysis', lambda _: {
        'status': 'SUCCESS', 'result': {'overall_sentiment': overall, 'aspects': aspects}})
    app = AppTest.from_string("""
from src.ui.recent_reviews import render_reviews
render_reviews([], [{'review_id':'real','review_text':'Nguyên bản','created_at':'2026-11-28T00:00:00Z','rating':None,'customer_aspect_ratings':{}}], 'AZ Tea')
""").run()
    assert not app.exception
    assert any('**'+overall.replace('_',' ').title()+'**' in m.value for m in app.markdown)
    assert any('Không chấm điểm' in c.value for c in app.caption)
    assert len(app.subheader) == 1
