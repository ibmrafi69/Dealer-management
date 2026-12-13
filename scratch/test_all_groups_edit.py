import os, sys
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client
from products.models import Product, Category
from dealers.models import Group

c = Client()
errors = []

for g in Group.objects.all():
    print(f"\n--- Testing Group: {g.name} (id={g.id}) ---")
    s = c.session
    s['current_group_id'] = g.id
    s.save()
    
    prods = Product.objects.filter(group=g)[:5]
    for p in prods:
        # Test 1: Save with no changes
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
            errors.append((g.name, p.id, p.name, 'No-op edit', resp.status_code, ctx_err))
        
        # Test 2: Change price
        data['dealer_price'] = str(p.dealer_price + 5)
        data['selling_price'] = str(p.selling_price + 6)
        resp = c.post(f'/products/setup/{p.id}/edit/', data)
        if resp.status_code != 302:
            ctx_err = resp.context.get('error') if hasattr(resp, 'context') and resp.context else None
            errors.append((g.name, p.id, p.name, 'Price change', resp.status_code, ctx_err))
        # Revert
        data['dealer_price'] = str(p.dealer_price)
        data['selling_price'] = str(p.selling_price)
        c.post(f'/products/setup/{p.id}/edit/', data)

print(f"\nTotal errors found: {len(errors)}")
for err in errors:
    print(err)
