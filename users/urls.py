from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "users"

FORM = "users/form.html"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("confirm/<uidb64>/<token>/", views.ConfirmEmailView.as_view(), name="confirm"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name=FORM,
            email_template_name="users/password_reset_email.txt",
            success_url=reverse_lazy("users:password_reset_done"),
            extra_context={"title": "Восстановление пароля", "button": "Отправить ссылку"},
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="users/info.html",
            extra_context={"text": "Если такой email зарегистрирован, мы отправили на него ссылку."},
        ),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="users/password_reset_confirm.html",
            success_url=reverse_lazy("users:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="users/info.html", extra_context={"text": "Пароль изменён, можно войти."}
        ),
        name="password_reset_complete",
    ),
    path("", views.UserListView.as_view(), name="list"),
    path("<int:pk>/toggle-block/", views.ToggleBlockView.as_view(), name="toggle_block"),
]
