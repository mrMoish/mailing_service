from django.contrib import admin

from .models import Attempt, Mailing, Message, Recipient

admin.site.register([Recipient, Message, Mailing, Attempt])
