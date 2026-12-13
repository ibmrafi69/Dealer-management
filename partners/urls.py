from django.urls import path

from . import views

urlpatterns = [
    path("", views.ledger_view, name="partner-dashboard"),
    path("insert/", views.transaction_insert, name="partner-transaction-insert"),
    path("profile/update/", views.company_profile_update, name="partner-profile-update"),
    path("transactions/<int:pk>/delete/", views.transaction_delete, name="partner-transaction-delete"),
    path("pdf/", views.ledger_pdf_export, name="partner-pdf"),
    path("print/", views.ledger_print, name="partner-statement"),
]
