from django.urls import path

from . import views

urlpatterns = [
    path("", views.sales_entry, name="sales-entry"),
    path("invoice-preview/", views.invoice_preview, name="invoice-preview"),
    path("products/<int:product_id>/history/", views.product_history, name="product-history"),
    path("transactions/<int:pk>/pdf/", views.sales_invoice_pdf, name="sales-invoice-pdf"),
    path("transactions/<int:pk>/", views.sales_invoice_detail, name="sales-invoice-detail"),
    path("transactions/<int:pk>/edit/", views.sales_edit, name="sales-edit"),
    path("transactions/<int:pk>/reopen/", views.reopen_sales_invoice, name="sales-invoice-reopen"),
    path("pending/<int:pk>/delete/", views.delete_pending_sale, name="sales-delete-pending"),
    path("summary/", views.daily_summary, name="daily-summary"),
    path("reset/", views.reset_group_sales, name="sales-reset"),
    path("summary/<str:report_date>/", views.daily_summary, name="daily-summary-date"),
    path("routes/", views.route_management, name="sales-route-management"),
]
