from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from mailing.models import Attempt, Mailing
from mailing.services import send_mailing


class Command(BaseCommand):
    help = "Отправляет рассылку по её id"

    def add_arguments(self, parser):
        parser.add_argument("mailing_id", type=int)

    def handle(self, *args, **options):
        try:
            mailing = Mailing.objects.get(pk=options["mailing_id"])
            attempts = send_mailing(mailing)
        except Mailing.DoesNotExist:
            raise CommandError("Рассылка не найдена")
        except ValidationError as error:
            raise CommandError(error.messages[0])
        success = sum(a.status == Attempt.Status.SUCCESS for a in attempts)
        self.stdout.write(f"Успешно: {success}, не успешно: {len(attempts) - success}")
