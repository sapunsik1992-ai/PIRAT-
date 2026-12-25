from io import BytesIO, StringIO, TextIOWrapper
from unittest.mock import patch

from config.email_backend import ReadableConsoleEmailBackend
from django.conf import settings
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.mail import EmailMessage
from django.core.management import call_command
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import (
    Category,
    Contact,
    Order,
    OrderItem,
    OrderMessage,
    Product,
    ProductInfo,
    Shop,
    User,
)


class StoreApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.buyer = User.objects.create_user(
            email="buyer@example.com", password="StrongPassword123", is_active=True
        )
        self.buyer_token = Token.objects.create(user=self.buyer)
        self.shop_user = User.objects.create_user(
            email="shop@example.com",
            password="StrongPassword123",
            user_type=User.UserType.SHOP,
            is_active=True,
        )
        self.shop = Shop.objects.create(name="Магазин", user=self.shop_user)

    def confirm_order(self, payload=None, client=None):
        with self.captureOnCommitCallbacks(execute=True):
            return (client or self.client).post(
                "/api/orders/confirm/", payload or {}, format="json"
            )

    def test_private_api_endpoints_require_authentication(self):
        for path in (
            "/api/basket/",
            "/api/contacts/",
            "/api/orders/",
            "/api/auth/me/",
            "/api/supplier/status/",
            "/api/supplier/orders/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_current_user_endpoint_returns_role_and_staff_status(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)

        self.client.force_authenticate(self.buyer)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            {
                "email": self.buyer.email,
                "user_type": User.UserType.BUYER,
                "is_staff": False,
            },
        )

        self.client.force_authenticate(self.shop_user)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user_type"], User.UserType.SHOP)
        self.assertFalse(response.data["is_staff"])

        admin = User.objects.create_superuser(
            email="admin@example.com", password="StrongPassword123"
        )
        self.client.force_authenticate(admin)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user_type"], User.UserType.BUYER)
        self.assertTrue(response.data["is_staff"])

    def test_demo_catalog_command_is_idempotent(self):
        user_count = User.objects.count()

        output = StringIO()
        call_command("load_demo_catalog", stdout=output)
        self.assertIn("Loaded 5 demo products", output.getvalue())
        first_offer = ProductInfo.objects.get(external_id="claude-pro")
        shop = first_offer.shop
        self.assertEqual(shop.name, "Демо-магазин")
        self.assertEqual(ProductInfo.objects.filter(shop=shop).count(), 5)

        call_command("load_demo_catalog", stdout=StringIO())
        self.assertEqual(ProductInfo.objects.filter(shop=shop).count(), 5)
        self.assertEqual(User.objects.count(), user_count)

    def test_demo_account_command_creates_and_resets_public_test_accounts(self):
        call_command("seed_demo_accounts", stdout=StringIO())
        self.assertEqual(
            User.objects.filter(
                email__in=(
                    "buyer-demo@example.test",
                    "buyer-two@example.test",
                    "admin@example.com",
                )
            ).count(),
            3,
        )

        for email in ("buyer-demo@example.test", "buyer-two@example.test"):
            buyer = User.objects.get(email=email)
            self.assertTrue(buyer.check_password("DemoBuyer123!"))
            self.assertTrue(buyer.is_active)
            self.assertFalse(buyer.is_staff)
            self.assertFalse(buyer.is_superuser)

        admin = User.objects.get(email="admin@example.com")
        self.assertTrue(admin.check_password("Admin"))
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)

        admin.set_password("temporary-password")
        admin.save(update_fields=["password"])
        call_command("seed_demo_accounts", stdout=StringIO())
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Admin"))

    def test_registration_requires_email_confirmation_before_login(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "email": "new@example.com",
                "password": "StrongPassword123",
                "first_name": "Иван",
                "last_name": "Иванов",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            self.client.post(
                "/api/auth/login/",
                {"email": "new@example.com", "password": "StrongPassword123"},
                format="json",
            ).status_code,
            400,
        )
        key = mail.outbox[0].body.rsplit(" ", 1)[-1]
        confirmed = self.client.post("/api/auth/confirm/", {"key": key}, format="json")
        self.assertEqual(confirmed.status_code, 200)
        self.assertTrue(confirmed.data["token"])

    def test_netology_legacy_auth_and_profile_contract(self):
        registered = self.client.post(
            "/api/v1/user/register",
            {
                "email": "legacy@example.com",
                "password": "StrongPassword123",
                "first_name": "Анна",
                "last_name": "Петрова",
                "company": "Учебная компания",
                "position": "Покупатель",
            },
            format="multipart",
        )
        self.assertEqual(registered.status_code, 201)
        self.assertEqual(registered.data, {"Status": True})
        key = mail.outbox[-1].body.rsplit(" ", 1)[-1]

        confirmed = self.client.post(
            "/api/v1/user/register/confirm",
            {"email": "legacy@example.com", "token": key},
            format="multipart",
        )
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.data, {"Status": True})

        login = self.client.post(
            "/api/v1/user/login",
            {"email": "legacy@example.com", "password": "StrongPassword123"},
            format="multipart",
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.data["Token"])
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {login.data['Token']}")
        profile = self.client.get("/api/v1/user/details")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["company"], "Учебная компания")
        self.assertEqual(profile.data["position"], "Покупатель")

    def test_netology_legacy_contact_and_basket_contract(self):
        self.client.force_authenticate(self.buyer)
        contact_data = {
            "first_name": "Иван",
            "last_name": "Иванов",
            "phone": "+79990000000",
            "city": "Москва",
            "street": "Учебная",
            "house": "2",
        }
        created_contact = self.client.post(
            "/api/v1/user/contact", contact_data, format="multipart"
        )
        self.assertEqual(created_contact.status_code, 201)
        self.assertEqual(self.client.get("/api/v1/user/contact").status_code, 200)

        category = Category.objects.create(name="Legacy")
        product = Product.objects.create(name="Учебный товар", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="legacy-1",
            quantity=2,
            price=100,
            price_rrc=120,
        )
        added = self.client.post(
            "/api/v1/basket",
            {"items": '[{"id": %s, "quantity": 1}]' % offer.pk},
            format="multipart",
        )
        self.assertEqual(added.status_code, 200)
        basket = Order.objects.get(user=self.buyer, state=Order.State.BASKET)
        item = basket.items.get()
        self.assertEqual(item.product_info_id, offer.pk)
        removed = self.client.delete(
            "/api/v1/basket", {"items": str(item.pk)}, format="multipart"
        )
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(basket.items.exists())

    def test_netology_legacy_supplier_state_and_order_route(self):
        self.client.force_authenticate(self.shop_user)
        changed = self.client.post(
            "/api/v1/partner/state", {"state": "false"}, format="multipart"
        )
        self.assertEqual(changed.status_code, 200)
        self.shop.refresh_from_db()
        self.assertFalse(self.shop.accepts_orders)

        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get("/api/v1/order").status_code, 200)

    def test_netology_legacy_partner_import_accepts_price_url(self):
        self.client.force_authenticate(self.shop_user)
        contents = b"""shop: Source shop
categories:
  - id: 1
    name: Accessories
goods:
  - id: 10
    category: 1
    model: sample/model
    name: Sample item
    price: 10
    price_rrc: 12
    quantity: 3
    parameters:
      Color: Blue
"""
        file = SimpleUploadedFile("shop1.yaml", contents, "text/yaml")
        url = "https://raw.githubusercontent.com/netology-code/python-final-diplom/master/data/shop1.yaml"
        with patch(
            "store.views.SupplierImportView._download_price_list", return_value=file
        ) as download:
            response = self.client.post(
                "/api/v1/partner/update", {"url": url}, format="multipart"
            )
        self.assertEqual(response.status_code, 200)
        download.assert_called_once_with(url)
        self.assertTrue(
            ProductInfo.objects.filter(shop=self.shop, external_id="10").exists()
        )

    def test_development_email_backend_prints_unicode_body_readably(self):
        output = StringIO()
        backend = ReadableConsoleEmailBackend(stream=output)
        backend.send_messages(
            [
                EmailMessage(
                    subject="Подтверждение регистрации",
                    body="Для продолжения используйте ключ: test-key-123",
                    to=["buyer@example.com"],
                )
            ]
        )
        self.assertIn(
            "Для продолжения используйте ключ: test-key-123", output.getvalue()
        )

    def test_development_email_backend_handles_windows_console_encoding(self):
        output = BytesIO()
        stream = TextIOWrapper(output, encoding="cp1251")
        backend = ReadableConsoleEmailBackend(stream=stream)
        backend.send_messages(
            [
                EmailMessage(
                    subject="Заказ принят",
                    body="Сумма: 1 990 ₽ × 1",
                    to=["buyer@example.com"],
                )
            ]
        )
        rendered = output.getvalue().decode("cp1251")
        self.assertIn("Заказ принят", rendered)
        self.assertIn(r"\u20bd", rendered)
        self.assertIn(r"\xd7", rendered)

    def test_password_reset_changes_password_and_revokes_old_token(self):
        requested = self.client.post(
            "/api/auth/password-reset/",
            {"email": self.buyer.email},
            format="json",
        )
        self.assertEqual(requested.status_code, 200)
        key = mail.outbox[0].body.rsplit(" ", 1)[-1]
        reset = self.client.post(
            "/api/auth/password-reset/confirm/",
            {"key": key, "password": "AnotherStrongPassword456"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200)
        self.assertFalse(Token.objects.filter(key=self.buyer_token.key).exists())
        self.assertEqual(
            self.client.post(
                "/api/auth/login/",
                {"email": self.buyer.email, "password": "AnotherStrongPassword456"},
                format="json",
            ).status_code,
            200,
        )

    def test_supplier_import_updates_catalog_and_product_attributes(self):
        self.client.force_authenticate(self.shop_user)
        contents = """shop: Supplier
categories:
  - id: 1
    name: AI subscriptions
goods:
  - id: 10
    name: Assistant Pro
    category: 1
    model: monthly
    price: 1250
    price_rrc: 1500
    quantity: 3
    purchase_options:
      - code: new-account
        label: Новый аккаунт с подпиской
        fulfillment_type: new_account
      - code: activation-key
        label: Ключ с инструкцией
        fulfillment_type: activation_key
      - code: self-service-renewal
        label: Продление на аккаунте покупателя
        fulfillment_type: manual_renewal
    parameters:
      period: 1 month
"""
        uploaded = SimpleUploadedFile(
            "price.yaml", contents.encode("utf-8"), "text/yaml"
        )
        response = self.client.post(
            "/api/supplier/import/", {"file": uploaded}, format="multipart"
        )
        self.assertEqual(response.status_code, 200)
        offer = ProductInfo.objects.get(shop=self.shop, external_id="10")
        self.assertEqual(
            offer.parameters.get(parameter__name="period").value, "1 month"
        )
        self.assertEqual(
            offer.purchase_options,
            [
                {
                    "code": "new-account",
                    "label": "Новый аккаунт с подпиской",
                    "fulfillment_type": "new_account",
                },
                {
                    "code": "activation-key",
                    "label": "Ключ с инструкцией",
                    "fulfillment_type": "activation_key",
                },
                {
                    "code": "self-service-renewal",
                    "label": "Продление на аккаунте покупателя",
                    "fulfillment_type": "manual_renewal",
                },
            ],
        )
        product_response = self.client.get("/api/products/?search=Assistant")
        self.assertEqual(product_response.data["results"][0]["shop"], "Магазин")
        self.assertEqual(
            product_response.data["results"][0]["purchase_options"],
            offer.purchase_options,
        )
        self.assertIn(
            "manual_renewal",
            {option["fulfillment_type"] for option in offer.purchase_options},
        )

    def test_coming_soon_offer_is_visible_but_cannot_be_ordered(self):
        self.client.force_authenticate(self.shop_user)
        imported = self.client.post(
            "/api/supplier/import/",
            {
                "file": SimpleUploadedFile(
                    "coming-soon.yaml",
                    b"""categories:
  - id: 1
    name: Digital goods
goods:
  - id: 1
    name: Upcoming plan
    category: 1
    price: 500
    price_rrc: 500
    quantity: 0
    coming_soon: true
""",
                    "text/yaml",
                )
            },
            format="multipart",
        )
        self.assertEqual(imported.status_code, 200)
        offer = ProductInfo.objects.get(shop=self.shop, external_id="1")
        self.assertEqual(offer.quantity, 0)
        self.assertTrue(offer.coming_soon)

        catalog = self.client.get("/api/products/?search=Upcoming")
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual(len(catalog.data["results"]), 1)
        self.assertTrue(catalog.data["results"][0]["coming_soon"])

        self.client.force_authenticate(self.buyer)
        cannot_add = self.client.post(
            "/api/basket/items/",
            {"product_info_id": offer.pk, "quantity": 1},
            format="json",
        )
        self.assertEqual(cannot_add.status_code, 409)

        basket = Order.objects.create(user=self.buyer, state=Order.State.BASKET)
        OrderItem.objects.create(order=basket, product_info=offer, quantity=1)
        cannot_confirm = self.confirm_order()
        self.assertEqual(cannot_confirm.status_code, 409)
        offer.refresh_from_db()
        self.assertEqual(offer.quantity, 0)

    def test_buyer_can_confirm_order_and_supplier_sees_only_its_items(self):
        self.client.force_authenticate(self.shop_user)
        self.client.post(
            "/api/supplier/import/",
            {
                "file": SimpleUploadedFile(
                    "price.yaml",
                    """categories:
  - id: 1
    name: AI
goods:
  - id: 1
    name: Plan
    category: 1
    price: 100
    price_rrc: 120
    quantity: 5
    parameters:
      инструкция по активации: Активируйте подписку в личном кабинете.
""".encode("utf-8"),
                    "text/yaml",
                )
            },
            format="multipart",
        )
        offer = ProductInfo.objects.get(shop=self.shop)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.post(
                "/api/basket/items/",
                {"product_info_id": offer.id, "quantity": 2},
                format="json",
            ).status_code,
            201,
        )
        confirmation = self.confirm_order()
        self.assertEqual(confirmation.status_code, 201)
        self.assertEqual(confirmation.data["items"][0]["shop_id"], self.shop.pk)
        order = Order.objects.get(user=self.buyer)
        self.assertEqual(order.state, Order.State.NEW)
        self.assertEqual(offer.__class__.objects.get(pk=offer.pk).quantity, 3)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(mail.outbox[1].subject, f"Накладная по заказу #{order.pk}")
        self.assertIn("Цифровая доставка", mail.outbox[1].body)
        self.assertIn("Код подтверждения заказа", mail.outbox[2].body)
        self.assertIn("чат этого заказа", mail.outbox[2].body)

        self.client.force_authenticate(self.shop_user)
        supplier_orders = self.client.get("/api/supplier/orders/")
        self.assertEqual(supplier_orders.status_code, 200)
        self.assertEqual(supplier_orders.data[0]["shop_id"], self.shop.pk)
        self.assertEqual(supplier_orders.data[0]["items"][0]["product"], "Plan")

    def test_email_failure_does_not_undo_confirmed_order(self):
        category = Category.objects.create(name="Цифровые товары")
        product = Product.objects.create(name="План", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="email-failure",
            quantity=1,
            price=100,
            price_rrc=120,
        )
        order = Order.objects.create(user=self.buyer, state=Order.State.BASKET)
        OrderItem.objects.create(order=order, product_info=offer, quantity=1)
        self.client.force_authenticate(self.buyer)

        with patch("store.views.send_mail", side_effect=RuntimeError("SMTP timeout")):
            with self.assertRaisesRegex(RuntimeError, "SMTP timeout"):
                self.confirm_order()

        order.refresh_from_db()
        offer.refresh_from_db()
        self.assertEqual(order.state, Order.State.NEW)
        self.assertEqual(offer.quantity, 0)

    def test_diploma_order_flow_with_multiple_shops_contact_and_emails(self):
        category = Category.objects.create(name="Товары для дипломного сценария")
        first_product = Product.objects.create(
            name="Товар первого магазина", category=category
        )
        second_product = Product.objects.create(
            name="Товар второго магазина", category=category
        )
        first_offer = ProductInfo.objects.create(
            product=first_product,
            shop=self.shop,
            external_id="diploma-first",
            quantity=5,
            price=100,
            price_rrc=120,
        )

        second_shop_user = User.objects.create_user(
            email="second-shop@example.com",
            password="StrongPassword123",
            user_type=User.UserType.SHOP,
            is_active=True,
        )
        second_shop = Shop.objects.create(name="Второй магазин", user=second_shop_user)
        second_offer = ProductInfo.objects.create(
            product=second_product,
            shop=second_shop,
            external_id="diploma-second",
            quantity=3,
            price=200,
            price_rrc=220,
        )

        buyer_client = APIClient()
        login = buyer_client.post(
            "/api/auth/login/",
            {"email": self.buyer.email, "password": "StrongPassword123"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        buyer_client.credentials(HTTP_AUTHORIZATION=f"Token {login.data['token']}")

        catalog = buyer_client.get("/api/products/")
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual(len(catalog.data["results"]), 2)
        product_detail = buyer_client.get(f"/api/products/{first_offer.pk}/")
        self.assertEqual(product_detail.status_code, 200)
        self.assertEqual(product_detail.data["name"], first_product.name)

        contact_data = {
            "first_name": "Иван",
            "last_name": "Иванов",
            "phone": "+79990000000",
            "city": "Москва",
            "street": "Тестовая",
            "house": "1",
            "structure": "",
            "building": "",
            "apartment": "10",
        }
        contact_response = buyer_client.post(
            "/api/contacts/", contact_data, format="json"
        )
        self.assertEqual(contact_response.status_code, 201)
        contact_id = contact_response.data["id"]
        contacts = buyer_client.get("/api/contacts/")
        self.assertEqual(contacts.status_code, 200)
        self.assertEqual(contacts.data["results"][0]["city"], "Москва")
        temporary_contact = buyer_client.post(
            "/api/contacts/", {**contact_data, "apartment": "11"}, format="json"
        )
        self.assertEqual(temporary_contact.status_code, 201)
        self.assertEqual(
            buyer_client.delete(
                f"/api/contacts/{temporary_contact.data['id']}/"
            ).status_code,
            204,
        )

        for offer in (first_offer, second_offer):
            self.assertEqual(
                buyer_client.post(
                    "/api/basket/items/",
                    {"product_info_id": offer.pk, "quantity": 1},
                    format="json",
                ).status_code,
                201,
            )
        basket = buyer_client.get("/api/basket/")
        self.assertEqual(len(basket.data["items"]), 2)
        removed_item = next(
            item for item in basket.data["items"] if item["shop_id"] == second_shop.pk
        )
        self.assertEqual(
            buyer_client.delete(f"/api/basket/items/{removed_item['id']}/").status_code,
            200,
        )
        self.assertEqual(
            buyer_client.post(
                "/api/basket/items/",
                {"product_info_id": second_offer.pk, "quantity": 1},
                format="json",
            ).status_code,
            201,
        )

        first_supplier_client = APIClient()
        first_supplier_client.force_authenticate(self.shop_user)
        self.assertTrue(
            first_supplier_client.get("/api/supplier/status/").data["accepts_orders"]
        )
        self.assertEqual(
            first_supplier_client.patch(
                "/api/supplier/status/",
                {"accepts_orders": False},
                format="json",
            ).status_code,
            200,
        )
        paused_order = self.confirm_order(
            {"contact_id": contact_id}, client=buyer_client
        )
        self.assertEqual(paused_order.status_code, 409)
        self.assertEqual(
            first_supplier_client.patch(
                "/api/supplier/status/",
                {"accepts_orders": True},
                format="json",
            ).status_code,
            200,
        )

        confirmation = self.confirm_order(
            {"contact_id": contact_id}, client=buyer_client
        )
        self.assertEqual(confirmation.status_code, 201)
        order_id = confirmation.data["id"]
        self.assertEqual(
            {item["shop_id"] for item in confirmation.data["items"]},
            {self.shop.pk, second_shop.pk},
        )
        self.assertEqual(confirmation.data["contact"]["city"], "Москва")
        self.assertEqual(len(mail.outbox), 4)
        buyer_email = next(
            message for message in mail.outbox if message.to == [self.buyer.email]
        )
        self.assertEqual(buyer_email.subject, f"Заказ #{order_id} принят")
        self.assertTrue(
            any(
                self.shop_user.email in message.to
                and "Товар первого магазина" in message.body
                for message in mail.outbox
            )
        )
        self.assertTrue(
            any(
                second_shop_user.email in message.to
                and "Товар второго магазина" in message.body
                for message in mail.outbox
            )
        )
        admin_invoices = [
            message
            for message in mail.outbox
            if settings.ORDER_ADMIN_EMAIL in message.to
        ]
        self.assertEqual(len(admin_invoices), 1)
        self.assertIn("Адрес: Москва, Тестовая, 1", admin_invoices[0].body)

        order_list = buyer_client.get("/api/orders/")
        self.assertEqual(order_list.status_code, 200)
        self.assertEqual(
            [order["id"] for order in order_list.data["results"]], [order_id]
        )
        order_detail = buyer_client.get(f"/api/orders/{order_id}/")
        self.assertEqual(order_detail.status_code, 200)
        self.assertEqual(len(order_detail.data["items"]), 2)

        for shop_user, own_product, other_product in (
            (self.shop_user, first_product.name, second_product.name),
            (second_shop_user, second_product.name, first_product.name),
        ):
            supplier_client = APIClient()
            supplier_client.force_authenticate(shop_user)
            supplier_orders = supplier_client.get("/api/supplier/orders/")
            self.assertEqual(supplier_orders.status_code, 200)
            self.assertEqual(len(supplier_orders.data[0]["items"]), 1)
            self.assertEqual(
                supplier_orders.data[0]["items"][0]["product"], own_product
            )
            self.assertNotEqual(
                supplier_orders.data[0]["items"][0]["product"], other_product
            )

        admin = User.objects.create_superuser(
            email="admin@example.com", password="StrongPassword123"
        )
        admin_client = APIClient()
        admin_client.force_authenticate(admin)
        admin_supplier_orders = admin_client.get("/api/supplier/orders/")
        self.assertEqual(admin_supplier_orders.status_code, 200)
        self.assertEqual(
            {order["shop_id"] for order in admin_supplier_orders.data},
            {self.shop.pk, second_shop.pk},
        )
        status_update = admin_client.patch(
            f"/api/orders/{order_id}/state/",
            {"state": Order.State.CONFIRMED},
            format="json",
        )
        self.assertEqual(status_update.status_code, 200)
        self.assertEqual(status_update.data["state"], Order.State.CONFIRMED)

    def test_purchase_code_is_emailed_and_seller_must_verify_before_replying(self):
        category = Category.objects.create(name="Цифровые товары")
        product = Product.objects.create(name="Claude Pro", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="claude-pro",
            quantity=1,
            price=1990,
            price_rrc=1990,
        )
        order = Order.objects.create(user=self.buyer, state=Order.State.BASKET)
        OrderItem.objects.create(order=order, product_info=offer, quantity=1)
        self.client.force_authenticate(self.buyer)

        confirmation = self.confirm_order()
        self.assertEqual(confirmation.status_code, 201)
        order.refresh_from_db()
        buyer_email = mail.outbox[-1]
        self.assertIn("Claude Pro", buyer_email.body)
        self.assertIn("Дальнейшие шаги:", buyer_email.body)
        self.assertNotIn("verification_code", confirmation.data)
        code = buyer_email.body.split("Код подтверждения заказа: ", 1)[1].split(
            "\n", 1
        )[0]
        self.assertRegex(code, r"^[A-HJ-NP-Z2-9]{5}-[A-HJ-NP-Z2-9]{5}$")
        self.assertTrue(order.verification_code_hash)
        self.assertNotEqual(order.verification_code_hash, code.replace("-", ""))

        chat_path = f"/api/orders/{order.pk}/shops/{self.shop.pk}/messages/"
        verify_path = f"/api/orders/{order.pk}/shops/{self.shop.pk}/verify-code/"
        self.client.force_authenticate(self.shop_user)
        supplier_orders = self.client.get("/api/supplier/orders/")
        self.assertTrue(supplier_orders.data[0]["verification_required"])
        self.assertFalse(supplier_orders.data[0]["verification_code_verified"])
        self.assertNotIn("verification_code_hash", supplier_orders.data[0])
        self.assertEqual(
            self.client.post(
                chat_path, {"text": "Здравствуйте."}, format="json"
            ).status_code,
            409,
        )

        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.post(chat_path, {"text": code}, format="json").status_code,
            201,
        )
        self.assertEqual(
            self.client.post(verify_path, {"code": code}, format="json").status_code,
            403,
        )

        self.client.force_authenticate(self.shop_user)
        wrong_code = ("A" if code[0] != "A" else "B") + code.replace("-", "")[1:]
        invalid = self.client.post(verify_path, {"code": wrong_code}, format="json")
        self.assertEqual(invalid.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.verification_code_attempts, 1)

        verified = self.client.post(verify_path, {"code": code}, format="json")
        self.assertEqual(verified.status_code, 200)
        self.assertTrue(verified.data["verified"])
        order.refresh_from_db()
        self.assertIsNotNone(order.verification_code_verified_at)
        self.assertEqual(order.verification_code_hash, "")
        self.assertEqual(
            self.client.post(
                chat_path, {"text": "Код проверен, начинаю работу."}, format="json"
            ).status_code,
            201,
        )
        supplier_orders = self.client.get("/api/supplier/orders/")
        self.assertTrue(supplier_orders.data[0]["verification_code_verified"])

    def test_staff_can_verify_a_purchase_code_for_a_shop(self):
        category = Category.objects.create(name="Цифровые товары")
        product = Product.objects.create(name="Подписка", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="staff-verified",
            quantity=1,
            price=500,
            price_rrc=500,
        )
        order = Order.objects.create(user=self.buyer, state=Order.State.BASKET)
        OrderItem.objects.create(order=order, product_info=offer, quantity=1)

        self.client.force_authenticate(self.buyer)
        confirmation = self.confirm_order()
        self.assertEqual(confirmation.status_code, 201)
        code = (
            mail.outbox[-1]
            .body.split("Код подтверждения заказа: ", 1)[1]
            .split("\n", 1)[0]
        )

        admin = User.objects.create_superuser(
            email="admin@example.com", password="StrongPassword123"
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            f"/api/orders/{order.pk}/shops/{self.shop.pk}/verify-code/",
            {"code": code},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["verified"])
        order.refresh_from_db()
        self.assertIsNotNone(order.verification_code_verified_at)

    def test_selected_purchase_options_are_saved_in_basket_and_order(self):
        category = Category.objects.create(name="Варианты")
        product = Product.objects.create(name="Тариф", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="variant-item",
            quantity=3,
            price=500,
            price_rrc=500,
            purchase_options=[
                {
                    "code": "new-account",
                    "label": "Новый аккаунт с подпиской",
                    "fulfillment_type": "new_account",
                },
                {
                    "code": "activation-key",
                    "label": "Ключ с инструкцией",
                    "fulfillment_type": "activation_key",
                },
                {
                    "code": "self-service-renewal",
                    "label": "Продление на аккаунте покупателя",
                    "fulfillment_type": "manual_renewal",
                },
            ],
        )
        self.client.force_authenticate(self.buyer)
        base_payload = {"product_info_id": offer.pk, "quantity": 1}
        missing_option = self.client.post(
            "/api/basket/items/", base_payload, format="json"
        )
        self.assertEqual(missing_option.status_code, 400)
        self.assertEqual(
            self.client.post(
                "/api/basket/items/",
                {**base_payload, "purchase_option_code": "not-configured"},
                format="json",
            ).status_code,
            400,
        )

        for option_code in (
            "new-account",
            "activation-key",
            "self-service-renewal",
        ):
            response = self.client.post(
                "/api/basket/items/",
                {**base_payload, "purchase_option_code": option_code},
                format="json",
            )
            self.assertEqual(response.status_code, 201)

        basket_items = response.data["items"]
        self.assertEqual(len(basket_items), 3)
        self.assertEqual(
            {item["purchase_option"]["code"] for item in basket_items},
            {"new-account", "activation-key", "self-service-renewal"},
        )

        configured_options = offer.purchase_options
        offer.purchase_options = configured_options[:1]
        offer.save(update_fields=["purchase_options"])
        unavailable_option = self.confirm_order()
        self.assertEqual(unavailable_option.status_code, 409)
        self.assertEqual(ProductInfo.objects.get(pk=offer.pk).quantity, 3)

        offer.purchase_options = configured_options
        offer.save(update_fields=["purchase_options"])
        confirmation = self.confirm_order()
        self.assertEqual(confirmation.status_code, 201)
        self.assertIn(
            "вход и действия в аккаунте вы выполняете самостоятельно",
            mail.outbox[-1].body,
        )
        self.assertEqual(
            {item["purchase_option"]["code"] for item in confirmation.data["items"]},
            {"new-account", "activation-key", "self-service-renewal"},
        )

        self.client.force_authenticate(self.shop_user)
        supplier_orders = self.client.get("/api/supplier/orders/")
        self.assertEqual(supplier_orders.status_code, 200)
        supplier_options = [
            item["purchase_option"]["code"] for item in supplier_orders.data[0]["items"]
        ]
        self.assertEqual(
            set(supplier_options),
            {"new-account", "activation-key", "self-service-renewal"},
        )

    def test_order_confirmation_rejects_quantities_above_stock(self):
        self.client.force_authenticate(self.shop_user)
        self.client.post(
            "/api/supplier/import/",
            {
                "file": SimpleUploadedFile(
                    "price.yaml",
                    b"""categories:
  - id: 1
    name: AI
goods:
  - id: 1
    name: Plan
    category: 1
    price: 100
    price_rrc: 120
    quantity: 1
""",
                    "text/yaml",
                )
            },
            format="multipart",
        )
        offer = ProductInfo.objects.get(shop=self.shop)
        contact = Contact.objects.create(
            user=self.buyer,
            first_name="Иван",
            last_name="Иванов",
            phone="+79990000000",
            city="Москва",
            street="Тестовая",
            house="1",
        )
        self.client.force_authenticate(self.buyer)
        self.client.post(
            "/api/basket/items/",
            {"product_info_id": offer.id, "quantity": 2},
            format="json",
        )
        response = self.confirm_order({"contact_id": contact.id})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(ProductInfo.objects.get(pk=offer.pk).quantity, 1)
        self.assertEqual(Order.objects.get(user=self.buyer).state, Order.State.BASKET)

    def test_order_chat_is_limited_to_buyer_and_order_shop(self):
        category = Category.objects.create(name="Цифровые товары")
        product = Product.objects.create(name="Подписка", category=category)
        offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="chat-item",
            quantity=1,
            price=100,
            price_rrc=100,
        )
        order = Order.objects.create(user=self.buyer, state=Order.State.NEW)
        OrderItem.objects.create(order=order, product_info=offer, quantity=1)
        chat_path = f"/api/orders/{order.pk}/shops/{self.shop.pk}/messages/"

        self.assertEqual(APIClient().get(chat_path).status_code, 401)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.post(chat_path, {"text": "   "}, format="json").status_code,
            400,
        )
        response = self.client.post(
            chat_path, {"text": "Помогите с активацией."}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["sender_id"], self.buyer.pk)
        self.assertTrue(response.data["is_mine"])
        self.assertEqual(OrderMessage.objects.get().shop_id, self.shop.pk)
        self.assertEqual(
            self.client.get(chat_path).data[0]["text"], "Помогите с активацией."
        )

        self.client.force_authenticate(self.shop_user)
        seller_response = self.client.get(chat_path)
        self.assertEqual(seller_response.status_code, 200)
        self.assertFalse(seller_response.data[0]["is_mine"])

        other_buyer = User.objects.create_user(
            email="other@example.com", password="StrongPassword123", is_active=True
        )
        self.client.force_authenticate(other_buyer)
        self.assertEqual(self.client.get(chat_path).status_code, 404)

        other_shop_user = User.objects.create_user(
            email="other-shop@example.com",
            password="StrongPassword123",
            user_type=User.UserType.SHOP,
            is_active=True,
        )
        Shop.objects.create(name="Другой магазин", user=other_shop_user)
        self.client.force_authenticate(other_shop_user)
        self.assertEqual(self.client.get(chat_path).status_code, 404)

    def test_invalid_import_does_not_change_existing_prices(self):
        self.client.force_authenticate(self.shop_user)
        category = Category.objects.create(name="Существующая категория")
        product = Product.objects.create(name="Текущий товар", category=category)
        existing_offer = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id="existing",
            quantity=7,
            price=100,
            price_rrc=120,
        )
        response = self.client.post(
            "/api/supplier/import/",
            {
                "file": SimpleUploadedFile(
                    "bad.yaml",
                    b"""categories:
  - id: 1
    name: New category
goods:
  - id: 2
    name: New product
    category: 1
    price: invalid
    price_rrc: 100
    quantity: 2
""",
                    "text/yaml",
                )
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        existing_offer.refresh_from_db()
        self.assertEqual(existing_offer.quantity, 7)
        self.assertFalse(Category.objects.filter(name="New category").exists())

        invalid_option_response = self.client.post(
            "/api/supplier/import/",
            {
                "file": SimpleUploadedFile(
                    "unsupported-option.yaml",
                    """categories:
  - id: 1
    name: New category
goods:
  - id: 2
    name: New product
    category: 1
    price: 100
    price_rrc: 100
    quantity: 2
    purchase_options:
      - code: manual-renewal
        label: Продление на аккаунте покупателя
        fulfillment_type: unsupported
""".encode("utf-8"),
                    "text/yaml",
                )
            },
            format="multipart",
        )
        self.assertEqual(invalid_option_response.status_code, 400)
        existing_offer.refresh_from_db()
        self.assertEqual(existing_offer.quantity, 7)
        self.assertFalse(Category.objects.filter(name="New category").exists())
