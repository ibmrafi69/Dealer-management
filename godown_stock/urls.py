from django.urls import path

from . import views


urlpatterns = [
    path("", views.godown_stock, name="godown-stock"),
    path("add/", views.add_stock, name="godown-add-stock"),
    path("reset/", views.reset_all_godown_stock, name="godown-reset-stock"),
    path("history/", views.stock_history_view, name="godown-stock-history"),
    path("history/challan/<int:receipt_id>/", views.challan_history_detail_view, name="godown-stock-history-challan"),
    path("history/challan/<int:receipt_id>/delete/", views.delete_challan_view, name="godown-stock-challan-delete"),
    path("history/<int:product_id>/", views.stock_history_view, name="godown-stock-history-product"),
]
