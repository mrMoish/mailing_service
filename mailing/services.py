from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db.models import Count, Q
from django.utils import timezone

from .models import Attempt, Mailing, Recipient


def send_mailing(mailing):
    """Отправляет письмо каждому получателю и сохраняет попытки одним batch-запросом."""
    now = timezone.now()
    if not mailing.is_active:
        raise ValidationError("Рассылка отключена менеджером.")
    if mailing.owner.is_blocked or not mailing.owner.is_active:
        raise ValidationError("Владелец рассылки заблокирован или неактивен.")
    if not mailing.start_time <= now <= mailing.end_time:
        raise ValidationError("Отправка разрешена только между временем начала и окончания рассылки.")
    recipients = list(mailing.recipients.all())
    if not recipients:
        raise ValidationError("У рассылки нет получателей.")

    mailing.update_status()
    attempts = []
    try:
        for recipient in recipients:
            try:
                send_mail(mailing.message.subject, mailing.message.body, None, [recipient.email])
                status, response = Attempt.Status.SUCCESS, "OK"
            except Exception as error:  # любая ошибка доставки фиксируется в попытке
                status, response = Attempt.Status.FAILED, f"{type(error).__name__}: {error}"
            attempts.append(
                Attempt(mailing=mailing, status=status, server_response=response, attempt_time=timezone.now())
            )
    finally:
        Attempt.objects.bulk_create(attempts)
        clear_stats_cache(mailing.owner_id)  # bulk_create не вызывает сигналы
    return attempts


def _cached(key, compute):
    data = cache.get(key)
    if data is None:
        data = compute()
        cache.set(key, data, settings.CACHE_TTL)
    return data


def get_cached_list(model, scope, queryset):
    """scope — pk пользователя или "all" для того, кто видит все объекты."""
    return _cached(f"list:{model._meta.model_name}:{scope}", lambda: list(queryset))


def clear_list_cache(model, owner_id):
    name = model._meta.model_name
    cache.delete_many([f"list:{name}:{owner_id}", f"list:{name}:all"])


def get_home_stats():
    def compute():
        now = timezone.now()
        return {
            "total_mailings": Mailing.objects.count(),
            # статус выводится из дат, поэтому фильтр по датам равен статусу «Запущена»
            "active_mailings": Mailing.objects.filter(
                start_time__lte=now, end_time__gte=now, is_active=True
            ).count(),
            "unique_recipients": Recipient.objects.values("email").distinct().count(),
        }

    return _cached("home_stats", compute)


def get_user_stats(user):
    def compute():
        success = Q(status=Attempt.Status.SUCCESS)
        rows = list(
            Mailing.objects.filter(owner=user).annotate(
                success=Count("attempts", filter=Q(attempts__status=Attempt.Status.SUCCESS)),
                failed=Count("attempts", filter=Q(attempts__status=Attempt.Status.FAILED)),
            ).values("pk", "message__subject", "success", "failed")
        )
        totals = Attempt.objects.filter(mailing__owner=user).aggregate(
            success=Count("pk", filter=success), failed=Count("pk", filter=~success)
        )
        # отправленные сообщения = письма, принятые почтовым сервером
        return {"rows": rows, **totals, "sent": totals["success"]}

    return _cached(f"user_stats:{user.pk}", compute)


def clear_stats_cache(user_id):
    cache.delete_many(["home_stats", f"user_stats:{user_id}"])
