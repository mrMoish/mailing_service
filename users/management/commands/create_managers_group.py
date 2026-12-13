from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError

from users.models import User

PERMISSIONS = [
    ("users", "view_user_list"),
    ("users", "block_user"),
    ("mailing", "view_all_recipients"),
    ("mailing", "view_all_messages"),
    ("mailing", "view_all_mailings"),
    ("mailing", "disable_mailing"),
]


class Command(BaseCommand):
    help = "Создаёт группу «Менеджеры» и при необходимости добавляет в неё пользователя"

    def add_arguments(self, parser):
        parser.add_argument("--email", help="кого сделать менеджером")

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name="Менеджеры")
        permissions = [Permission.objects.get(content_type__app_label=a, codename=c) for a, c in PERMISSIONS]
        group.permissions.set(permissions)
        if options["email"]:
            try:
                user = User.objects.get(email__iexact=options["email"])
            except User.DoesNotExist:
                raise CommandError("Пользователь не найден")
            user.groups.add(group)
        self.stdout.write(self.style.SUCCESS("Группа «Менеджеры» готова"))
