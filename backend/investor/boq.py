from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from rest_framework.exceptions import ValidationError


CENT = Decimal('0.01')
MAX_AMOUNT = Decimal('9999999999999999.99')
PRICING_FIELD_KEYS = {
    'custom_duty_percent',
    'freight_amount',
    'other_charges_amount',
    'adjustment_amount',
    'excise_duty_amount',
    'vat_amount',
    'gst_percent',
}


def _decimal(value, label, allow_blank=False):
    if value is None or value == '':
        if allow_blank:
            return None
        raise ValidationError({label: 'This value is required.'})
    if isinstance(value, bool) or len(str(value)) > 40:
        raise ValidationError({label: 'Enter a valid number.'})
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError({label: 'Enter a valid number.'}) from None
    if not result.is_finite() or result < 0 or result > MAX_AMOUNT:
        raise ValidationError({label: 'Enter a non-negative amount within the supported range.'})
    decimal_exponent = result.as_tuple().exponent
    if not isinstance(decimal_exponent, int) or decimal_exponent < -2:
        raise ValidationError({label: 'Use no more than two decimal places.'})
    return result


def validate_boq_draft(template, data):
    if not isinstance(data, dict) or set(data) - {'items', 'remarks'}:
        raise ValidationError({'detail': 'BOQ draft contains unsupported fields.'})
    source_items = data.get('items', [])
    template_items = template.items if isinstance(template.items, list) else []
    configured_fields = set(template.pricing_fields or [])
    if not isinstance(source_items, list) or len(source_items) > len(template_items):
        raise ValidationError({'items': 'BOQ item rows do not match the published template.'})
    normalized_items = []
    for index, source in enumerate(source_items):
        if not isinstance(source, dict) or set(source) - {'bidder_rate', 'charges', 'adjustment_type'}:
            raise ValidationError({'items': {index: 'BOQ item contains unsupported fields.'}})
        rate = _decimal(source.get('bidder_rate'), f'items.{index}.bidder_rate', allow_blank=True)
        charges = source.get('charges', {})
        if not isinstance(charges, dict) or set(charges) - configured_fields:
            raise ValidationError({'items': {index: 'Pricing fields do not match the published template.'}})
        normalized_charges = {}
        for field in configured_fields:
            value = _decimal(charges.get(field), f'items.{index}.charges.{field}', allow_blank=True)
            if value is not None and field.endswith('_percent') and value > 100:
                raise ValidationError({'items': {index: f'{field} cannot be greater than 100.'}})
            normalized_charges[field] = '' if value is None else str(value)
        adjustment_type = source.get('adjustment_type', 'addition')
        if 'adjustment_amount' in configured_fields:
            if adjustment_type not in {'addition', 'deduction'}:
                raise ValidationError({'items': {index: 'Choose addition or deduction.'}})
        elif 'adjustment_type' in source:
            raise ValidationError({'items': {index: 'An adjustment type is not configured for this BOQ.'}})
        normalized_items.append({
            'bidder_rate': '' if rate is None else str(rate),
            'charges': normalized_charges,
            **({'adjustment_type': adjustment_type} if 'adjustment_amount' in configured_fields else {}),
        })
    normalized_items.extend(
        {'bidder_rate': '', 'charges': {field: '' for field in configured_fields},
         **({'adjustment_type': 'addition'} if 'adjustment_amount' in configured_fields else {})}
        for _ in range(len(template_items) - len(normalized_items))
    )
    remarks = data.get('remarks', '')
    if not isinstance(remarks, str) or len(remarks) > 2000:
        raise ValidationError({'remarks': 'Remarks must be text no longer than 2,000 characters.'})
    return {'items': normalized_items, 'remarks': remarks}


def calculate_boq_total(template, draft_data):
    template_items = template.items
    configured_fields = set(template.pricing_fields or [])
    calculated_items = []
    grand_total = Decimal('0.00')
    for index, item in enumerate(template_items):
        draft_item = draft_data['items'][index]
        rate = _decimal(draft_item['bidder_rate'], f'items.{index}.bidder_rate')
        if rate is None:
            raise ValidationError({'items': {index: 'Bidder rate is required.'}})
        rate_exponent = rate.as_tuple().exponent
        if rate <= 0 or not isinstance(rate_exponent, int) or rate_exponent < -2:
            raise ValidationError({'items': {index: 'Bidder rate must be greater than zero and use at most two decimal places.'}})
        quantity = Decimal(str(item['quantity'])) if item.get('quantity') not in (None, '') else None
        base = (
            (quantity * rate) if quantity not in (None, '')
            else rate
        ).quantize(CENT, rounding=ROUND_HALF_UP)
        charges = {}
        for field in configured_fields:
            value = _decimal(
                draft_item['charges'].get(field),
                f'items.{index}.charges.{field}',
                allow_blank=True,
            )
            charges[field] = value if value is not None else Decimal('0')
        duty = (base * charges.get('custom_duty_percent', Decimal('0')) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        excise = charges.get('excise_duty_amount', Decimal('0')).quantize(CENT, rounding=ROUND_HALF_UP)
        vat = charges.get('vat_amount', Decimal('0')).quantize(CENT, rounding=ROUND_HALF_UP)
        freight = charges.get('freight_amount', Decimal('0')).quantize(CENT, rounding=ROUND_HALF_UP)
        other = charges.get('other_charges_amount', Decimal('0')).quantize(CENT, rounding=ROUND_HALF_UP)
        adjustment = charges.get('adjustment_amount', Decimal('0')).quantize(CENT, rounding=ROUND_HALF_UP)
        if draft_item.get('adjustment_type') == 'deduction':
            adjustment = -adjustment
        taxable_base = base + duty + excise + vat + freight + other + adjustment
        if taxable_base < 0:
            raise ValidationError({'items': {index: 'Charges and deductions cannot result in a negative taxable amount.'}})
        gst = (
            taxable_base * charges.get('gst_percent', Decimal('0')) / 100
        ).quantize(CENT, rounding=ROUND_HALF_UP)
        line_total = taxable_base + gst
        if line_total > MAX_AMOUNT:
            raise ValidationError({'items': {index: 'Calculated line total exceeds the supported range.'}})
        grand_total += line_total
        if grand_total > MAX_AMOUNT:
            raise ValidationError({'total': 'Calculated BOQ total exceeds the supported range.'})
        calculated_items.append({
            **item,
            'bidder_rate': str(rate.quantize(CENT)),
            'charges': {
                key: str(value.quantize(CENT) if key.endswith('_amount') else value.quantize(CENT))
                for key, value in charges.items()
            },
            'adjustment_type': draft_item.get('adjustment_type', 'addition'),
            'amounts': {
                'base': str(base),
                'custom_duty': str(duty),
                'excise_duty': str(excise),
                'vat': str(vat),
                'freight': str(freight),
                'other_charges': str(other),
                'adjustment': str(adjustment),
                'taxable_base': str(taxable_base),
                'gst': str(gst),
                'total': str(line_total),
            },
        })
    return {
        'contract_number': template.contract_number,
        'pricing_fields': list(template.pricing_fields or []),
        'items': calculated_items,
        'remarks': draft_data.get('remarks', ''),
        'total': str(grand_total.quantize(CENT, rounding=ROUND_HALF_UP)),
    }
