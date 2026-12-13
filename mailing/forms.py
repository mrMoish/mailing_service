from django import forms

from .models import Mailing, Message, Recipient


class RecipientForm(forms.ModelForm):
    class Meta:
        model = Recipient
        fields = ("email", "full_name", "comment")

    def clean_email(self):
        return self.cleaned_data["email"].lower()


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ("subject", "body")


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self):
        super().__init__(format="%Y-%m-%dT%H:%M")


class MailingForm(forms.ModelForm):
    class Meta:
        model = Mailing
        fields = ("start_time", "end_time", "message", "recipients")
        widgets = {
            "start_time": DateTimeInput(),
            "end_time": DateTimeInput(),
            "recipients": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        # нельзя подставить чужое сообщение или клиента даже подделав POST
        self.fields["message"].queryset = Message.objects.filter(owner=owner)
        self.fields["recipients"].queryset = Recipient.objects.filter(owner=owner)
