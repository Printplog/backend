from django.apps import AppConfig


class EscortConfig(AppConfig):
    """
    Backend for the EliteCompanions dating site.

    Self-contained: it has its own members, sessions and data. It does not use
    SharpToolz accounts (`accounts.User`), and SharpToolz users have no control
    over anything in here.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "escort"
    verbose_name = "EliteCompanions (dating site)"

    def ready(self) -> None:
        from . import signals  # noqa: F401  (registers signal handlers)
