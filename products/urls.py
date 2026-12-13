from django.urls import path

from . import views

urlpatterns = [
	path("", views.product_setup, name="product-list"),
	path("setup/", views.product_setup, name="product-setup"),
	path("reset/", views.reset_group_products, name="product-reset"),
	path("setup/<int:pk>/edit/", views.product_edit, name="product-edit"),
	path("setup/<int:pk>/delete/", views.product_delete, name="product-delete"),
	path("categories/", views.category_management, name="category-management"),
]
