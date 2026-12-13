from decimal import Decimal
from django.db import migrations

GOLD_MARK_PRODUCTS = (
    ('Tuffy Milk cake 72', 'Cake', 72, 'pcs', '275.50', '292.00', '292.03', '4.00', '292.03', '0.00'),
    ('Testyy Vanilla slice standard', 'Cake', 48, 'pcs', '543.40', '576.00', '576.00', '12.00', '576.00', '0.00'),
    ('Tasty Fruit slice cake MF', 'Cake', 24, 'pcs', '373.60', '390.00', '396.02', '16.30', '396.02', '0.00'),
    ('Muffy Mofin cake', 'Cake', 48, 'pcs', '364.00', '386.00', '385.84', '8.00', '385.84', '0.00'),
    ('Vanilla Pie Cake', 'Cake', 36, 'pcs', '271.70', '288.00', '288.00', '85.00', '288.00', '0.00'),
    ('Tuffy  Assorted Box', 'Cake', 8, 'Box', '641.00', '680.00', '679.46', '85.00', '679.46', '0.00'),
    ('Digestive Mini', 'Biscuit', 72, 'pcs', '260.00', '275.00', '275.60', '4.00', '275.60', '0.00'),
    ('Chocolate Digestive standerd', 'Biscuit', 24, 'pcs', '362.00', '383.00', '383.72', '16.00', '383.72', '0.00'),
    ('Butter Butler Family', 'Biscuit', 8, 'pcs', '317.00', '335.00', '336.02', '42.00', '336.02', '0.00'),
    ('Choco shots Mini ( 4 single )', 'Snek', 96, 'single', '362.26', '384.00', '384.00', '96.00', '384.00', '0.00'),
    ('Tok Tok Candy ( 6 jar )', 'Confec', 1080, 'jar', '1471.70', '1560.00', '1560.00', '260.00', '1560.00', '0.00'),
    ('Alpen Love Candy ( 6 jar )', 'Confec', 1080, 'Jar', '1471.70', '1560.00', '1560.00', '260.00', '1560.00', '0.00'),
    ('Tokjhal kaccha Aam Candy 6 Jr', 'Confec', 1080, 'pcs', '1471.70', '1560.00', '1560.00', '260.00', '1560.00', '0.00'),
    ('Twinkis Candy ( 6 Jar )', 'Confec', 720, 'Jar', '990.60', '1050.00', '1050.04', '175.00', '1050.04', '0.00'),
    ('Twinkis Lolipop,4 single ) 48pcs', 'Confec', 192, 'single', '688.60', '730.00', '729.92', '192.00', '729.92', '0.00'),
    ('LACTOZ Lolipop ,4 single,48pcs', 'Confec', 192, 'single', '688.68', '730.00', '730.00', '185.00', '730.00', '0.00'),
    ('Special toast', 'Cookis', 6, 'PK', '283.00', '299.00', '299.98', '48.00', '299.98', '0.00'),
    ('Toastee Sugar Toast', 'Cookis', 48, 'Pk', '192.45', '204.00', '204.00', '4.20', '204.00', '0.00'),
    ('Sweet toast Family', 'Cookis', 6, 'pcs', '272.00', '288.00', '288.32', '47.50', '288.32', '0.00'),
    ('Dry Cake 48', 'Cookis', 48, 'pcs', '362.25', '383.00', '383.98', '8.00', '383.98', '0.00'),
    ('Milk Cookis', 'Cookis', 6, 'pcs', '271.65', '288.00', '287.95', '48.00', '287.95', '0.00'),
    ('Butter Cookis', 'Cookis', 6, 'pcs', '271.65', '288.00', '287.95', '48.00', '287.95', '0.00'),
    ('Malt Crunch Cookis Family', 'Cookis', 6, 'pcs', '328.30', '343.00', '348.00', '57.00', '348.00', '0.00'),
    ('Chicken Masala (6 single ) 24pcs', 'Masala', 144, 'single', '2241.00', '2375.00', '2375.46', '396.00', '2375.46', '0.00'),
    ('Beef Masala ( 6 single ) 24pcs', 'Masala', 144, 'single', '2173.00', '2303.00', '2303.38', '384.00', '2303.38', '0.00'),
    ('Mastard oil  70ml', 'Masala', 48, 'pcs', '1240.80', '1240.00', '1315.25', '30.00', '1315.25', '0.00'),
    ('Mastard oil  200ml', 'Masala', 24, 'pcs', '1748.00', '1748.00', '1852.88', '85.00', '1852.88', '0.00'),
    ('Turmeric Powder 100 ( 4 single )', 'Masala', 96, 'single', '724.53', '768.00', '768.00', '192.00', '768.00', '0.00'),
    ('Fried Peas ( 4 single )', 'Snek', 96, 'single', '364.00', '384.00', '385.84', '96.00', '385.84', '0.00'),
    ('Ringo Cheese Ball', 'Snek', 60, 'bag', '242.85', '257.00', '257.42', '4.30', '257.42', '0.00'),
    ('Kiddofer Milky', 'wefar', 72, 'box', '288.75', '305.00', '306.08', '3.81', '306.08', '0.00'),
    ('Kiddofer Cheese', 'wefar', 72, 'box', '275.40', '306.00', '291.92', '3.80', '291.92', '0.00'),
    ('DAL Vaja TK.5 ( 4 single )', 'Snek', 192, 'single', '724.50', '768.00', '767.97', '192.00', '767.97', '0.00'),
    ('Vermecelli 12 pkt', 'Snek', 12, 'pkt', '334.50', '355.00', '354.57', '31.00', '354.57', '0.00'),
    ('Lascha Semai 25 pkt', 'Snek', 25, 'pcs', '896.00', '950.00', '949.76', '38.00', '949.76', '0.00'),
    ('LEXUS 48', 'Biscuit', 48, 'pcs', '170.47', '180.00', '180.70', '3.80', '180.70', '0.00'),
    ('Chocolay 72', 'Biscuit', 72, 'pcs', '282.98', '290.00', '299.96', '4.10', '299.96', '0.00'),
    ('Yo Yo Mini 72', 'Biscuit', 72, 'pcs', '289.00', '306.00', '306.34', '4.20', '306.34', '0.00'),
    ('Chocolatee  48', 'Biscuit', 48, 'pcs', '384.90', '407.00', '407.99', '8.40', '407.99', '0.00'),
    ('MALAI', 'Biscuit', 24, 'pcs', '362.25', '384.00', '383.98', '16.00', '383.98', '0.00'),
    ('6 to 9  Crackers ( 12 P *6 )', 'Biscuit', 12, 'pcs', '543.00', '575.00', '575.58', '40.00', '575.58', '0.00'),
    ('POP Satandard24', 'Biscuit', 24, 'pcs', '188.70', '192.00', '200.02', '8.33', '200.02', '0.00'),
    ('Energy Gold Family', 'Biscuit', 6, 'Pk', '221.60', '234.00', '234.90', '39.00', '234.90', '0.00'),
    ('Phineapple Stsndard', 'Biscuit', 36, 'pcs', '271.70', '288.00', '288.00', '8.00', '288.00', '0.00'),
    ('Fruit Phineapple Mini', 'Biscuit', 48, 'pcs', '181.00', '190.00', '191.86', '4.00', '191.86', '0.00'),
    ('Orange Crim Family', 'Biscuit', 6, 'pcs', '226.40', '240.00', '239.98', '40.00', '239.98', '0.00'),
    ('Ghee Cookis Mini', 'Biscuit', 48, 'pcs', '173.88', '184.00', '184.31', '3.82', '184.31', '0.00'),
    ('JAM Cookies Mini', 'Biscuit', 72, 'pcs', '275.35', '292.00', '291.87', '4.10', '291.87', '0.00'),
    ('POPS Cream Lemon& Ziger', 'Biscuit', 48, 'Pk', '188.68', '200.00', '200.00', '4.10', '200.00', '0.00'),
    ('Energy Gold stand 24', 'Biscuit', 24, 'pcs', '181.13', '191.00', '192.00', '7.90', '192.00', '0.00'),
    ('RIKO', 'Biscuit', 24, 'pcs', '192.30', '204.00', '203.84', '8.50', '203.84', '0.00'),
    ('Mango Tang Jar 500 gm', 'Pow.drink', 6, 'JR', '1273.58', '1350.00', '1349.99', '225.00', '1349.99', '0.00'),
    ('EZZE Orange 5 Tk ( 20 single)', 'Pow.drink', 480, 'single', '1766.00', '1872.00', '1871.96', '94.00', '1871.96', '0.00'),
    ('EZZE Mango 5 Tk ( 20 single)', 'Pow.drink', 480, 'single', '1766.00', '1872.00', '1871.96', '94.00', '1871.96', '0.00'),
    ('EZZE Orange PB 200gm', 'Pow.drink', 12, 'pcs', '731.00', '775.00', '774.86', '65.00', '774.86', '0.00'),
    ('EZZE Mango PB 200gm', 'Pow.drink', 12, 'pcs', '889.00', '942.00', '942.34', '78.50', '942.34', '0.00'),
    ('Isubgul orange10 TK( 6 single )', 'Pow.drink', 144, 'single', '1037.75', '1100.00', '1100.02', '183.00', '1100.02', '0.00'),
    ('Isubgul Mango 10TK( 6 single )', 'Pow.drink', 144, 'single', '1037.75', '1100.00', '1100.02', '183.00', '1100.02', '0.00'),
    ('EZZE Isubgul PB 200gm', 'Pow.drink', 12, 'pcs', '1045.00', '1108.00', '1107.70', '92.00', '1107.70', '0.00'),
    ('LYTE Energy 12 gm 6 single, 24pc', 'Pow.drink', 144, 'single', '1037.75', '1100.00', '1100.02', '183.00', '1100.02', '0.00'),
    ('Tasty  Saline 6gm 5T (10 single)', 'Pow.drink', 240, 'single', '882.00', '935.00', '934.92', '94.00', '934.92', '0.00'),
)


def seed_gold_mark_products(apps, schema_editor):
    Group = apps.get_model("dealers", "Group")
    Category = apps.get_model("products", "Category")
    Product = apps.get_model("products", "Product")

    group = Group.objects.filter(name__iexact="Gold mark").first()
    if not group:
        group = Group.objects.create(name="Gold mark", active=True)

    for name, cat_name, ctn_size, unit, dealer_price, selling_price, trade_price, ref_price, markup_price, foc in GOLD_MARK_PRODUCTS:
        category, _ = Category.objects.get_or_create(
            group=group,
            name=cat_name,
            defaults={"active": True},
        )
        product, created = Product.objects.get_or_create(
            group=group,
            name=name,
            defaults={
                "category": category,
                "ctn_size": ctn_size,
                "unit": unit,
                "dealer_price": Decimal(dealer_price),
                "selling_price": Decimal(selling_price),
                "trade_price": Decimal(trade_price),
                "reference_dealer_price": Decimal(ref_price),
                "markup_price": Decimal(markup_price),
                "foc": Decimal(foc),
                "active": True,
            },
        )
        if not created:
            product.category = category
            product.ctn_size = ctn_size
            product.unit = unit
            product.dealer_price = Decimal(dealer_price)
            product.selling_price = Decimal(selling_price)
            product.trade_price = Decimal(trade_price)
            product.reference_dealer_price = Decimal(ref_price)
            product.markup_price = Decimal(markup_price)
            product.foc = Decimal(foc)
            product.active = True
            product.save()


class Migration(migrations.Migration):
    dependencies = [
        ("dealers", "0005_group_alter_dealer_code_alter_route_route_name_and_more"),
        ("products", "0011_seed_nzd_categories"),
    ]

    operations = [
        migrations.RunPython(seed_gold_mark_products, migrations.RunPython.noop),
    ]
