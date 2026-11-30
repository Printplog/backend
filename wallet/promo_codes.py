from decimal import Decimal

from django.db import transaction
from django.db.models import F

from .models import PromoCode, PromoCodeRedemption, Wallet, normalize_promo_code


class PromoCodeError(Exception):
    pass


def check_promo_code(code) -> PromoCode:
    """Look up a code and make sure it can be used. Raises PromoCodeError if not."""
    promo = PromoCode.objects.filter(code=normalize_promo_code(code)).first()
    if promo is None:
        raise PromoCodeError("That promo code doesn't exist.")
    reason = promo.unavailable_reason()
    if reason:
        raise PromoCodeError(reason)
    return promo


@transaction.atomic
def redeem_promo_code(*, user, code, ip_address=None) -> PromoCodeRedemption:
    """Credit the code's amount to the user's bonus balance. One code per user."""
    promo = PromoCode.objects.select_for_update().filter(code=normalize_promo_code(code)).first()
    if promo is None:
        raise PromoCodeError("That promo code doesn't exist.")
    reason = promo.unavailable_reason()
    if reason:
        raise PromoCodeError(reason)
    if PromoCodeRedemption.objects.filter(user=user).exists():
        raise PromoCodeError("You have already used a promo code.")

    wallet, _ = Wallet.objects.select_for_update().get_or_create(user=user)
    bonus = wallet.credit_bonus(promo.amount, percentage=Decimal("0.00"))
    redemption = PromoCodeRedemption.objects.create(
        promo_code=promo,
        user=user,
        amount=promo.amount,
        bonus=bonus,
        ip_address=ip_address or None,
    )
    PromoCode.objects.filter(pk=promo.pk).update(times_used=F("times_used") + 1)
    return redemption
