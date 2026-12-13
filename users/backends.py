from django.contrib.auth.backends import ModelBackend


class BlockAwareBackend(ModelBackend):
    """Не пускает заблокированных, в том числе с уже открытой сессией."""

    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and not user.is_blocked
