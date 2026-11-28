"""Presentation regressions: no order writes, inference or cloud calls."""

import pytest
from streamlit.testing.v1 import AppTest

from src.ui.order_tracking import STAGES, display_order_id, progress_html


@pytest.mark.parametrize('status,index', [(s,i) for i,(s,_) in enumerate(STAGES)])
def test_progress_uses_real_status_and_vietnamese_labels(status,index):
    html=progress_html(status)
    assert html.count('<li ')==4 and f'{index+1}/4 bước' in html
    assert all(label in html for _,label in STAGES)
    assert all(s not in html for s,_ in STAGES)
    assert html.count('tracking-step current') == (0 if status=='DELIVERED' else 1)
    assert html.count('tracking-step done') == (4 if status=='DELIVERED' else index)


def test_short_order_identifier_is_display_only():
    canonical='LIVE-IDEM-'+'a'*64
    short=display_order_id(canonical)
    assert len(short)==13 and short.startswith('FD-')
    assert short==display_order_id(canonical) and short!=display_order_id(canonical+'b')
    assert canonical=='LIVE-IDEM-'+'a'*64


@pytest.mark.parametrize('status', [s for s,_ in STAGES])
def test_tracking_banner_hides_canonical_id_and_enum(status,monkeypatch):
    from app import ordering

    monkeypatch.setenv('FOODY_PUBLIC_ORDERING_DEMO','true')
    canonical='LIVE-IDEM-'+'f'*64
    calls=[]
    def get(method,path,**kwargs):
        assert method=='GET'
        calls.append(path)
        return {'status':status,'total_amount':22000,'restaurant_name':'AZ Tea','created_at':'2026-11-28T00:00:00Z'}
    monkeypatch.setattr(ordering,'api_call',get)
    app=AppTest.from_string(f"from app.ordering import _track_order\n_track_order({canonical!r})").run()
    assert not app.exception
    assert all(canonical not in banner.value and status not in banner.value for banner in app.success)
    assert any(display_order_id(canonical) in c.value for c in app.caption)
    assert not app.code
    assert calls and all(path.endswith(canonical) for path in calls)


def test_success_review_keeps_predictions_and_moves_technical_details_to_diagnostics(monkeypatch):
    monkeypatch.setattr('src.ui.review_projection.projection_version', lambda: 'fixture')
    monkeypatch.setattr('src.ui.review_projection.cached_gate', lambda *_: {'relevance_label':'RELEVANT'})
    monkeypatch.setattr('src.ordering.review_analysis.read_analysis',lambda _: {
        'status':'SUCCESS','result':{'overall_sentiment':'POSITIVE','aspect_status':'DETECTED',
        'aspects':[{'label':'FOOD#QUALITY','sentiment':'positive','score':0.861}],
        'metadata':{'preprocessing':'original provenance'}}})
    app=AppTest.from_string("""
from src.ui.recent_reviews import render_reviews
render_reviews([], [{'review_id':'real','review_text':'Món ăn ngon','rating':None,'created_at':'2026-11-28T00:00:00Z','customer_aspect_ratings':{}}], 'AZ Tea')
""").run()
    assert not app.exception
    assert not any('SUCCESS' in c.value or 'checkpoint' in c.value for c in app.caption)
    assert any('**Positive**' in m.value for m in app.markdown)
    assert any('FOOD#QUALITY · positive · 86.1%' in m.value for m in app.caption)
    app.checkbox(key='recent_review_diagnostics').check().run()
    assert any('PhoBERT · SUCCESS' in c.value for c in app.caption)
    assert any('original provenance' in c.value for c in app.caption)
