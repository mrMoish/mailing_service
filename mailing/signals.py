from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Mailing, Message, Recipient
from .services import clear_list_cache, clear_stats_cache


@receiver([post_save, post_delete], sender=Mailing)
@receiver([post_save, post_delete], sender=Message)
@receiver([post_save, post_delete], sender=Recipient)
def invalidate_stats(sender, instance, **kwargs):
    clear_stats_cache(instance.owner_id)
    clear_list_cache(sender, instance.owner_id)
    if sender is Message:  # тема сообщения видна в списке рассылок
        clear_list_cache(Mailing, instance.owner_id)
