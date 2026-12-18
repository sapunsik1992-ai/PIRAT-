import re

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import (
    Contact,
    Order,
    OrderItem,
    OrderMessage,
    ProductInfo,
    ProductParameter,
    User,
)


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = [
            "email",
            "password",
            "first_name",
            "last_name",
            "company",
            "position",
        ]

    def validate_password(self, value):
        try:
            validate_password(value, user=User(email=self.initial_data.get("email", "")))
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            is_active=False, user_type=User.UserType.BUYER, **validated_data
        )


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    key = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        exclude = ["user"]


class ProductInfoSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="product.name", read_only=True)
    category = serializers.CharField(source="product.category.name", read_only=True)
    shop = serializers.CharField(source="shop.name", read_only=True)
    parameters = serializers.SerializerMethodField()
    purchase_options = serializers.JSONField(read_only=True)
    coming_soon = serializers.BooleanField(read_only=True)

    class Meta:
        model = ProductInfo
        fields = [
            "id",
            "name",
            "category",
            "shop",
            "model",
            "price",
            "price_rrc",
            "quantity",
            "parameters",
            "purchase_options",
            "coming_soon",
        ]

    def get_parameters(self, instance):
        return {
            item.parameter.name: item.value
            for item in instance.parameters.select_related("parameter")
        }


class OrderItemSerializer(serializers.ModelSerializer):
    product = ProductInfoSerializer(source="product_info", read_only=True)
    line_total = serializers.SerializerMethodField()
    shop_id = serializers.IntegerField(source="product_info.shop_id", read_only=True)
    purchase_option = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product",
            "shop_id",
            "quantity",
            "line_total",
            "purchase_option",
        ]

    def get_line_total(self, instance):
        return instance.product_info.price * instance.quantity

    def get_purchase_option(self, instance):
        if not instance.purchase_option_code:
            return None
        return {
            "code": instance.purchase_option_code,
            "label": instance.purchase_option_label,
            "fulfillment_type": instance.fulfillment_type,
        }


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    contact = ContactSerializer(read_only=True)

    class Meta:
        model = Order
        fields = ["id", "created_at", "state", "contact", "items", "total"]


class BasketItemSerializer(serializers.Serializer):
    product_info_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=10000, default=1)
    purchase_option_code = serializers.CharField(
        max_length=50, required=False, allow_blank=False
    )


class BasketQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=10000)


class ConfirmOrderSerializer(serializers.Serializer):
    contact_id = serializers.IntegerField(min_value=1, required=False)
    contact = serializers.IntegerField(min_value=1, required=False)
    id = serializers.IntegerField(min_value=1, required=False)


class OrderStateSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=Order.State.choices)


class OrderMessageSerializer(serializers.ModelSerializer):
    sender_id = serializers.IntegerField(read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = OrderMessage
        fields = ["id", "sender_id", "is_mine", "text", "created_at"]
        read_only_fields = ["id", "sender_id", "is_mine", "created_at"]

    def get_is_mine(self, instance):
        request = self.context.get("request")
        return request is not None and instance.sender_id == request.user.pk


class CreateOrderMessageSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=4000, trim_whitespace=True)

    def validate_text(self, value):
        if not value:
            raise serializers.ValidationError("Сообщение не может быть пустым.")
        return value


class VerifyOrderCodeSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=10, max_length=11, trim_whitespace=True)

    def validate_code(self, value):
        if not re.fullmatch(
            r"[A-HJ-NP-Z2-9]{5}-?[A-HJ-NP-Z2-9]{5}", value, re.IGNORECASE
        ):
            raise serializers.ValidationError("Введите код из письма в формате XXXXX-XXXXX.")
        return value.replace("-", "").upper()
