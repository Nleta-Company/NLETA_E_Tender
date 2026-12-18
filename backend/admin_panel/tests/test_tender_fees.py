from decimal import Decimal

from django.test import SimpleTestCase

from admin_panel.tender_fees import (
    DEFAULT_TENDER_FEE_AMOUNTS,
    calculate_tender_fee,
    validate_tender_fee_amounts,
)


class TenderFeeScheduleTests(SimpleTestCase):
    def test_fee_calculation_uses_inclusive_band_limits(self):
        cases = (
            ('1.00', 0),
            ('1000000.00', 0),
            ('1000000.01', 1),
            ('2000000.00', 1),
            ('2000000.01', 2),
            ('4000000.00', 3),
            ('4000000.01', 4),
            ('5000000.00', 4),
            ('5000000.01', 5),
            ('10000000.00', 5),
            ('10000000.01', 6),
        )

        for estimated_value, band_index in cases:
            with self.subTest(estimated_value=estimated_value):
                self.assertEqual(
                    calculate_tender_fee(estimated_value, DEFAULT_TENDER_FEE_AMOUNTS),
                    DEFAULT_TENDER_FEE_AMOUNTS[band_index],
                )

    def test_fee_calculation_rejects_missing_or_below_minimum_estimates(self):
        for estimated_value in (None, '', '0', '0.99', '-1', 'NaN', 'Infinity'):
            with self.subTest(estimated_value=estimated_value):
                with self.assertRaises(ValueError):
                    calculate_tender_fee(estimated_value, DEFAULT_TENDER_FEE_AMOUNTS)

    def test_fee_schedule_requires_seven_positive_cent_precision_amounts(self):
        self.assertEqual(
            validate_tender_fee_amounts(DEFAULT_TENDER_FEE_AMOUNTS),
            DEFAULT_TENDER_FEE_AMOUNTS,
        )
        for invalid_fees in (
            [Decimal('1.00')] * 6,
            [Decimal('0.00')] + list(DEFAULT_TENDER_FEE_AMOUNTS[1:]),
            [Decimal('1.001')] + list(DEFAULT_TENDER_FEE_AMOUNTS[1:]),
        ):
            with self.subTest(invalid_fees=invalid_fees):
                with self.assertRaises(ValueError):
                    validate_tender_fee_amounts(invalid_fees)
