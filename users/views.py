from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views import View
from django.views.generic import CreateView, ListView

from .forms import RegisterForm
from .models import User


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "users/register.html"
    success_url = reverse_lazy("users:login")

    def form_valid(self, form):
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_active = False
                user.save()
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                token = default_token_generator.make_token(user)
                url = self.request.build_absolute_uri(reverse("users:confirm", args=[uid, token]))
                send_mail("Подтверждение регистрации", f"Перейдите по ссылке: {url}", None, [user.email])
        except OSError:
            form.add_error(None, "Не удалось отправить письмо. Попробуйте позже.")
            return self.form_invalid(form)
        messages.success(self.request, "Проверьте почту и подтвердите email.")
        return redirect(self.success_url)


class ConfirmEmailView(View):
    def get(self, request, uidb64, token):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
        except (ValueError, TypeError, OverflowError, User.DoesNotExist):
            user = None
        if user and not user.is_active and default_token_generator.check_token(user, token):
            user.is_active = True
            user.save(update_fields=["is_active"])
            messages.success(request, "Email подтверждён, можно войти.")
            return redirect("users:login")
        return render(request, "users/confirm_failed.html", status=400)


class LoginView(auth_views.LoginView):
    template_name = "users/form.html"
    extra_context = {"title": "Вход", "button": "Войти", "show_reset": True}


class UserListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    permission_required = "users.view_user_list"
    template_name = "users/user_list.html"
    paginate_by = 30
    queryset = User.objects.order_by("email")


class ToggleBlockView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "users.block_user"

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user == request.user or user.is_superuser:
            messages.error(request, "Нельзя заблокировать себя или администратора.")
        else:
            user.is_blocked = not user.is_blocked
            user.save(update_fields=["is_blocked"])
        return redirect("users:list")
