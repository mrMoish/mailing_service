from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from users.models import User

from .models import Attempt, Mailing, Message, Recipient
from .services import get_user_stats, send_mailing

PASSWORD = "Str0ng-pass-123"


class BaseTest(TestCase):
    def setUp(self):
        call_command("create_managers_group", verbosity=0, stdout=__import__("io").StringIO())
        self.owner = User.objects.create_user("owner@example.com", PASSWORD)
        self.other = User.objects.create_user("other@example.com", PASSWORD)
        self.manager = User.objects.create_user("boss@example.com", PASSWORD)
        call_command("create_managers_group", email="boss@example.com", stdout=__import__("io").StringIO())
        self.message = Message.objects.create(owner=self.owner, subject="Тема", body="Текст")
        self.recipients = [
            Recipient.objects.create(owner=self.owner, email=f"r{i}@example.com", full_name=f"R{i}") for i in range(2)
        ]
        now = timezone.now()
        self.mailing = Mailing.objects.create(
            owner=self.owner, message=self.message,
            start_time=now - timedelta(hours=1), end_time=now + timedelta(hours=1),
        )
        self.mailing.recipients.set(self.recipients)


class SendingTests(BaseTest):
    def test_sends_to_each_recipient_and_saves_in_batch(self):
        with patch.object(Attempt.objects, "bulk_create", wraps=Attempt.objects.bulk_create) as bulk:
            send_mailing(self.mailing)
        bulk.assert_called_once()
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(Attempt.objects.filter(status="Успешно").count(), 2)

    def test_error_is_recorded(self):
        with patch("mailing.services.send_mail", side_effect=[1, ConnectionError("down")]):
            send_mailing(self.mailing)
        failed = Attempt.objects.get(status="Не успешно")
        self.assertIn("down", failed.server_response)

    def test_outside_window_and_disabled_are_rejected(self):
        self.mailing.end_time = timezone.now() - timedelta(minutes=1)
        with self.assertRaises(ValidationError):
            send_mailing(self.mailing)
        self.mailing.end_time = timezone.now() + timedelta(hours=1)
        self.mailing.is_active = False
        with self.assertRaises(ValidationError):
            send_mailing(self.mailing)
        self.assertEqual(Attempt.objects.count(), 0)


class ModelTests(BaseTest):
    def test_status(self):
        start, end = self.mailing.start_time, self.mailing.end_time
        self.assertEqual(self.mailing.calculate_status(start - timedelta(seconds=1)), "Создана")
        self.assertEqual(self.mailing.calculate_status(start), "Запущена")
        self.assertEqual(self.mailing.calculate_status(end), "Запущена")
        self.assertEqual(self.mailing.calculate_status(end + timedelta(seconds=1)), "Завершена")

    def test_date_validation(self):
        now = timezone.now()
        with self.assertRaises(ValidationError):
            Mailing(start_time=now - timedelta(days=1), end_time=now).clean()
        with self.assertRaises(ValidationError):
            Mailing(start_time=now + timedelta(days=2), end_time=now + timedelta(days=1)).clean()
        self.mailing.clean()  # уже начавшуюся рассылку можно редактировать


class AccessTests(BaseTest):
    def url(self, name):
        return reverse(f"mailing:{name}", args=[self.mailing.pk])

    def test_other_user_cannot_see_or_send(self):
        self.client.force_login(self.other)
        for name in ("mailing_detail", "mailing_update", "mailing_delete"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 404)
        self.assertEqual(self.client.post(self.url("mailing_send")).status_code, 404)
        self.assertEqual(self.client.post(self.url("mailing_toggle")).status_code, 403)

    def test_manager_reads_and_disables_but_cannot_edit(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.url("mailing_detail")).status_code, 200)
        self.assertEqual(self.client.get(self.url("mailing_update")).status_code, 404)
        self.assertEqual(self.client.post(self.url("mailing_delete")).status_code, 404)
        self.client.post(self.url("mailing_toggle"))
        self.mailing.refresh_from_db()
        self.assertFalse(self.mailing.is_active)

    def test_blocking_ends_session(self):
        self.client.force_login(self.owner)
        owner_client = self.client
        boss = self.client_class()
        boss.force_login(self.manager)
        boss.post(reverse("users:toggle_block", args=[self.owner.pk]))
        self.assertEqual(owner_client.get(reverse("mailing:stats")).status_code, 302)
        self.assertFalse(self.client_class().login(username="owner@example.com", password=PASSWORD))

    def test_cannot_use_foreign_recipient(self):
        foreign = Recipient.objects.create(owner=self.other, email="x@example.com", full_name="X")
        self.client.force_login(self.owner)
        start = timezone.localtime() + timedelta(days=1)
        response = self.client.post(reverse("mailing:mailing_create"), {
            "start_time": start.strftime("%Y-%m-%dT%H:%M"),
            "end_time": (start + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
            "message": self.message.pk, "recipients": [foreign.pk],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Mailing.objects.count(), 1)

    def test_all_pages_render(self):
        self.client.force_login(self.owner)
        pks = {"recipient": self.recipients[0].pk, "message": self.message.pk, "mailing": self.mailing.pk}
        urls = [reverse("mailing:home"), reverse("mailing:stats")]
        for name, pk in pks.items():
            urls += [reverse(f"mailing:{name}_list"), reverse(f"mailing:{name}_create")]
            urls += [reverse(f"mailing:{name}_{a}", args=[pk]) for a in ("detail", "update", "delete")]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("users:list")).status_code, 200)

    def test_used_message_is_protected(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("mailing:message_delete", args=[self.message.pk]))
        self.assertTrue(Message.objects.filter(pk=self.message.pk).exists())


class AuthTests(TestCase):
    def test_register_confirm_login_and_reset(self):
        self.client.post(reverse("users:register"), {
            "email": "new@example.com", "password1": PASSWORD, "password2": PASSWORD,
        })
        user = User.objects.get(email="new@example.com")
        self.assertFalse(user.is_active)
        link = mail.outbox[0].body.split("http://testserver")[1].strip()
        self.client.get(link)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(self.client.login(username="new@example.com", password=PASSWORD))
        self.client.post(reverse("users:logout"))

        self.client.post(reverse("users:password_reset"), {"email": "new@example.com"})
        link = mail.outbox[1].body.split("http://testserver")[1].strip()
        response = self.client.get(link, follow=True)
        new_password = "An0ther-pass-456"
        self.client.post(response.request["PATH_INFO"], {
            "new_password1": new_password, "new_password2": new_password,
        })
        self.assertTrue(self.client.login(username="new@example.com", password=new_password))


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class CacheTests(BaseTest):
    def test_stats_are_cached_and_invalidated(self):
        self.assertEqual(get_user_stats(self.owner)["sent"], 0)
        with self.assertNumQueries(0):
            get_user_stats(self.owner)
        send_mailing(self.mailing)
        self.assertEqual(get_user_stats(self.owner)["sent"], 2)

    def test_lists_are_cached_and_invalidated(self):
        cache.clear()
        url = reverse("mailing:recipient_list")

        def emails(user):
            self.client.force_login(user)
            return {r.email for r in self.client.get(url).context["object_list"]}

        self.assertEqual(len(emails(self.owner)), 2)
        self.assertEqual(len(emails(self.manager)), 2)
        # update() не вызывает сигналы, поэтому список должен прийти из кеша
        Recipient.objects.filter(pk=self.recipients[0].pk).update(email="changed@example.com")
        self.assertNotIn("changed@example.com", emails(self.owner))
        Recipient.objects.create(owner=self.owner, email="new@example.com", full_name="N")
        self.assertIn("new@example.com", emails(self.owner))
        self.assertIn("new@example.com", emails(self.manager))
        self.assertEqual(emails(self.other), set())

    def test_mailing_list_follows_message_changes(self):
        cache.clear()
        self.client.force_login(self.owner)
        url = reverse("mailing:mailing_list")
        self.client.get(url)
        self.message.subject = "Новая тема"
        self.message.save()
        mailing = self.client.get(url).context["object_list"][0]
        self.assertEqual(mailing.message.subject, "Новая тема")
