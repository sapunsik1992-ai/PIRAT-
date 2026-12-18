from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import User


DEMO_ACCOUNTS = (
    {
        "email": "buyer-demo@example.test",
        "password": "DemoBuyer123!",
        "user_type": User.UserType.BUYER,
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "email": "buyer-two@example.test",
        "password": "DemoBuyer123!",
        "user_type": User.UserType.BUYER,
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "email": "admin@example.com",
        "password": "Admin",
        "user_type": User.UserType.BUYER,
        "is_staff": True,
        "is_superuser": True,
    },
)


class Command(BaseCommand):
    help = "Create or reset the local accounts used for project evaluation."

    def handle(self, *args, **options):
        with transaction.atomic():
            for account in DEMO_ACCOUNTS:
                user, _ = User.objects.get_or_create(
                    email=account["email"],
                    defaults={
                        "user_type": account["user_type"],
                        "is_staff": account["is_staff"],
                        "is_superuser": account["is_superuser"],
                        "is_active": True,
                    },
                )
                user.user_type = account["user_type"]
                user.is_staff = account["is_staff"]
                user.is_superuser = account["is_superuser"]
                user.is_active = True
                user.set_password(account["password"])
                user.save(
                    update_fields=[
                        "user_type",
                        "is_staff",
                        "is_superuser",
                        "is_active",
                        "password",
                    ]
                )

        self.stdout.write(
            self.style.SUCCESS("Demo buyer and administrator accounts are ready.")
        )
