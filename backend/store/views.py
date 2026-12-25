import json
import secrets
from collections import defaultdict
from functools import partial
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Contact,
    EmailConfirmation,
    Order,
    OrderItem,
    OrderMessage,
    PasswordResetToken,
    ProductInfo,
    Shop,
    User,
)
from .serializers import (
    BasketItemSerializer,
    BasketQuantitySerializer,
    ConfirmOrderSerializer,
    ContactSerializer,
    CreateOrderMessageSerializer,
    OrderMessageSerializer,
    OrderSerializer,
    OrderStateSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProductInfoSerializer,
    RegistrationSerializer,
    VerifyOrderCodeSerializer,
)
from .services import PriceListError, import_price_list


def _new_order_verification_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(10))
    return code, f"{code[:5]}-{code[5:]}"


def _basket_for(user):
    basket, _ = Order.objects.get_or_create(user=user, state=Order.State.BASKET)
    return basket


def _send_mail_on_commit(subject, message, recipient_list):
    transaction.on_commit(partial(send_mail, subject, message, None, recipient_list))


def _configured_purchase_option(offer, code):
    if not isinstance(offer.purchase_options, list):
        return None
    return next(
        (
            option
            for option in offer.purchase_options
            if isinstance(option, dict)
            and option.get("code") == code
            and isinstance(option.get("label"), str)
            and option.get("fulfillment_type") in ProductInfo.FulfillmentType.values
        ),
        None,
    )


class RegisterView(generics.CreateAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = RegistrationSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        confirmation = EmailConfirmation.objects.create(user=user)
        send_mail(
            "Подтверждение регистрации",
            "Для подтверждения регистрации отправьте POST-запрос "
            "на /api/auth/confirm/ "
            f"с ключом: {confirmation.key}",
            None,
            [user.email],
        )
        if request.path.startswith("/api/v1/"):
            return Response({"Status": True}, status=status.HTTP_201_CREATED)
        return Response(
            {"detail": "Проверьте почту и подтвердите регистрацию."},
            status=status.HTTP_201_CREATED,
        )


class ConfirmEmailView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email")
        key = request.data.get("token") or request.data.get("key")
        if not isinstance(key, str) or not key:
            return Response({"key": "Обязательное поле."}, status=400)
        confirmations = EmailConfirmation.objects.filter(key=key)
        if email:
            confirmations = confirmations.filter(user__email=email)
        confirmation = get_object_or_404(confirmations)
        if confirmation.is_expired:
            confirmation.delete()
            return Response({"detail": "Срок действия ссылки истёк."}, status=400)
        user = confirmation.user
        user.is_active = True
        user.save(update_fields=["is_active"])
        confirmation.delete()
        if request.path.startswith("/api/v1/"):
            return Response({"Status": True})
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key})


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email")
        password = request.data.get("password")
        if not isinstance(email, str) or not isinstance(password, str):
            return Response({"detail": "Укажите email и пароль."}, status=400)
        user = authenticate(request, email=email, password=password)
        if user is None:
            return Response({"detail": "Неверные учётные данные."}, status=400)
        token, _ = Token.objects.get_or_create(user=user)
        if request.path.startswith("/api/v1/"):
            return Response({"Status": True, "Token": token.key})
        return Response({"token": token.key})


class LegacyUserDetailsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.pk,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "company": user.company,
                "position": user.position,
                "contacts": ContactSerializer(user.contacts.all(), many=True).data,
            }
        )

    def post(self, request):
        allowed_fields = {"first_name", "last_name", "email", "company", "position"}
        for field in allowed_fields & request.data.keys():
            setattr(request.user, field, request.data[field])
        password = request.data.get("password")
        if password:
            from django.contrib.auth.password_validation import validate_password

            validate_password(password, user=request.user)
            request.user.set_password(password)
        request.user.save()
        return Response({"Status": True})


class LegacyCategoryListView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from .models import Category

        return Response(
            [
                {"id": row.pk, "name": row.name}
                for row in Category.objects.order_by("name")
            ]
        )


class LegacyShopListView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(
            [
                {"id": row.pk, "name": row.name, "state": row.accepts_orders}
                for row in Shop.objects.order_by("name")
            ]
        )


class LegacyContactView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        contacts = Contact.objects.filter(user=request.user).order_by("pk")
        return Response(ContactSerializer(contacts, many=True).data)

    def post(self, request):
        contact_data = request.data.copy()
        contact_data.setdefault("first_name", "")
        contact_data.setdefault("last_name", "")
        serializer = ContactSerializer(data=contact_data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response({"Status": True}, status=status.HTTP_201_CREATED)

    def put(self, request):
        contact_id = request.data.get("id")
        contact = get_object_or_404(Contact, pk=contact_id, user=request.user)
        serializer = ContactSerializer(contact, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"Status": True})

    def delete(self, request):
        supplied_ids = request.data.get("items", request.data.get("id", ""))
        if isinstance(supplied_ids, str):
            ids = [part.strip() for part in supplied_ids.split(",") if part.strip()]
        elif isinstance(supplied_ids, list):
            ids = supplied_ids
        else:
            ids = []
        deleted_count, _ = Contact.objects.filter(
            user=request.user, pk__in=ids
        ).delete()
        return Response({"Status": True, "Удалено объектов": deleted_count})


class CurrentUserView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "email": request.user.email,
                "user_type": request.user.user_type,
                "is_staff": request.user.is_staff,
            }
        )


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(
            email=serializer.validated_data["email"], is_active=True
        ).first()
        if user:
            PasswordResetToken.objects.filter(user=user).delete()
            reset_token = PasswordResetToken.objects.create(user=user)
            send_mail(
                "Сброс пароля",
                f"Для установки нового пароля отправьте POST-запрос на "
                f"/api/auth/password-reset/confirm/ с ключом: {reset_token.key}",
                None,
                [user.email],
            )
        return Response(
            {"detail": "Если аккаунт существует, инструкция отправлена на почту."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_token = get_object_or_404(
            PasswordResetToken, key=serializer.validated_data["key"]
        )
        if reset_token.is_expired:
            reset_token.delete()
            return Response({"detail": "Срок действия ссылки истёк."}, status=400)
        user = reset_token.user
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        reset_token.delete()
        Token.objects.filter(user=user).delete()
        return Response({"detail": "Пароль успешно изменён."})


class ProductListView(generics.ListAPIView):
    serializer_class = ProductInfoSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = (
            ProductInfo.objects.filter(
                (Q(quantity__gt=0) | Q(coming_soon=True)),
                shop__accepts_orders=True,
            )
            .select_related("product", "product__category", "shop")
            .prefetch_related("parameters__parameter")
        )
        search = self.request.query_params.get("search")
        category = self.request.query_params.get("category")
        shop = self.request.query_params.get("shop")
        if search:
            queryset = queryset.filter(
                Q(product__name__icontains=search)
                | Q(product__category__name__icontains=search)
                | Q(shop__name__icontains=search)
            )
        if category:
            queryset = queryset.filter(product__category__name__iexact=category)
        if shop:
            queryset = queryset.filter(shop__name__icontains=shop)
        return queryset.order_by("product__name", "shop__name", "pk")


class ProductDetailView(generics.RetrieveAPIView):
    queryset = ProductInfo.objects.select_related(
        "product", "product__category", "shop"
    ).prefetch_related("parameters__parameter")
    serializer_class = ProductInfoSerializer
    permission_classes = [permissions.AllowAny]


class BasketView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        basket = _basket_for(request.user)
        return Response(OrderSerializer(basket).data)


class BasketItemView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = BasketItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        offer = get_object_or_404(
            ProductInfo.objects.select_related("shop"),
            pk=serializer.validated_data["product_info_id"],
        )
        if not offer.shop.accepts_orders:
            return Response(
                {"detail": "Магазин временно не принимает заказы."}, status=409
            )
        if offer.coming_soon:
            return Response(
                {"detail": "Товар скоро появится и пока недоступен для заказа."},
                status=status.HTTP_409_CONFLICT,
            )
        purchase_option_code = serializer.validated_data.get("purchase_option_code", "")
        purchase_option = None
        if offer.purchase_options:
            if not purchase_option_code:
                return Response(
                    {"purchase_option_code": "Выберите вариант покупки."}, status=400
                )
            purchase_option = _configured_purchase_option(offer, purchase_option_code)
            if purchase_option is None:
                return Response(
                    {"purchase_option_code": "Выбранный вариант недоступен."},
                    status=400,
                )
        elif purchase_option_code:
            return Response(
                {"purchase_option_code": "У товара нет вариантов покупки."},
                status=400,
            )
        basket = _basket_for(request.user)
        amount = serializer.validated_data["quantity"]
        item, created = OrderItem.objects.get_or_create(
            order=basket,
            product_info=offer,
            purchase_option_code=purchase_option_code,
            defaults={
                "quantity": amount,
                "purchase_option_label": (
                    purchase_option["label"] if purchase_option else ""
                ),
                "fulfillment_type": (
                    purchase_option["fulfillment_type"] if purchase_option else ""
                ),
            },
        )
        if not created:
            item.quantity += amount
            item.save(update_fields=["quantity"])
        return Response(OrderSerializer(basket).data, status=201)

    def patch(self, request, item_id):
        serializer = BasketQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = get_object_or_404(
            OrderItem,
            pk=item_id,
            order__user=request.user,
            order__state=Order.State.BASKET,
        )
        if item.product_info.coming_soon:
            return Response(
                {"detail": "Товар скоро появится и пока недоступен для заказа."},
                status=status.HTTP_409_CONFLICT,
            )
        item.quantity = serializer.validated_data["quantity"]
        item.save(update_fields=["quantity"])
        return Response(OrderSerializer(item.order).data)

    def delete(self, request, item_id):
        item = get_object_or_404(
            OrderItem,
            pk=item_id,
            order__user=request.user,
            order__state=Order.State.BASKET,
        )
        basket = item.order
        item.delete()
        return Response(OrderSerializer(basket).data)


class ContactListView(generics.ListCreateAPIView):
    serializer_class = ContactSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Contact.objects.filter(user=self.request.user).order_by("pk")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ContactDetailView(generics.DestroyAPIView):
    serializer_class = ContactSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Contact.objects.filter(user=self.request.user)


class ConfirmOrderView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = ConfirmOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        legacy_basket_id = serializer.validated_data.get("id")
        contact_id = serializer.validated_data.get(
            "contact_id", serializer.validated_data.get("contact")
        )
        if legacy_basket_id is not None:
            basket_id = (
                Order.objects.filter(user=request.user, state=Order.State.BASKET)
                .values_list("pk", flat=True)
                .first()
            )
            if basket_id != legacy_basket_id:
                return Response({"detail": "Корзина не найдена."}, status=404)
        contact = (
            get_object_or_404(Contact, pk=contact_id, user=request.user)
            if contact_id is not None
            else None
        )
        basket = get_object_or_404(
            Order.objects.select_for_update().prefetch_related(
                Prefetch(
                    "items",
                    queryset=OrderItem.objects.select_related(
                        "product_info__shop", "product_info__product"
                    ),
                )
            ),
            user=request.user,
            state=Order.State.BASKET,
        )
        items = list(basket.items.all())
        if not items:
            return Response({"detail": "Корзина пуста."}, status=400)
        for item in items:
            offer = item.product_info
            if offer.coming_soon:
                return Response(
                    {
                        "detail": (
                            f"Товар «{offer.product.name}» скоро появится и "
                            "пока недоступен для заказа."
                        )
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            selected_option = (
                _configured_purchase_option(offer, item.purchase_option_code)
                if item.purchase_option_code
                else None
            )
            if offer.purchase_options and selected_option is None:
                return Response(
                    {
                        "detail": (
                            f"Выбранный вариант товара «{offer.product.name}» "
                            "больше недоступен. Удалите его из корзины "
                            "и выберите снова."
                        )
                    },
                    status=409,
                )
            if not offer.purchase_options and item.purchase_option_code:
                return Response(
                    {
                        "detail": (
                            f"Вариант товара «{offer.product.name}» больше недоступен. "
                            "Удалите его из корзины и выберите снова."
                        )
                    },
                    status=409,
                )
        for item in items:
            # Блокируем предложение при проверке остатков и их обновлении.
            offer = ProductInfo.objects.select_for_update().get(pk=item.product_info_id)
            if not offer.shop.accepts_orders:
                return Response(
                    {
                        "detail": (
                            f"Магазин «{offer.shop.name}» временно не принимает заказы."
                        )
                    },
                    status=409,
                )
            if item.quantity > offer.quantity:
                return Response(
                    {
                        "detail": (
                            f"Недостаточно товара «{offer.product.name}» на складе."
                        )
                    },
                    status=409,
                )
            offer.quantity -= item.quantity
            offer.save(update_fields=["quantity"])
        verification_code, formatted_code = _new_order_verification_code()
        basket.contact = contact
        basket.state = Order.State.NEW
        basket.verification_code_hash = make_password(verification_code)
        basket.verification_code_attempts = 0
        basket.verification_code_verified_at = None
        basket.save(
            update_fields=[
                "contact",
                "state",
                "verification_code_hash",
                "verification_code_attempts",
                "verification_code_verified_at",
            ]
        )

        supplier_items = defaultdict(list)
        for item in items:
            supplier_items[item.product_info.shop].append(item)
        for shop, shop_items in supplier_items.items():
            if shop.user and shop.user.email:
                lines = "\n".join(
                    (
                        f"{item.product_info.product.name}"
                        + (
                            f" — {item.purchase_option_label}"
                            if item.purchase_option_label
                            else ""
                        )
                        + f": {item.quantity} шт."
                    )
                    for item in shop_items
                )
                _send_mail_on_commit(
                    f"Накладная по заказу #{basket.pk}",
                    f"Покупатель: {request.user.email}\n{lines}",
                    [shop.user.email],
                )
        invoice_lines = "\n".join(
            (
                f"{item.product_info.product.name}"
                + (
                    f" ({item.purchase_option_label})"
                    if item.purchase_option_label
                    else ""
                )
                + f" — {item.product_info.shop.name}: "
                + f"{item.quantity} шт. × {item.product_info.price} руб."
            )
            for item in items
        )
        contact_details = (
            f"Адрес: {contact.city}, {contact.street}, {contact.house}"
            if contact
            else f"Цифровая доставка: {request.user.email}"
        )
        chat_delivery_guidance = []
        for item in items:
            product_name = item.product_info.product.name
            if item.fulfillment_type == ProductInfo.FulfillmentType.MANUAL_RENEWAL:
                guidance = (
                    "продавец отправит инструкции; вход и действия в аккаунте "
                    "вы выполняете самостоятельно"
                )
            elif item.fulfillment_type == ProductInfo.FulfillmentType.NEW_ACCOUNT:
                guidance = "продавец передаст данные готового аккаунта в чате"
            elif item.fulfillment_type == ProductInfo.FulfillmentType.ACTIVATION_KEY:
                guidance = "продавец передаст ключ и инструкцию в чате"
            else:
                guidance = "продавец сообщит дальнейшие шаги в чате"
            chat_delivery_guidance.append(f"{product_name}: {guidance}.")
        chat_delivery_text = "\n".join(chat_delivery_guidance)
        _send_mail_on_commit(
            f"Накладная по заказу #{basket.pk}",
            f"Покупатель: {request.user.email}\n"
            f"{contact_details}\n"
            f"{invoice_lines}\nИтого: {basket.total} руб.",
            [settings.ORDER_ADMIN_EMAIL],
        )
        _send_mail_on_commit(
            f"Заказ #{basket.pk} принят",
            f"Вы оформили заказ #{basket.pk}.\n"
            f"Товары:\n{invoice_lines}\n"
            f"Итого: {basket.total} руб.\n"
            "Онлайн-оплата пока не подключена.\n\n"
            "Дальнейшие шаги:\n"
            f"{chat_delivery_text}\n\n"
            f"Код подтверждения заказа: {formatted_code}\n\n"
            "Чтобы продавец начал обработку, войдите на сайт, откройте "
            "«Мои заказы» и перейдите в чат этого заказа. Отправьте продавцу "
            "код из письма. После проверки кода продавец продолжит общение "
            "согласно шагам выше.\n\n"
            "Не отправляйте в чате пароли, коды входа или 2FA, ключи сессии/API "
            "и платёжные данные.",
            [request.user.email],
        )
        return Response(OrderSerializer(basket).data, status=201)


class OrderListView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .exclude(state=Order.State.BASKET)
            .select_related("contact")
            .prefetch_related(
                "items__product_info__product__category",
                "items__product_info__shop",
                "items__product_info__parameters__parameter",
            )
        )


class LegacyOrderView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        orders = (
            Order.objects.filter(user=request.user)
            .exclude(state=Order.State.BASKET)
            .select_related("contact")
            .prefetch_related(
                "items__product_info__product__category",
                "items__product_info__shop",
                "items__product_info__parameters__parameter",
            )
        )
        return Response(OrderSerializer(orders, many=True).data)

    def post(self, request):
        return ConfirmOrderView().post(request)


class LegacyBasketView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        basket = _basket_for(request.user)
        return Response([OrderSerializer(basket).data])

    def post(self, request):
        rows = self._items(request.data.get("items"))
        if rows is None:
            return Response(
                {"Status": False, "Errors": "Неверный формат items."}, status=400
            )
        basket = _basket_for(request.user)
        for row in rows:
            product_info_id = row.get(
                "product_info_id", row.get("product_info", row.get("id"))
            )
            item_data = {
                "product_info_id": product_info_id,
                "quantity": row.get("quantity", 1),
            }
            option_code = row.get("purchase_option_code")
            if option_code:
                item_data["purchase_option_code"] = option_code
            serializer = BasketItemSerializer(data=item_data)
            serializer.is_valid(raise_exception=True)
            values = serializer.validated_data
            offer = get_object_or_404(
                ProductInfo.objects.select_related("shop"), pk=values["product_info_id"]
            )
            if not offer.shop.accepts_orders or offer.coming_soon:
                return Response(
                    {"Status": False, "Errors": "Товар сейчас недоступен."}, status=409
                )
            option_code = values.get("purchase_option_code", "")
            option = (
                _configured_purchase_option(offer, option_code) if option_code else None
            )
            if (offer.purchase_options and option is None) or (
                not offer.purchase_options and option_code
            ):
                return Response(
                    {"Status": False, "Errors": "Выбранный вариант недоступен."},
                    status=400,
                )
            item, created = OrderItem.objects.get_or_create(
                order=basket,
                product_info=offer,
                purchase_option_code=option_code,
                defaults={
                    "quantity": values["quantity"],
                    "purchase_option_label": option["label"] if option else "",
                    "fulfillment_type": option["fulfillment_type"] if option else "",
                },
            )
            if not created:
                item.quantity += values["quantity"]
                item.save(update_fields=["quantity"])
        return Response({"Status": True, "basket": OrderSerializer(basket).data})

    def put(self, request):
        rows = self._items(request.data.get("items"))
        if rows is None:
            return Response(
                {"Status": False, "Errors": "Неверный формат items."}, status=400
            )
        basket = _basket_for(request.user)
        for row in rows:
            item_id = row.get("id")
            serializer = BasketQuantitySerializer(
                data={"quantity": row.get("quantity")}
            )
            serializer.is_valid(raise_exception=True)
            item = get_object_or_404(OrderItem, pk=item_id, order=basket)
            if item.product_info.coming_soon:
                return Response(
                    {"Status": False, "Errors": "Товар сейчас недоступен."}, status=409
                )
            item.quantity = serializer.validated_data["quantity"]
            item.save(update_fields=["quantity"])
        return Response({"Status": True, "basket": OrderSerializer(basket).data})

    def delete(self, request):
        values = request.data.get("items", "")
        if isinstance(values, str):
            item_ids = [value.strip() for value in values.split(",") if value.strip()]
        elif isinstance(values, list):
            item_ids = values
        else:
            item_ids = []
        basket = _basket_for(request.user)
        deleted_count, _ = OrderItem.objects.filter(
            order=basket, pk__in=item_ids
        ).delete()
        return Response({"Status": True, "Удалено объектов": deleted_count})

    @staticmethod
    def _items(value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return None
        if not isinstance(value, list) or not all(
            isinstance(row, dict) for row in value
        ):
            return None
        return value


class OrderDetailView(generics.RetrieveAPIView):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .exclude(state=Order.State.BASKET)
            .select_related("contact")
            .prefetch_related(
                "items__product_info__product__category",
                "items__product_info__shop",
                "items__product_info__parameters__parameter",
            )
        )


class OrderMessagesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _order_for_participant(self, request, order_id, shop_id):
        order_queryset = Order.objects.filter(
            pk=order_id,
            items__product_info__shop_id=shop_id,
        ).exclude(state=Order.State.BASKET)
        if not request.user.is_staff:
            order_queryset = order_queryset.filter(
                Q(user=request.user) | Q(items__product_info__shop__user=request.user)
            )
        return get_object_or_404(order_queryset.distinct())

    def get(self, request, order_id, shop_id):
        order = self._order_for_participant(request, order_id, shop_id)
        messages = OrderMessage.objects.filter(
            order=order, shop_id=shop_id
        ).select_related("sender")
        return Response(
            OrderMessageSerializer(
                messages, many=True, context={"request": request}
            ).data
        )

    def post(self, request, order_id, shop_id):
        order = self._order_for_participant(request, order_id, shop_id)
        if (
            (request.user.user_type == User.UserType.SHOP or request.user.is_staff)
            and order.verification_code_hash
            and order.verification_code_verified_at is None
        ):
            return Response(
                {"detail": "Сначала проверьте код подтверждения заказа."},
                status=status.HTTP_409_CONFLICT,
            )
        serializer = CreateOrderMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = OrderMessage.objects.create(
            order=order,
            shop_id=shop_id,
            sender=request.user,
            text=serializer.validated_data["text"],
        )
        return Response(
            OrderMessageSerializer(message, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class VerifyOrderCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    max_attempts = 10

    @transaction.atomic
    def post(self, request, order_id, shop_id):
        shop = get_object_or_404(Shop, pk=shop_id)
        if not request.user.is_staff:
            if request.user.user_type != User.UserType.SHOP:
                return Response(
                    {"detail": "Только продавец может проверить код."}, status=403
                )
            if shop.user_id != request.user.pk:
                return Response({"detail": "Магазин не найден."}, status=403)

        order = get_object_or_404(
            Order.objects.select_for_update()
            .filter(
                pk=order_id,
                items__product_info__shop=shop,
            )
            .exclude(state=Order.State.BASKET)
            .distinct()
        )
        if order.verification_code_verified_at is not None:
            return Response({"verified": True})
        if not order.verification_code_hash:
            return Response(
                {"detail": "Для этого заказа код подтверждения не задан."},
                status=status.HTTP_409_CONFLICT,
            )
        if order.verification_code_attempts >= self.max_attempts:
            return Response(
                {"detail": "Превышено число попыток проверки кода."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        serializer = VerifyOrderCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not check_password(
            serializer.validated_data["code"], order.verification_code_hash
        ):
            order.verification_code_attempts += 1
            order.save(update_fields=["verification_code_attempts"])
            return Response(
                {"detail": "Код не совпадает. Проверьте сообщение покупателя."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.verification_code_hash = ""
        order.verification_code_verified_at = timezone.now()
        order.save(
            update_fields=[
                "verification_code_hash",
                "verification_code_verified_at",
            ]
        )
        return Response({"verified": True})


class OrderStateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, order_id):
        if not request.user.is_staff:
            return Response({"detail": "Недостаточно прав."}, status=403)
        order = get_object_or_404(Order, pk=order_id)
        serializer = OrderStateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order.state = serializer.validated_data["state"]
        order.save(update_fields=["state"])
        return Response(OrderSerializer(order).data)


class SupplierStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _shop(self, user):
        if user.user_type != User.UserType.SHOP:
            return None
        return getattr(user, "shop", None)

    def get(self, request):
        shop = self._shop(request.user)
        if shop is None:
            return Response({"detail": "Профиль поставщика не найден."}, status=403)
        return Response({"accepts_orders": shop.accepts_orders})

    def patch(self, request):
        shop = self._shop(request.user)
        if shop is None:
            return Response({"detail": "Профиль поставщика не найден."}, status=403)
        accepts_orders = request.data.get("accepts_orders")
        if not isinstance(accepts_orders, bool):
            return Response({"accepts_orders": "Передайте true или false."}, status=400)
        shop.accepts_orders = accepts_orders
        shop.save(update_fields=["accepts_orders"])
        return Response({"accepts_orders": shop.accepts_orders})


class LegacySupplierStatusView(SupplierStatusView):
    def post(self, request):
        shop = self._shop(request.user)
        if shop is None:
            return Response({"detail": "Профиль поставщика не найден."}, status=403)
        value = request.data.get("state")
        if isinstance(value, bool):
            accepts_orders = value
        elif isinstance(value, str) and value.lower() in {"true", "1", "on", "yes"}:
            accepts_orders = True
        elif isinstance(value, str) and value.lower() in {"false", "0", "off", "no"}:
            accepts_orders = False
        else:
            return Response(
                {"detail": "Передайте state как true или false."}, status=400
            )
        shop.accepts_orders = accepts_orders
        shop.save(update_fields=["accepts_orders"])
        return Response({"Status": True})


class SupplierImportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.user.user_type != User.UserType.SHOP:
            return Response({"detail": "Только для поставщиков."}, status=403)
        shop = getattr(request.user, "shop", None)
        if shop is None:
            return Response({"detail": "Профиль поставщика не найден."}, status=403)
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None and request.data.get("url"):
            try:
                uploaded_file = self._download_price_list(request.data["url"])
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=400)
        if uploaded_file is None:
            return Response(
                {"file": "Загрузите YAML-файл прайса или передайте допустимый URL."},
                status=400,
            )
        try:
            with transaction.atomic():
                import_price_list(shop, uploaded_file)
        except PriceListError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({"detail": "Прайс успешно обновлён."})

    @staticmethod
    def _download_price_list(url):
        from django.core.files.uploadedfile import SimpleUploadedFile

        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {
            "raw.githubusercontent.com",
            "github.com",
        }:
            raise ValueError("Для URL-импорта используйте HTTPS-ссылку на GitHub.")

        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, new_url):
                return None

        opener = build_opener(NoRedirect)
        request = Request(url, headers={"User-Agent": "Pirat-Diploma-Importer/1.0"})
        try:
            with opener.open(request, timeout=10) as response:
                content = response.read(1_000_001)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise ValueError("Не удалось получить прайс по указанной ссылке.") from exc
        if len(content) > 1_000_000:
            raise ValueError("Файл прайса не должен превышать 1 МБ.")
        return SimpleUploadedFile("price.yaml", content, content_type="text/yaml")


class SupplierOrderListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if request.user.is_staff:
            shops = list(Shop.objects.all().order_by("pk"))
        elif request.user.user_type == User.UserType.SHOP:
            shop = getattr(request.user, "shop", None)
            if shop is None:
                return Response({"detail": "Профиль поставщика не найден."}, status=403)
            shops = [shop]
        else:
            return Response({"detail": "Только для поставщиков."}, status=403)

        shops_by_id = {shop.pk: shop for shop in shops}
        orders = (
            Order.objects.filter(items__product_info__shop_id__in=shops_by_id)
            .exclude(state=Order.State.BASKET)
            .distinct()
            .prefetch_related(
                "items__product_info__product",
                "items__product_info__shop",
            )
        )
        results = []
        for order in orders:
            items_by_shop = defaultdict(list)
            for item in order.items.all():
                if item.product_info.shop_id in shops_by_id:
                    items_by_shop[item.product_info.shop_id].append(item)

            for shop_id, items in items_by_shop.items():
                shop = shops_by_id[shop_id]
                results.append(
                    {
                        "id": order.id,
                        "created_at": order.created_at,
                        "state": order.state,
                        "shop_id": shop.id,
                        "shop": shop.name,
                        "customer": order.user.email,
                        "verification_required": bool(
                            order.verification_code_hash
                            or order.verification_code_verified_at
                        ),
                        "verification_code_verified": (
                            order.verification_code_verified_at is not None
                        ),
                        "items": [
                            {
                                "product": item.product_info.product.name,
                                "quantity": item.quantity,
                                "price": item.product_info.price,
                                "purchase_option": (
                                    {
                                        "code": item.purchase_option_code,
                                        "label": item.purchase_option_label,
                                        "fulfillment_type": item.fulfillment_type,
                                    }
                                    if item.purchase_option_code
                                    else None
                                ),
                            }
                            for item in items
                        ],
                        "total": sum(
                            item.product_info.price * item.quantity for item in items
                        ),
                    }
                )
        return Response(results)
