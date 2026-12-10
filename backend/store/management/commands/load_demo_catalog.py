from pathlib import Path

import yaml
from django.core.management.base import BaseCommand, CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from store.models import ProductInfo
from store.models import Shop
from store.services import PriceListError, import_price_list


class Command(BaseCommand):
    help = "Import the bundled demo catalog for local evaluation."

    def handle(self, *args, **options):
        backend_root = Path(__file__).resolve().parents[3]
        price_list_path = backend_root / "data" / "demo-price.yaml"
        try:
            data = yaml.safe_load(price_list_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise CommandError(f"Could not read demo price list: {exc}") from exc

        if not isinstance(data, dict) or not isinstance(data.get("goods"), list):
            raise CommandError("The demo price list must contain a goods list.")

        shop_name = data.get("shop")
        if not isinstance(shop_name, str) or not shop_name.strip():
            raise CommandError("The demo price list must contain a shop name.")

        first_good = next(
            (
                good
                for good in data["goods"]
                if isinstance(good, dict)
                and isinstance(good.get("id"), (str, int))
                and isinstance(good.get("name"), str)
            ),
            None,
        )
        if first_good is None:
            raise CommandError("The demo price list must contain a valid product.")

        matching_offer = (
            ProductInfo.objects.select_related("shop")
            .filter(
                external_id=str(first_good["id"]),
                product__name=first_good["name"],
            )
            .first()
        )

        try:
            with transaction.atomic():
                shop = (
                    matching_offer.shop
                    if matching_offer
                    else Shop.objects.get_or_create(name=shop_name.strip())[0]
                )
                with price_list_path.open("rb") as price_list:
                    import_price_list(
                        shop,
                        SimpleUploadedFile(price_list_path.name, price_list.read()),
                    )
                imported_count = len(data["goods"])
        except (OSError, PriceListError) as exc:
            raise CommandError(f"Could not import demo price list: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {imported_count} demo products for {shop.name}."
            )
        )
