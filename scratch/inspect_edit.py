import os, sys, re
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client
from products.models import Product

p = Product.objects.first()
c = Client()
s = c.session
s['current_group_id'] = p.group_id
s.save()

resp = c.get(f'/products/setup/{p.id}/edit/')
html = resp.content.decode('utf-8')
m = re.search(r'<form[^>]*class=["\']product-form["\'][\s\S]*?</form>', html)
if m:
    print(m.group(0))
else:
    print('Form not found')
