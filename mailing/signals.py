from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Mailing, Message, Recipient
from .services import clear_stats_cache


@receiver([post_save, post_delete], sender=Mailing)
@receiver([post_save, post_delete], sender=Message)
@receiver([post_save, post_delete], sender=Recipient)
def invalidate_stats(sender, instance, **kwargs):
    clear_stats_cache(instance.owner_id)
