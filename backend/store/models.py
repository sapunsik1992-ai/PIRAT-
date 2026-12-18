import secrets
from datetime import timedelta

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Для пользователя требуется email.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("У администратора is_staff должен быть True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("У администратора is_superuser должен быть True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    class UserType(models.TextChoices):
        BUYER = "buyer", "Покупатель"
        SHOP = "shop", "Поставщик"

    username = None
    email = models.EmailField("Электронная почта", unique=True)
    company = models.CharField("Компания", max_length=100, blank=True)
    position = models.CharField("Должность", max_length=100, blank=True)
    user_type = models.CharField(
        "Тип пользователя", max_length=5, choices=UserType.choices, default=UserType.BUYER
    )
    is_active = models.BooleanField("Активен", default=False)
    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class EmailConfirmation(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="email_confirmations"
    )
    key = models.CharField(max_length=64, unique=True, default=secrets.token_urlsafe)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_expired(self):
        return self.created_at < timezone.now() - timedelta(hours=24)


class PasswordResetToken(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="password_reset_tokens"
    )
    key = models.CharField(max_length=64, unique=True, default=secrets.token_urlsafe)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_expired(self):
        return self.created_at < timezone.now() - timedelta(hours=1)


class Shop(models.Model):
    name = models.CharField("Название магазина", max_length=100)
    url = models.URLField("Сайт", blank=True)
    user = models.OneToOneField(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="shop"
    )
    accepts_orders = models.BooleanField("Принимает заказы", default=True)

    def __str__(self):
        return self.name


class Category(models.Model):
    name = models.CharField("Название", max_length=100, unique=True)
    shops = models.ManyToManyField(Shop, related_name="categories", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Категории"

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField("Название товара", max_length=200)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["name", "category"], name="unique_product_in_category"
            )
        ]
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductInfo(models.Model):
    class FulfillmentType(models.TextChoices):
        NEW_ACCOUNT = "new_account", "Новый аккаунт"
        ACTIVATION_KEY = "activation_key", "Ключ активации"
        MANUAL_RENEWAL = "manual_renewal", "Продление на аккаунте покупателя"

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="offers"
    )
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="offers")
    external_id = models.CharField("ID в прайсе магазина", max_length=100)
    model = models.CharField("Модель", max_length=100, blank=True)
    quantity = models.PositiveIntegerField("Количество", default=0)
    price = models.DecimalField("Цена", max_digits=12, decimal_places=2)
    price_rrc = models.DecimalField(
        "Рекомендованная цена", max_digits=12, decimal_places=2
    )
    purchase_options = models.JSONField("Варианты покупки", default=list, blank=True)
    coming_soon = models.BooleanField("Скоро в наличии", default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "external_id"], name="unique_shop_external_product"
            )
        ]

    def __str__(self):
        return f"{self.product} — {self.shop}"


class Parameter(models.Model):
    name = models.CharField("Название характеристики", max_length=100, unique=True)

    def __str__(self):
        return self.name


class ProductParameter(models.Model):
    product_info = models.ForeignKey(
        ProductInfo, on_delete=models.CASCADE, related_name="parameters"
    )
    parameter = models.ForeignKey(Parameter, on_delete=models.CASCADE)
    value = models.CharField("Значение", max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product_info", "parameter"], name="unique_offer_parameter"
            )
        ]


class Contact(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contacts")
    first_name = models.CharField("Имя", max_length=100)
    last_name = models.CharField("Фамилия", max_length=100)
    phone = models.CharField("Телефон", max_length=30)
    city = models.CharField("Город", max_length=100)
    street = models.CharField("Улица", max_length=150)
    house = models.CharField("Дом", max_length=20)
    structure = models.CharField("Корпус", max_length=20, blank=True)
    building = models.CharField("Строение", max_length=20, blank=True)
    apartment = models.CharField("Квартира", max_length=20, blank=True)

    def __str__(self):
        return f"{self.city}, {self.street}, {self.house}"


class Order(models.Model):
    class State(models.TextChoices):
        BASKET = "basket", "Корзина"
        NEW = "new", "Новый"
        CONFIRMED = "confirmed", "Подтверждён"
        ASSEMBLED = "assembled", "Собран"
        SENT = "sent", "Отправлен"
        DELIVERED = "delivered", "Доставлен"
        CANCELED = "canceled", "Отменён"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="orders")
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    state = models.CharField(
        "Статус", max_length=15, choices=State.choices, default=State.BASKET
    )
    contact = models.ForeignKey(
        Contact, on_delete=models.SET_NULL, null=True, blank=True
    )
    verification_code_hash = models.CharField(max_length=128, blank=True, default="")
    verification_code_attempts = models.PositiveSmallIntegerField(default=0)
    verification_code_verified_at = models.DateTimeField(
        "Код проверен", null=True, blank=True
    )

    class Meta:
        ordering = ["-created_at"]

    @property
    def total(self):
        return sum(
            (item.product_info.price * item.quantity for item in self.items.all()), 0
        )


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product_info = models.ForeignKey(
        ProductInfo, on_delete=models.PROTECT, related_name="order_items"
    )
    quantity = models.PositiveIntegerField("Количество")
    purchase_option_code = models.CharField(max_length=50, blank=True, default="")
    purchase_option_label = models.CharField(max_length=100, blank=True, default="")
    fulfillment_type = models.CharField(
        max_length=20,
        choices=ProductInfo.FulfillmentType.choices,
        blank=True,
        default="",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "product_info", "purchase_option_code"],
                name="unique_offer_option_per_order",
            )
        ]


class OrderMessage(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="messages"
    )
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="order_messages")
    sender = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="order_messages"
    )
    text = models.TextField("Сообщение", max_length=4000)
    created_at = models.DateTimeField("Отправлено", auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"Сообщение по заказу #{self.order_id} от {self.sender}"
