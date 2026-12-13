from django.contrib import admin
from .models import BusinessPartner, PartnerTransaction


@admin.register(BusinessPartner)
class BusinessPartnerAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "group", "phone", "opening_balance", "is_active", "created_at")
    list_filter = ("group", "is_active")
    search_fields = ("name", "code", "phone")


@admin.register(PartnerTransaction)
class PartnerTransactionAdmin(admin.ModelAdmin):
    list_display = ("document_number", "partner", "group", "date", "document_type", "debit", "credit", "bank_cash")
    list_filter = ("group", "document_type", "date")
    search_fields = ("document_number", "partner__name", "partner__code", "narration", "bank_cash")

