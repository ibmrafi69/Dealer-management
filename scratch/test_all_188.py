import os, sys
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client
from products.models import Product
from dealers.models import Group

c = Client()
errors = []

for p in Product.objects.all():
    s = c.session
    s['current_group_id'] = p.group_id
    s.save()
    
    data = {
        'code': p.code,
        'name': p.name,
        'category': str(p.category_id),
        'ctn_size': str(p.ctn_size),
        'unit': p.unit,
        'dealer_price': str(p.dealer_price),
        'selling_price': str(p.selling_price),
        'product_lab': str(p.profit_percentage),
        'is_dairy': '1' if p.is_dairy else '0',
    }
    resp = c.post(f'/products/setup/{p.id}/edit/', data)
    if resp.status_code != 302:
        ctx_err = resp.context.get('error') if hasattr(resp, 'context') and resp.context else None
        errors.append((p.id, p.name, resp.status_code, ctx_err))

print(f"Total products tested: {Product.objects.count()}, Errors: {len(errors)}")
for err in errors:
    print(err)
