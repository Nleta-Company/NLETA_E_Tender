from decimal import Decimal
from io import BytesIO
from zipfile import BadZipFile

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import get_valid_filename
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from rest_framework.exceptions import ValidationError

from .models import Tender, TenderBOQ


BOQ_PRICING_FIELDS = [
    'adjustment_amount',
    'excise_duty_amount',
    'vat_amount',
    'freight_amount',
    'other_charges_amount',
    'gst_percent',
]
BOQ_UPLOAD_CATEGORY = 'financial_boq'
BOQ_SHEET_NAME = 'BoQ1'
BOQ_FIRST_ITEM_ROW = 13
BOQ_COLUMN_COUNT = 55
BOQ_INPUT_COLUMNS = {9, 10, 13, 14, 15, 16, 17, 20}
BOQ_INPUT_COLUMN_LABELS = {
    'adjustment_amount': 10,
    'excise_duty_amount': 14,
    'vat_amount': 15,
    'freight_amount': 16,
    'other_charges_amount': 17,
    'gst_percent': 20,
}


def build_tender_boq_items(tender):
    equipment_rows = list(tender.equipment.order_by('pk'))
    if equipment_rows:
        items = []
        for equipment in equipment_rows:
            details = [equipment.equipment_type]
            for label, value in (
                ('Rated capacity', equipment.rated_capacity),
                ('Floors / stops', equipment.floors_stops),
                ('Machine type', equipment.machine_type),
                ('Existing condition', equipment.existing_condition),
                ('Installation year', equipment.installation_year),
                ('Site details', equipment.site_details),
            ):
                if value:
                    details.append(f'{label}: {value}')
            make = ' '.join(
                value.strip()
                for value in (equipment.manufacturer, equipment.model)
                if value and value.strip()
            )
            items.append({
                'section': tender.scope_category or tender.work_category,
                'description': ' | '.join(details),
                'item_code': make,
                'quantity': str(equipment.quantity),
                'unit': 'Nos',
            })
        return items

    description = (
        tender.detailed_work_description
        or tender.expected_deliverables
        or tender.description
        or tender.tender_title
    )
    return [{
        'section': tender.scope_category or tender.work_category,
        'description': description,
        'item_code': '',
        'quantity': None,
        'unit': '',
    }]


def _authority_label(tender):
    profile = tender.organisation
    authority_details = [
        profile.organisation_name,
        tender.department_division,
        profile.registered_address,
        profile.district,
        profile.state,
        profile.pin_code,
    ]
    return ', '.join(value.strip() for value in authority_details if value and value.strip())


def build_tender_boq_workbook(tender, boq):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = BOQ_SHEET_NAME
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 75

    navy_fill = PatternFill('solid', fgColor='123A73')
    input_fill = PatternFill('solid', fgColor='FFF2CC')
    light_fill = PatternFill('solid', fgColor='D9E2F3')
    thin_blue = Side(style='thin', color='A6B8CC')
    cell_border = Border(left=thin_blue, right=thin_blue, top=thin_blue, bottom=thin_blue)
    normal_font = Font(name='Arial', size=9)
    bidder_input = Protection(locked=False)

    widths = {
        1: 9, 2: 48, 3: 20, 4: 12, 5: 12, 6: 14, 7: 10, 8: 10,
        9: 18, 10: 18, 11: 22, 12: 23, 13: 22, 14: 16, 15: 16,
        16: 20, 17: 22, 18: 10, 19: 10, 20: 17,
        53: 18, 54: 20, 55: 24,
    }
    for column in range(1, BOQ_COLUMN_COUNT + 1):
        sheet.column_dimensions[get_column_letter(column)].width = widths.get(column, 10)

    sheet.merge_cells('A1:M1')
    sheet['A1'] = 'Item Rate BoQ'
    sheet['A1'].font = Font(name='Arial', size=15, bold=True, color='FFFFFF')
    sheet['A1'].fill = navy_fill
    sheet['A1'].alignment = Alignment(horizontal='center', vertical='center')
    sheet.row_dimensions[1].height = 30

    for address, value in {
        'A2': 'BoQ_Ver3.0',
        'B2': 'Item Rate',
        'C2': 'Normal',
        'D2': 'INR Only',
        'E2': 'INR',
        'A3': 'Select, Excess (+), Less (-)',
        'A4': f'Tender Inviting Authority: {_authority_label(tender)}',
        'A5': f'Name of Work: {tender.tender_title}',
        'A6': f'Contract No: {boq.contract_number or ""}',
        'A7': ' | '.join(value for value in (
            f'Tender Reference: {tender.tender_reference}',
            f'Project: {tender.project_name}' if tender.project_name else '',
            f'Location: {tender.project_location or tender.site_address}' if (tender.project_location or tender.site_address) else '',
            f'Contact: {tender.contact_person}' if tender.contact_person else '',
            f'Email: {tender.contact_email}' if tender.contact_email else '',
        ) if value),
        'A8': 'Bidder Name :',
        'A9': (
            'PRICE SCHEDULE\n'
            '(Do not modify tender item descriptions or quantities. Enter only the bidder rate, '
            'tax, and quotation fields highlighted in yellow, then upload this workbook with your application.)'
        ),
    }.items():
        sheet[address] = value
        sheet[address].font = normal_font
        sheet[address].alignment = Alignment(wrap_text=True, vertical='center')

    for row in (4, 5, 6, 7):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=BOQ_COLUMN_COUNT)
        sheet.cell(row, 1).font = Font(name='Arial', size=10, bold=True, color='123A73')
        sheet.row_dimensions[row].height = 23
    sheet.merge_cells(start_row=8, start_column=2, end_row=8, end_column=BOQ_COLUMN_COUNT)
    sheet['B8'].fill = input_fill
    sheet['B8'].protection = bidder_input
    sheet.merge_cells(start_row=9, start_column=1, end_row=9, end_column=BOQ_COLUMN_COUNT)
    sheet['A9'].font = Font(name='Arial', size=9, italic=True, color='52657D')
    sheet.row_dimensions[9].height = 34

    type_markers = (
        'NUMBER #', 'TEXT #', 'TEXT #', 'NUMBER #', 'TEXT #', 'NUMBER', 'NUMBER', 'TEXT',
        'TEXT #', 'NUMBER #', 'TEXT #', 'TEXT #', 'NUMBER #', 'NUMBER', 'NUMBER', 'NUMBER',
        'NUMBER', 'TEXT', 'TEXT', 'NUMBER', 'NUMBER', 'NUMBER', 'NUMBER', 'TEXT', 'TEXT',
        'NUMBER', 'NUMBER', 'NUMBER', 'NUMBER', 'TEXT', 'TEXT', 'NUMBER', 'NUMBER', 'NUMBER',
        'NUMBER', 'TEXT', 'TEXT', 'NUMBER', 'NUMBER', 'NUMBER', 'NUMBER', 'TEXT', 'TEXT',
        'NUMBER', 'NUMBER', 'NUMBER #', 'NUMBER #', 'TEXT', 'TEXT', 'NUMBER #', 'NUMBER #',
        'DATE', 'NUMBER #', 'NUMBER #', 'TEXT #',
    )
    for column, marker in enumerate(type_markers, start=1):
        sheet.cell(10, column, marker)

    headers = {
        1: 'Sl.\nNo.',
        2: 'Item Description',
        3: 'Item Code / Make',
        4: 'Quantity',
        5: 'Units',
        6: 'Estimated Rate',
        9: 'Addition / Deduction',
        10: 'Addition / Deduction Values',
        11: 'Currency Conversion against each Item',
        12: 'Quoted Currency in INR / Other Currency',
        13: 'BASIC RATE PER UNIT In Figures To be entered by the Bidder',
        14: 'Excise Duty',
        15: 'VAT',
        16: 'Freight Charges (Unloading & Stacking)',
        17: 'Any Other Taxes/Duties/Levies',
        20: 'GST RATE IN PERCENTAGE',
        53: 'TOTAL AMOUNT',
        54: 'TOTAL AMOUNT With Taxes',
        55: 'TOTAL AMOUNT In Words',
    }
    for column, value in headers.items():
        cell = sheet.cell(11, column, value)
        cell.font = Font(name='Arial', size=9, bold=True, color='FFFFFF')
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = cell_border
    sheet.row_dimensions[10].height = 16
    sheet.row_dimensions[11].height = 58

    for column in range(1, BOQ_COLUMN_COUNT + 1):
        cell = sheet.cell(12, column, float(f'{column}.0'))
        cell.font = Font(name='Arial', size=8, color='52657D')
        cell.fill = light_fill
        cell.alignment = Alignment(horizontal='center')
        cell.border = cell_border

    data_rows = []
    for index, item in enumerate(boq.items, start=1):
        row = BOQ_FIRST_ITEM_ROW + index - 1
        data_rows.append(row)
        values = {
            1: f'1.{index}',
            2: item.get('description', ''),
            3: item.get('item_code', ''),
            4: float(Decimal(str(item['quantity']))) if item.get('quantity') not in (None, '') else None,
            5: item.get('unit', ''),
            11: 'Full Conversion',
            12: 'INR',
        }
        for column, value in values.items():
            cell = sheet.cell(row, column, value)
            cell.font = normal_font
            cell.alignment = Alignment(vertical='top', wrap_text=column in {2, 3})
            cell.border = cell_border
        for column in range(1, BOQ_COLUMN_COUNT + 1):
            sheet.cell(row, column).border = cell_border
        for column in BOQ_INPUT_COLUMNS:
            cell = sheet.cell(row, column)
            cell.fill = input_fill
            cell.protection = bidder_input
            cell.alignment = Alignment(horizontal='center', vertical='center')
        base_formula = f'IF(D{row}="",M{row},D{row}*M{row})'
        adjustment_formula = f'IF(I{row}="Less(-)",-J{row},J{row})'
        taxable_formula = f'BA{row}+N{row}+O{row}+P{row}+Q{row}+{adjustment_formula}'
        sheet.cell(row, 53, f'=IFERROR({base_formula},0)')
        sheet.cell(row, 54, f'=IFERROR({taxable_formula}+({taxable_formula}*T{row}/100),0)')
        sheet.row_dimensions[row].height = 32

    summary_row = max(18, BOQ_FIRST_ITEM_ROW + len(data_rows))
    first_data_row = BOQ_FIRST_ITEM_ROW
    last_data_row = max(first_data_row, BOQ_FIRST_ITEM_ROW + len(data_rows) - 1)
    sheet.cell(summary_row, 1, 'Total in Figures')
    sheet.cell(summary_row, 53, f'=SUM(BA{first_data_row}:BA{last_data_row})')
    sheet.cell(summary_row, 54, f'=SUM(BB{first_data_row}:BB{last_data_row})')
    sheet.cell(summary_row + 1, 1, 'Quoted Rate in Figures')
    sheet.cell(summary_row + 1, 5, 'Select')
    sheet.cell(summary_row + 1, 13, '%')
    sheet.cell(summary_row + 1, 53, f'=BB{summary_row}')
    sheet.cell(summary_row + 1, 54, f'=BB{summary_row}')
    sheet.cell(summary_row + 2, 1, 'Quoted Rate in Words')
    sheet.merge_cells(start_row=summary_row + 2, start_column=3, end_row=summary_row + 2, end_column=BOQ_COLUMN_COUNT)
    sheet.cell(summary_row + 2, 3, 'INR')
    for row in range(summary_row, summary_row + 3):
        for column in range(1, BOQ_COLUMN_COUNT + 1):
            cell = sheet.cell(row, column)
            cell.border = cell_border
            cell.font = Font(name='Arial', size=9, bold=column in {1, 53, 54, 55})
        sheet.row_dimensions[row].height = 24

    adjustment_validation = DataValidation(type='list', formula1='"Excess(+),Less(-)"', allow_blank=True)
    sheet.add_data_validation(adjustment_validation)
    for row in data_rows:
        adjustment_validation.add(sheet.cell(row, 9))
    sheet.freeze_panes = f'A{BOQ_FIRST_ITEM_ROW}'
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.orientation = 'landscape'
    sheet.print_title_rows = '1:12'
    sheet.print_area = f'A1:BC{summary_row + 2}'
    sheet.protection.sheet = True
    sheet.protection.selectLockedCells = True
    sheet.protection.selectUnlockedCells = True

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def serialize_tender_boq_sheet(tender, boq):
    content = bytes(boq.generated_workbook) if boq.generated_workbook else build_tender_boq_workbook(tender, boq)
    workbook = load_workbook(BytesIO(content), data_only=False, read_only=False)
    sheet = workbook[BOQ_SHEET_NAME]

    def serialize_value(value):
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if hasattr(value, 'isoformat'):
            return value.isoformat()
        return str(value)

    return {
        'name': sheet.title,
        'max_row': sheet.max_row,
        'max_column': sheet.max_column,
        'rows': [
            [serialize_value(sheet.cell(row, column).value) for column in range(1, sheet.max_column + 1)]
            for row in range(1, sheet.max_row + 1)
        ],
        'merged_ranges': [
            {
                'min_row': merged.min_row,
                'max_row': merged.max_row,
                'min_column': merged.min_col,
                'max_column': merged.max_col,
            }
            for merged in sheet.merged_cells.ranges
        ],
        'column_widths': {
            str(column): sheet.column_dimensions[get_column_letter(column)].width
            for column in range(1, sheet.max_column + 1)
        },
        'freeze_panes': sheet.freeze_panes,
    }


def ensure_tender_boq(tender, actor=None):
    database = tender._state.db or 'default'
    existing = TenderBOQ.objects.using(database).select_for_update().filter(tender_id=tender.pk).first()
    if existing is not None:
        return existing, False

    items = build_tender_boq_items(tender)
    boq = TenderBOQ.objects.using(database).create(
        tender_id=tender.pk,
        created_by=actor or tender.created_by,
        contract_number='',
        items=items,
        pricing_fields=BOQ_PRICING_FIELDS,
        finalized_at=timezone.now(),
    )
    boq.generated_workbook = build_tender_boq_workbook(tender, boq)
    boq.save(update_fields=['generated_workbook'])
    return boq, True


def backfill_published_tender_boqs(using='default'):
    published_statuses = (
        Tender.Status.PUBLISHED,
        Tender.Status.ACTIVE,
        Tender.Status.CLOSED,
        Tender.Status.AWARDED,
    )
    tender_ids = (
        Tender.objects.using(using)
        .filter(
            Q(status__in=published_statuses)
            | Q(status=Tender.Status.CANCELLED, publication_date__isnull=False),
            boq__isnull=True,
        )
        .order_by('pk')
        .values_list('pk', flat=True)
    )
    created_count = 0
    for tender_id in tender_ids.iterator(chunk_size=100):
        with transaction.atomic(using=using):
            tender = (
                Tender.objects.using(using)
                .select_related('organisation', 'created_by')
                .prefetch_related('equipment')
                .get(pk=tender_id)
            )
            _, created = ensure_tender_boq(tender)
            created_count += int(created)
    return created_count


def _normalized_cell_value(value):
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return format(Decimal(str(value)).normalize(), 'f')
    return ' '.join(str(value).split())


def parse_tender_boq_workbook(upload, tender, boq):
    try:
        uploaded_workbook = load_workbook(upload, data_only=False)
        reference_workbook = load_workbook(BytesIO(bytes(boq.generated_workbook)), data_only=False)
    except (InvalidFileException, BadZipFile, OSError, ValueError) as error:
        raise ValidationError({'file': 'Upload the completed NLETA BOQ workbook downloaded for this tender.'}) from error

    if uploaded_workbook.sheetnames != reference_workbook.sheetnames:
        raise ValidationError({'file': 'The workbook must use the generated NLETA BOQ sheets.'})
    if BOQ_SHEET_NAME not in uploaded_workbook.sheetnames:
        raise ValidationError({'file': 'The workbook must contain the NLETA BOQ worksheet.'})
    uploaded_sheet = uploaded_workbook[BOQ_SHEET_NAME]
    reference_sheet = reference_workbook[BOQ_SHEET_NAME]
    if set(str(item) for item in uploaded_sheet.merged_cells.ranges) != set(
        str(item) for item in reference_sheet.merged_cells.ranges
    ):
        raise ValidationError({'file': 'The workbook structure was changed.'})

    item_count = len(boq.items)
    allowed_cells = {'B8'}
    allowed_cells.update(
        f'{column}{row}'
        for row in range(BOQ_FIRST_ITEM_ROW, BOQ_FIRST_ITEM_ROW + item_count)
        for column in ('I', 'J', 'M', 'N', 'O', 'P', 'Q', 'T')
    )
    last_checked_row = max(uploaded_sheet.max_row, reference_sheet.max_row)
    last_checked_column = max(uploaded_sheet.max_column, reference_sheet.max_column)
    for row in range(1, last_checked_row + 1):
        for column in range(1, last_checked_column + 1):
            cell_name = uploaded_sheet.cell(row, column).coordinate
            if cell_name in allowed_cells:
                continue
            if _normalized_cell_value(uploaded_sheet.cell(row, column).value) != _normalized_cell_value(
                reference_sheet.cell(row, column).value
            ):
                raise ValidationError({'file': 'Tender BOQ details or the NLETA template were changed.'})

    normalized_rows = []
    configured_fields = set(boq.pricing_fields or [])
    for index in range(item_count):
        row = BOQ_FIRST_ITEM_ROW + index
        charges = {
            field: uploaded_sheet.cell(row, column).value
            for field, column in BOQ_INPUT_COLUMN_LABELS.items()
            if field in configured_fields
        }
        unsupported_pricing = {
            field: uploaded_sheet.cell(row, column).value
            for field, column in BOQ_INPUT_COLUMN_LABELS.items()
            if field not in configured_fields and uploaded_sheet.cell(row, column).value not in (None, '')
        }
        if unsupported_pricing:
            raise ValidationError({'items': {index: 'The workbook contains values in unsupported pricing fields.'}})
        item = {
            'bidder_rate': uploaded_sheet.cell(row, 13).value,
            'charges': charges,
        }
        if 'adjustment_amount' in configured_fields:
            direction = uploaded_sheet.cell(row, 9).value
            if direction in (None, '', 'Excess(+)'):
                item['adjustment_type'] = 'addition'
            elif str(direction).strip() == 'Less(-)':
                item['adjustment_type'] = 'deduction'
            else:
                raise ValidationError({'items': {index: 'Choose Excess(+) or Less(-) for the adjustment.'}})
        elif uploaded_sheet.cell(row, 9).value not in (None, ''):
            raise ValidationError({'items': {index: 'An adjustment is not configured for this BOQ.'}})
        normalized_rows.append(item)

    uploaded_workbook.close()
    reference_workbook.close()
    return {'items': normalized_rows, 'remarks': ''}


def tender_boq_download_response(tender, boq):
    content = bytes(boq.generated_workbook) if boq.generated_workbook else build_tender_boq_workbook(tender, boq)
    response = HttpResponse(
        content,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    filename = get_valid_filename(f'{tender.tender_reference}-BOQ.xlsx')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
