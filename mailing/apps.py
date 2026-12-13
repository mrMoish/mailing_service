from django.apps import AppConfig


class MailingConfig(AppConfig):
    name = "mailing"
    verbose_name = "Рассылки"

    def ready(self):
        from . import signals  # noqa: F401
