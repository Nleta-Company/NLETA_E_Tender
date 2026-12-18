import json
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ImproperlyConfigured

from .models import PlatformSetting

INVESTOR_REGISTRATION_FEE_SETTING_KEY = 'organisation_tender_fee_amounts'

TENDER_FEE_BANDS = (
    ('₹1 to ₹10 lakh', Decimal('1.00'), Decimal('1000000.00')),
    ('Above ₹10 lakh to ₹20 lakh', Decimal('1000000.01'), Decimal('2000000.00')),
    ('Above ₹20 lakh to ₹30 lakh', Decimal('2000000.01'), Decimal('3000000.00')),
    ('Above ₹30 lakh to ₹40 lakh', Decimal('3000000.01'), Decimal('4000000.00')),
    ('Above ₹40 lakh to ₹50 lakh', Decimal('4000000.01'), Decimal('5000000.00')),
    ('Above ₹50 lakh to ₹1 crore', Decimal('5000000.01'), Decimal('10000000.00')),
    ('Above ₹1 crore', Decimal('10000000.01'), None),
)

DEFAULT_TENDER_FEE_AMOUNTS = (
    Decimal('2000.00'),
    Decimal('3000.00'),
    Decimal('4000.00'),
    Decimal('5000.00'),
    Decimal('6000.00'),
    Decimal('7000.00'),
    Decimal('10000.00'),
)


def validate_tender_fee_amounts(values):
    if not isinstance(values, (list, tuple)) or len(values) != len(TENDER_FEE_BANDS):
        raise ValueError(f'Provide exactly {len(TENDER_FEE_BANDS)} tender fee amounts.')

    amounts = []
    for value in values:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValueError('Each tender fee must be a valid amount.') from error
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            raise ValueError('Each tender fee must be positive and have no more than two decimal places.')
        amounts.append(amount.quantize(Decimal('0.01')))
    return tuple(amounts)


def get_tender_fee_amounts():
    setting = PlatformSetting.objects.filter(key=INVESTOR_REGISTRATION_FEE_SETTING_KEY).only('value').first()
    if setting is None:
        return DEFAULT_TENDER_FEE_AMOUNTS
    try:
        values = json.loads(setting.value)
    except json.JSONDecodeError as error:
        raise ImproperlyConfigured('The saved Investor registration fee schedule is invalid JSON.') from error
    try:
        return validate_tender_fee_amounts(values)
    except ValueError as error:
        raise ImproperlyConfigured(f'The saved Investor registration fee schedule is invalid: {error}') from error


def tender_fee_bands_payload(amounts=None):
    amounts = validate_tender_fee_amounts(
        get_tender_fee_amounts() if amounts is None else amounts,
    )
    return [
        {
            'label': label,
            'minimum_estimated_value': str(minimum),
            'maximum_estimated_value': str(maximum) if maximum is not None else None,
            'fee_amount': str(amount),
        }
        for (label, minimum, maximum), amount in zip(TENDER_FEE_BANDS, amounts)
    ]


def calculate_tender_fee(estimated_value, fee_amounts=None):
    try:
        estimate = Decimal(str(estimated_value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError('Enter an estimated tender value of at least ₹1.') from error
    if not estimate.is_finite() or estimate < Decimal('1.00'):
        raise ValueError('Enter an estimated tender value of at least ₹1.')

    amounts = validate_tender_fee_amounts(
        get_tender_fee_amounts() if fee_amounts is None else fee_amounts,
    )
    for (_, minimum, maximum), fee in zip(TENDER_FEE_BANDS, amounts):
        if estimate >= minimum and (maximum is None or estimate <= maximum):
            return fee
    raise ValueError('The estimated tender value does not match a configured fee band.')


def tender_fee_amounts_json(amounts):
    validated = validate_tender_fee_amounts(amounts)
    return json.dumps([str(amount) for amount in validated])
