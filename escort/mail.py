from django.core.mail import get_connection, send_mail

from . import conf


def send(subject: str, body: str, to: str) -> None:
    """Send a dating-site email. Outside production (and tests) it is printed to the console instead."""
    connection = None
    if not conf.IS_PRODUCTION and not conf.TESTING:
        connection = get_connection("django.core.mail.backends.console.EmailBackend")
    send_mail(subject, body, conf.FROM_EMAIL, [to], connection=connection, fail_silently=False)
