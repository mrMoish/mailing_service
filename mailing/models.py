from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class OwnedModel(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="Владелец", on_delete=models.CASCADE, related_name="%(class)ss"
    )

    class Meta:
        abstract = True


class Recipient(OwnedModel):
    email = models.EmailField("Email", unique=True)
    full_name = models.CharField("Ф. И. О.", max_length=255)
    comment = models.TextField("Комментарий", blank=True)

    class Meta:
        verbose_name = "получатель"
        verbose_name_plural = "получатели"
        ordering = ["full_name", "pk"]
        permissions = [("view_all_recipients", "Может просматривать всех получателей")]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"


class Message(OwnedModel):
    subject = models.CharField("Тема письма", max_length=255)
    body = models.TextField("Тело письма")

    class Meta:
        verbose_name = "сообщение"
        verbose_name_plural = "сообщения"
        ordering = ["-pk"]
        permissions = [("view_all_messages", "Может просматривать все сообщения")]

    def __str__(self):
        return self.subject


class Mailing(OwnedModel):
    class Status(models.TextChoices):
        CREATED = "Создана", "Создана"
        RUNNING = "Запущена", "Запущена"
        FINISHED = "Завершена", "Завершена"

    start_time = models.DateTimeField("Начало отправки")
    end_time = models.DateTimeField("Окончание отправки")
    status = models.CharField("Статус", max_length=10, choices=Status, default=Status.CREATED, editable=False)
    message = models.ForeignKey(Message, verbose_name="Сообщение", on_delete=models.PROTECT, related_name="mailings")
    recipients = models.ManyToManyField(Recipient, verbose_name="Получатели", related_name="mailings")
    is_active = models.BooleanField("Включена", default=True)

    class Meta:
        verbose_name = "рассылка"
        verbose_name_plural = "рассылки"
        ordering = ["-start_time", "-pk"]
        permissions = [
            ("view_all_mailings", "Может просматривать все рассылки"),
            ("disable_mailing", "Может отключать рассылки"),
        ]

    def __str__(self):
        return f"Рассылка №{self.pk}"

    def clean(self):
        errors = {}
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            errors["end_time"] = "Окончание должно быть позже начала."
        if self.start_time and self._start_time_changed() and self.start_time < timezone.now().replace(second=0, microsecond=0):
            errors["start_time"] = "Начало не может быть в прошлом."
        if errors:
            raise ValidationError(errors)

    def _start_time_changed(self):
        if not self.pk:
            return True
        old = Mailing.objects.filter(pk=self.pk).values_list("start_time", flat=True).first()
        # форма не передаёт секунды, поэтому сравниваем с точностью до минуты
        return old is None or old.replace(second=0, microsecond=0) != self.start_time.replace(second=0, microsecond=0)

    def calculate_status(self, now=None):
        now = now or timezone.now()
        if now < self.start_time:
            return self.Status.CREATED
        if now <= self.end_time:
            return self.Status.RUNNING
        return self.Status.FINISHED

    def update_status(self):
        status = self.calculate_status()
        if status != self.status:
            self.status = status
            self.save(update_fields=["status"])


class Attempt(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "Успешно", "Успешно"
        FAILED = "Не успешно", "Не успешно"

    attempt_time = models.DateTimeField("Время попытки", default=timezone.now)
    status = models.CharField("Статус", max_length=10, choices=Status)
    server_response = models.TextField("Ответ почтового сервера", blank=True)
    mailing = models.ForeignKey(Mailing, verbose_name="Рассылка", on_delete=models.CASCADE, related_name="attempts")

    class Meta:
        verbose_name = "попытка рассылки"
        verbose_name_plural = "попытки рассылок"
        ordering = ["-attempt_time", "-pk"]
