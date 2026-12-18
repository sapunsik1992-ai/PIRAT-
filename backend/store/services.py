import re
from decimal import Decimal, InvalidOperation

import yaml
from django.db import transaction

from .models import (
    Category,
    Parameter,
    Product,
    ProductInfo,
    ProductParameter,
)


class PriceListError(ValueError):
    pass


def _purchase_options(value):
    if not isinstance(value, list):
        raise PriceListError("Поле purchase_options должно быть списком.")
    if len(value) > 20:
        raise PriceListError("В товаре не может быть больше 20 вариантов покупки.")

    allowed_types = set(ProductInfo.FulfillmentType.values)
    options = []
    seen_codes = set()
    for option in value:
        if not isinstance(option, dict):
            raise PriceListError("Каждый вариант покупки должен быть объектом.")
        code = option.get("code")
        label = option.get("label")
        fulfillment_type = option.get("fulfillment_type")
        if not isinstance(code, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9_-]{0,49}", code
        ):
            raise PriceListError("Код варианта должен быть коротким ASCII-идентификатором.")
        if code in seen_codes:
            raise PriceListError(f"Код варианта '{code}' повторяется.")
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 100:
            raise PriceListError("Название варианта должно содержать от 1 до 100 символов.")
        if (
            not isinstance(fulfillment_type, str)
            or fulfillment_type not in allowed_types
        ):
            raise PriceListError(
                "Неподдерживаемый тип исполнения покупки."
            )
        seen_codes.add(code)
        options.append(
            {
                "code": code,
                "label": label.strip(),
                "fulfillment_type": fulfillment_type,
            }
        )
    return options


def _positive_integer(value, field):
    if isinstance(value, bool) or (
        isinstance(value, float) and not value.is_integer()
    ):
        raise PriceListError(f"Поле '{field}' должно быть целым числом.")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise PriceListError(f"Поле '{field}' должно быть целым числом.") from exc
    if parsed < 0:
        raise PriceListError(f"Поле '{field}' не может быть отрицательным.")
    return parsed


def _price(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PriceListError(f"Поле '{field}' должно быть числом.") from exc
    if not parsed.is_finite() or parsed < 0:
        raise PriceListError(f"Поле '{field}' должно быть неотрицательным числом.")
    return parsed


def import_price_list(shop, uploaded_file):
    if uploaded_file.size > 1_000_000:
        raise PriceListError("Файл прайса не должен превышать 1 МБ.")
    try:
        data = yaml.safe_load(uploaded_file.read())
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise PriceListError("Не удалось прочитать YAML-файл прайса.") from exc
    if not isinstance(data, dict):
        raise PriceListError("Корень YAML-файла должен быть объектом.")
    if data.get("shop") is not None and not isinstance(data["shop"], str):
        raise PriceListError("Поле shop должно содержать название магазина.")
    # В API магазин связан с аккаунтом поставщика, а не выбирается из файла.
    if not isinstance(data.get("categories"), list) or not isinstance(
        data.get("goods"), list
    ):
        raise PriceListError("В прайсе должны быть списки categories и goods.")
    if not data["categories"] or not data["goods"]:
        raise PriceListError("Прайс должен содержать категории и товары.")

    categories = {}
    for row in data["categories"]:
        if not isinstance(row, dict) or not row.get("name"):
            raise PriceListError("Каждая категория должна содержать name.")
        external_id = str(row.get("id", row["name"]))
        category, _ = Category.objects.get_or_create(name=str(row["name"]).strip())
        category.shops.add(shop)
        categories[external_id] = category

    goods = data["goods"]
    seen_ids = set()
    for row in goods:
        if not isinstance(row, dict):
            raise PriceListError("Каждый товар должен быть объектом.")
        required = ("id", "name", "category", "price", "price_rrc", "quantity")
        if any(field not in row for field in required):
            raise PriceListError("В товаре отсутствует обязательное поле.")
        if not str(row["name"]).strip():
            raise PriceListError("Название товара не должно быть пустым.")
        external_id = str(row["id"])
        if external_id in seen_ids:
            raise PriceListError(f"ID товара '{external_id}' повторяется в прайсе.")
        seen_ids.add(external_id)
        category = categories.get(str(row["category"]))
        if category is None:
            raise PriceListError(f"Категория товара '{row['name']}' не найдена.")
        if not isinstance(row.get("parameters", {}), dict):
            raise PriceListError("Поле parameters должно быть объектом.")
        if any(not str(name).strip() for name in row.get("parameters", {})):
            raise PriceListError("Названия характеристик не должны быть пустыми.")
        purchase_options = _purchase_options(row.get("purchase_options", []))
        coming_soon = row.get("coming_soon", False)
        if not isinstance(coming_soon, bool):
            raise PriceListError("Поле coming_soon должно быть true или false.")
        quantity = _positive_integer(row["quantity"], "quantity")
        if coming_soon and quantity != 0:
            raise PriceListError(
                "Для товара со статусом скоро в наличии количество должно быть равно 0."
            )

        product, _ = Product.objects.get_or_create(
            name=str(row["name"]).strip(), category=category
        )
        offer, _ = ProductInfo.objects.update_or_create(
            shop=shop,
            external_id=external_id,
            defaults={
                "product": product,
                "model": str(row.get("model", "")),
                "price": _price(row["price"], "price"),
                "price_rrc": _price(row["price_rrc"], "price_rrc"),
                "quantity": quantity,
                "purchase_options": purchase_options,
                "coming_soon": coming_soon,
            },
        )
        ProductParameter.objects.filter(product_info=offer).delete()
        for name, value in row.get("parameters", {}).items():
            parameter, _ = Parameter.objects.get_or_create(name=str(name))
            ProductParameter.objects.create(
                product_info=offer, parameter=parameter, value=str(value)
            )

    with transaction.atomic():
        ProductInfo.objects.filter(shop=shop).exclude(external_id__in=seen_ids).update(
            quantity=0, coming_soon=False
        )
