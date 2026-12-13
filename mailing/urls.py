from django.urls import path

from . import views

app_name = "mailing"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("stats/", views.StatsView.as_view(), name="stats"),
    path("mailings/<int:pk>/send/", views.MailingSendView.as_view(), name="mailing_send"),
    path("mailings/<int:pk>/toggle/", views.MailingToggleView.as_view(), name="mailing_toggle"),
]

for prefix, name, cls in (
    ("recipients", "recipient", "Recipient"),
    ("messages", "message", "Message"),
    ("mailings", "mailing", "Mailing"),
):
    urlpatterns += [
        path(f"{prefix}/", getattr(views, f"{cls}ListView").as_view(), name=f"{name}_list"),
        path(f"{prefix}/add/", getattr(views, f"{cls}CreateView").as_view(), name=f"{name}_create"),
        path(f"{prefix}/<int:pk>/", getattr(views, f"{cls}DetailView").as_view(), name=f"{name}_detail"),
        path(f"{prefix}/<int:pk>/edit/", getattr(views, f"{cls}UpdateView").as_view(), name=f"{name}_update"),
        path(f"{prefix}/<int:pk>/delete/", getattr(views, f"{cls}DeleteView").as_view(), name=f"{name}_delete"),
    ]
