from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    Category,
    Contact,
    EmailConfirmation,
    Order,
    OrderItem,
    OrderMessage,
    Parameter,
    PasswordResetToken,
    Product,
    ProductInfo,
    ProductParameter,
    Shop,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "user_type", "is_staff"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Личные данные", {"fields": ("first_name", "last_name")}),
        ("Права", {"fields": ("user_type", "is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
    )
    add_fieldsets = (
        (None, {"classes": ["wide"], "fields": ("email", "password1", "password2")}),
    )
    search_fields = ["email"]
    filter_horizontal = ["groups", "user_permissions"]


admin.site.register(
    [
        Shop,
        Category,
        Product,
        ProductInfo,
        Parameter,
        ProductParameter,
        Contact,
        Order,
        OrderItem,
        OrderMessage,
        EmailConfirmation,
        PasswordResetToken,
    ]
)
