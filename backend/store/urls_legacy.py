from django.urls import path

from .views import (
    ConfirmEmailView,
    LegacyBasketView,
    LegacyCategoryListView,
    LegacyContactView,
    LegacyOrderView,
    LegacyShopListView,
    LegacySupplierStatusView,
    LegacyUserDetailsView,
    LoginView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ProductDetailView,
    ProductListView,
    RegisterView,
    SupplierImportView,
    SupplierOrderListView,
)

urlpatterns = [
    path("user/register", RegisterView.as_view(), name="legacy-register"),
    path(
        "user/register/confirm", ConfirmEmailView.as_view(), name="legacy-confirm-email"
    ),
    path("user/login", LoginView.as_view(), name="legacy-login"),
    path("user/details", LegacyUserDetailsView.as_view(), name="legacy-user-details"),
    path("user/contact", LegacyContactView.as_view(), name="legacy-contacts"),
    path(
        "user/password_reset",
        PasswordResetRequestView.as_view(),
        name="legacy-password-reset",
    ),
    path(
        "user/password_reset/confirm",
        PasswordResetConfirmView.as_view(),
        name="legacy-password-reset-confirm",
    ),
    path("categories", LegacyCategoryListView.as_view(), name="legacy-categories"),
    path("shops", LegacyShopListView.as_view(), name="legacy-shops"),
    path("products", ProductListView.as_view(), name="legacy-products"),
    path(
        "products/<int:pk>", ProductDetailView.as_view(), name="legacy-product-detail"
    ),
    path("basket", LegacyBasketView.as_view(), name="legacy-basket"),
    path("order", LegacyOrderView.as_view(), name="legacy-orders"),
    path("partner/update", SupplierImportView.as_view(), name="legacy-partner-update"),
    path(
        "partner/state", LegacySupplierStatusView.as_view(), name="legacy-partner-state"
    ),
    path(
        "partner/orders", SupplierOrderListView.as_view(), name="legacy-partner-orders"
    ),
]
