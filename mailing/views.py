from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import cache_control
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from .forms import MailingForm, MessageForm, RecipientForm
from .models import Attempt, Mailing, Message, Recipient
from .services import get_cached_list, get_home_stats, get_user_stats, send_mailing

private_cache = method_decorator(cache_control(private=True, max_age=60), name="dispatch")


@private_cache
class HomeView(TemplateView):
    template_name = "mailing/home.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs, **get_home_stats())


@private_cache
class StatsView(LoginRequiredMixin, TemplateView):
    template_name = "mailing/stats.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs, **get_user_stats(self.request.user))


class VisibleMixin(LoginRequiredMixin):
    """Чтение: свои объекты, а с правом view_all_* — все."""

    view_all_permission = None

    def get_queryset(self):
        queryset = self.model.objects.select_related("owner")
        if self.request.user.has_perm(self.view_all_permission):
            return queryset
        return queryset.filter(owner=self.request.user)


class CachedListMixin(VisibleMixin):
    """Список берётся из серверного кеша."""

    paginate_by = 30

    def get_queryset(self):
        user = self.request.user
        scope = "all" if user.has_perm(self.view_all_permission) else user.pk
        # хеш пароля владельца в кеш не кладём
        queryset = super().get_queryset().defer("owner__password")
        return get_cached_list(self.model, scope, self.prepare_queryset(queryset))

    def prepare_queryset(self, queryset):
        return queryset


class OwnerMixin(LoginRequiredMixin):
    """Изменение и удаление — только своих объектов."""

    def get_queryset(self):
        return self.model.objects.filter(owner=self.request.user)


class OwnerCreateMixin(LoginRequiredMixin):
    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class ProtectedDeleteView(OwnerMixin, DeleteView):
    template_name = "mailing/confirm_delete.html"

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Сообщение используется в рассылке, удалить его нельзя.")
            return redirect(self.success_url)


# --- Получатели ---
class RecipientListView(CachedListMixin, ListView):
    model = Recipient
    template_name = "mailing/recipient_list.html"
    view_all_permission = "mailing.view_all_recipients"


class RecipientDetailView(VisibleMixin, DetailView):
    model = Recipient
    view_all_permission = "mailing.view_all_recipients"


class RecipientCreateView(OwnerCreateMixin, CreateView):
    model = Recipient
    form_class = RecipientForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:recipient_list")


class RecipientUpdateView(OwnerMixin, UpdateView):
    model = Recipient
    form_class = RecipientForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:recipient_list")


class RecipientDeleteView(ProtectedDeleteView):
    model = Recipient
    success_url = reverse_lazy("mailing:recipient_list")


# --- Сообщения ---
class MessageListView(CachedListMixin, ListView):
    model = Message
    template_name = "mailing/message_list.html"
    view_all_permission = "mailing.view_all_messages"


class MessageDetailView(VisibleMixin, DetailView):
    model = Message
    view_all_permission = "mailing.view_all_messages"


class MessageCreateView(OwnerCreateMixin, CreateView):
    model = Message
    form_class = MessageForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:message_list")


class MessageUpdateView(OwnerMixin, UpdateView):
    model = Message
    form_class = MessageForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:message_list")


class MessageDeleteView(ProtectedDeleteView):
    model = Message
    success_url = reverse_lazy("mailing:message_list")


# --- Рассылки ---
class MailingListView(CachedListMixin, ListView):
    model = Mailing
    template_name = "mailing/mailing_list.html"
    view_all_permission = "mailing.view_all_mailings"

    def prepare_queryset(self, queryset):
        return queryset.select_related("message")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for mailing in context["object_list"]:
            mailing.update_status()
        return context


class MailingDetailView(VisibleMixin, DetailView):
    model = Mailing
    view_all_permission = "mailing.view_all_mailings"

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.update_status()
        return obj

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs, attempts=self.object.attempts.all()[:100])


class MailingFormMixin:
    model = Mailing
    form_class = MailingForm
    template_name = "mailing/form.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "owner": self.request.user}

    def form_valid(self, form):
        form.instance.status = form.instance.calculate_status()
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("mailing:mailing_detail", args=[self.object.pk])


class MailingCreateView(OwnerCreateMixin, MailingFormMixin, CreateView):
    pass


class MailingUpdateView(OwnerMixin, MailingFormMixin, UpdateView):
    pass


class MailingDeleteView(ProtectedDeleteView):
    model = Mailing
    success_url = reverse_lazy("mailing:mailing_list")


class MailingSendView(LoginRequiredMixin, View):
    def post(self, request, pk):
        mailing = get_object_or_404(Mailing, pk=pk, owner=request.user)
        try:
            attempts = send_mailing(mailing)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            failed = sum(a.status == Attempt.Status.FAILED for a in attempts)
            report = messages.warning if failed else messages.success
            report(request, f"Успешно: {len(attempts) - failed}, не успешно: {failed}.")
        return redirect("mailing:mailing_detail", pk=pk)


class MailingToggleView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "mailing.disable_mailing"

    def post(self, request, pk):
        mailing = get_object_or_404(Mailing, pk=pk)
        mailing.is_active = not mailing.is_active
        mailing.save(update_fields=["is_active"])
        return redirect("mailing:mailing_detail", pk=pk)
