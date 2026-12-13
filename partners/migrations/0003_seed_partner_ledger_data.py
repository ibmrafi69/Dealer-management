import base64
import datetime
from decimal import Decimal
import gzip
import json

from django.db import migrations

DATA_B64 = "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"


def seed_partner_data(apps, schema_editor):
    Group = apps.get_model("dealers", "Group")
    BusinessPartner = apps.get_model("partners", "BusinessPartner")
    PartnerTransaction = apps.get_model("partners", "PartnerTransaction")

    raw_json = gzip.decompress(base64.b64decode(DATA_B64.encode("ascii"))).decode("utf-8")
    data = json.loads(raw_json)

    for p_info in data:
        group, _ = Group.objects.get_or_create(name=p_info["group_name"], defaults={"active": True})
        partner, created = BusinessPartner.objects.get_or_create(
            group=group,
            name=p_info["name"],
            defaults={
                "code": p_info["code"],
                "phone": p_info["phone"],
                "address": p_info["address"],
                "opening_balance": Decimal(p_info["opening_balance"]),
                "notes": p_info["notes"],
                "is_active": True,
            },
        )
        if not created:
            updated = False
            if not partner.code:
                partner.code = p_info["code"]
                updated = True
            if not partner.phone and p_info["phone"]:
                partner.phone = p_info["phone"]
                updated = True
            if not partner.address and p_info["address"]:
                partner.address = p_info["address"]
                updated = True
            if updated:
                partner.save()

        # If transactions already exist for this partner, do not duplicate
        if PartnerTransaction.objects.filter(partner=partner).exists():
            continue

        tx_list = []
        for t in p_info["transactions"]:
            tx_list.append(
                PartnerTransaction(
                    group=group,
                    partner=partner,
                    date=datetime.date.fromisoformat(t["date"]),
                    document_number=t["document_number"],
                    document_type=t["document_type"],
                    narration=t["narration"],
                    debit=Decimal(t["debit"]),
                    credit=Decimal(t["credit"]),
                    bank_cash=t["bank_cash"],
                    allocation_no=t["allocation_no"],
                    unallocated_amount=Decimal(t["unallocated_amount"]),
                    reference=t["reference"],
                )
            )
        PartnerTransaction.objects.bulk_create(tx_list)


class Migration(migrations.Migration):
    dependencies = [
        ("dealers", "0005_group_alter_dealer_code_alter_route_route_name_and_more"),
        ("partners", "0002_partnertransaction_allocation_no_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_partner_data, migrations.RunPython.noop),
    ]
