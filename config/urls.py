"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path
from django.urls import include
from django.conf import settings
from django.conf.urls.static import static

from products import views
from sales import views as sales_views
from dealers import views as group_views
from config import views as config_views
from accounts import views as account_views

urlpatterns = [
    # Desktop application lifecycle heartbeat
    path("api/desktop/heartbeat/", config_views.desktop_heartbeat, name="desktop-heartbeat"),
    # User Authentication & Workspaces
    path("accounts/", include("accounts.urls")),
    path("login/", account_views.login_view, name="login"),
    path("login/otp/", account_views.login_otp_view, name="login-otp-root"),
    path("verify-email/", account_views.verify_email_view, name="verify-email-root"),
    path("google/login/", account_views.google_login_view, name="google-login-root"),
    path("google/callback/", account_views.google_callback_view, name="google-callback-root"),
    path("logout/", account_views.logout_view, name="logout"),
    path("signup/", account_views.signup_view, name="signup"),
    path("profile/", account_views.profile_view, name="user-profile"),
    path("change-password/", account_views.change_password_view, name="change-password-root"),
    path("workspaces/", account_views.workspace_settings_view, name="workspace-settings"),
    # Application entry point: Landing page is the intended first page
    path("", views.home, name="home"),
    path("landing/", views.home, name="landing"),
    # Second page: Select Business Group
    path("groups/", group_views.group_select, name="group-select"),
    path("groups/<int:pk>/open/", group_views.open_group, name="group-open"),
    path("groups/switch/", group_views.switch_group, name="group-switch"),
    path("groups/create/", group_views.create_group, name="group-create"),
    path("groups/<int:pk>/delete/", group_views.delete_group, name="group-delete"),
    path("dashboard/", views.dashboard, name="dashboard"),
    # Shop Credit Management
    path("credit/", group_views.dealer_list, name="dealer-list"),
    path("credit/reset/", group_views.reset_group_credit, name="credit-reset"),
    path("credit/entry/", group_views.dealer_credit, name="credit-entry"),
    path("credit/dealers/new/", group_views.dealer_create, name="dealer-create"),
    path("credit/dealers/<int:pk>/", group_views.dealer_detail, name="dealer-detail"),
    path("credit/dealers/<int:pk>/edit/", group_views.dealer_edit, name="dealer-edit"),
    path("credit/dealers/<int:pk>/payment/", group_views.dealer_payment, name="dealer-payment"),
    path("credit/dealers/<int:pk>/credit/", group_views.dealer_credit, name="dealer-credit"),
    path("credit/dealers/<int:pk>/statement/", group_views.dealer_statement, name="dealer-statement"),
    path("credit/dealers/<int:pk>/delete/", group_views.dealer_delete, name="dealer-delete"),
    path("credit/payments/<int:pk>/delete/", group_views.dealer_payment_delete, name="dealer-payment-delete"),
    path("credit/chatbot/", group_views.credit_chatbot, name="credit-chatbot"),
    path("credit/due-report/pdf/", group_views.credit_due_report_pdf, name="credit-due-report-pdf"),
    path("credit/memos/<int:pk>/document/", group_views.credit_memo_document, name="credit-memo-document"),
    # Route Management (scoped per business group)
    path("routes/", sales_views.route_management, name="route-management"),
    # Dedicated Memo Generator Section
    path("memos/", group_views.memo_list, name="memo-generator"),
    path("memos/new/", group_views.memo_create, name="memo-generator-create"),
    path("memos/pdf/", group_views.transient_memo_pdf, name="memo-generator-instant-pdf"),
    path("memos/<int:pk>/", group_views.memo_detail, name="memo-generator-detail"),
    path("memos/<int:pk>/pdf/", group_views.memo_pdf, name="memo-generator-pdf"),
    path("memos/<int:pk>/print/", group_views.memo_print, name="memo-generator-print"),
    path("memos/<int:pk>/delete/", group_views.memo_delete, name="memo-generator-delete"),
    path("memo-generator/", group_views.memo_list, name="memo-generator-alias"),
    path("memo-generator/new/", group_views.memo_create, name="memo-generator-new-alias"),
    # Legacy Credit Memo Routes (preserving redirects and backward compatibility)
    path("credit/memos/", group_views.legacy_credit_memo_list, name="memo-list"),
    path("credit/memos/new/", group_views.legacy_credit_memo_create, name="memo-create"),
    path("credit/memos/<int:pk>/", group_views.memo_detail, name="memo-detail"),
    path("credit/memos/<int:pk>/pdf/", group_views.memo_pdf, name="memo-pdf"),
    path("credit/memos/<int:pk>/edit/", group_views.memo_edit, name="memo-edit"),
    path("credit/memos/<int:pk>/post/", group_views.memo_post, name="memo-post"),
    path("credit/memos/<int:pk>/print/", group_views.memo_print, name="memo-print"),
    path("credit/memos/<int:pk>/delete/", group_views.memo_delete, name="memo-delete"),
    # Product Setup & Daily Sales
    path("product-setup/", views.product_setup, name="product-setup"),
    path("product-setup/reset/", views.reset_group_products, name="product-setup-reset"),
    path("daily-sales/", sales_views.sales_entry, name="daily-sales-page"),
    path("daily-sales/pending/", sales_views.pending_sales, name="pending-sales"),
    path("daily-sales/pending/<int:pk>/delete/", sales_views.delete_pending_sale, name="pending-sale-delete"),
    path("daily-summary/", sales_views.daily_summary, name="daily-summary-page"),
    path("daily-summary/reset/", sales_views.reset_group_sales, name="daily-summary-reset"),
    path("products/", include("products.urls")),
    path("sales/", include("sales.urls")),
    path("reports/", include("reports.urls")),
    path("godown-stock/", include("godown_stock.urls")),
    path("partners/", include("partners.urls")),
    path("payroll/", include("payroll.urls")),
    path("admin/", admin.site.urls),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
