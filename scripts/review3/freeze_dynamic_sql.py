"""Freeze development/held-out composition tasks BEFORE model/prompt evaluation."""

import hashlib
import json
from pathlib import Path


def build():
    single = [('delivered_revenue','doanh thu giao thành công'),('delivered_orders','số đơn giao thành công'),
              ('average_order_value','giá trị trung bình đơn giao thành công'),('cancellation_rate','tỷ lệ hủy đơn'),
              ('positive_review_count','số đánh giá tích cực'),('negative_review_count','số đánh giá tiêu cực'),
              ('neutral_review_count','số đánh giá trung lập'),('review_count','số đánh giá')]
    dev=[]
    def case(identifier,question,metrics,dims,grain,ids=()):
        return {'id':identifier,'question':question,'context':{'start':'2026-01-01','end':'2026-03-31','restaurant_ids':list(ids)},
                'expected':{'metrics':metrics,'dimensions':dims,'grain':grain,'restaurant_ids':list(ids),'start':'2026-01-01','end':'2026-03-31','limit':100,'sort':None,'mode':'DYNAMIC_QWEN_SQL'}}
    for metric,label in single:
        for dims,grain,suffix in [([],None,'toàn hệ thống'),(['period'],'month','theo tháng toàn hệ thống'),(['period'],'week','theo tuần toàn hệ thống'),(['period'],'day','theo ngày toàn hệ thống'),(['restaurant_id'],None,'theo nhà hàng')]:
            dev.append(case(f'D{len(dev)+1:02}',f'Tính {label} {suffix}',[metric],dims,grain))
    mixes=[([a,b],f'{x} cùng {y}') for (a,x),(b,y) in [(single[0],single[1]),(single[0],single[2]),(single[1],single[3]),(single[0],single[4]),(single[0],single[5]),(single[0],single[6]),(single[7],single[5]),(single[4],single[6]),(single[2],single[5]),(single[0],single[3])]]
    held=[]
    for metrics,label in mixes:
        for grain in ['month','week','day']:
            for ids in [[],['1803']]:
                unit={'month':'tháng','week':'tuần','day':'ngày'}[grain]
                entity='mọi nhà hàng' if not ids else 'AZ Tea mã 1803'
                held.append(case(f'H{len(held)+1:02}',f'Cho tôi bảng {label}, tách từng {unit} và từng nhà hàng, phạm vi {entity}.',metrics,['restaurant_id','period'],grain,ids))
    for group in [dev,held]:
        replacements=[('Chi nhánh AZ Tea nào đang được nói tới?', 'CLARIFICATION_REQUIRED'),
                      ('Lợi nhuận sau chi phí nhân sự là bao nhiêu?', 'INSUFFICIENT_DATA')]
        for offset,(q,mode) in enumerate(replacements,1):
            group[-offset]={'id':group[-offset]['id'],'question':q,'context':{'start':'2026-01-01','end':'2026-03-31','restaurant_ids':[]},'expected':{'mode':mode}}
    return {'protocol':'v1 frozen before prompt/model evaluation; no held-out examples in prompts','development':dev,'held_out':held}


def main():
    target=Path('reports/analytics_generalization/frozen_tasks.json')
    target.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(build(),ensure_ascii=False,sort_keys=True,indent=2).encode()
    if target.exists() and target.read_bytes()!=data:
        raise ValueError('Frozen dataset already differs; never overwrite held-out tasks')
    if not target.exists():
        target.write_bytes(data)
    print(json.dumps({'sha256':hashlib.sha256(data).hexdigest(),'development':40,'held_out':60}))


if __name__=='__main__':
    main()
