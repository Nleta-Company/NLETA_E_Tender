import hashlib
import io
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path, PurePath
from urllib.error import URLError
from urllib.request import urlopen
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.http import content_disposition_header
from rest_framework.exceptions import APIException
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import Corrigendum, Tender, TenderAttachment, TenderDocumentVersion
from .services import create_supabase_signed_url, upload_supabase_private_file


NAVY = colors.HexColor('#153b68')
PALE_BLUE = colors.HexColor('#eaf1f8')
PALE_GREY = colors.HexColor('#f4f6f8')
TEXT = colors.HexColor('#26364a')
MUTED = colors.HexColor('#64748b')
BORDER = colors.HexColor('#d6dee8')

TENDER_FIELDS = (
    'tender_reference',
    'tender_title',
    'work_category',
    'tender_type',
    'description',
    'project_name',
    'project_location',
    'site_address',
    'department_division',
    'contact_person',
    'contact_email',
    'contact_number',
    'scope_category',
    'detailed_work_description',
    'maintenance_frequency',
    'breakdown_response_requirements',
    'emergency_support_requirements',
    'expected_deliverables',
    'technical_specifications',
    'safety_requirements',
    'performance_requirements',
    'inspection_requirements',
    'special_conditions',
    'minimum_experience',
    'similar_work_experience',
    'required_licences',
    'technical_manpower',
    'required_certifications',
    'financial_eligibility',
    'other_eligibility',
    'required_documents',
    'estimated_value',
    'tender_fee',
    'emd_amount',
    'emd_exemption_conditions',
    'contract_duration',
    'payment_terms',
    'applicable_taxes',
    'commercial_conditions',
    'publication_date',
    'document_download_start',
    'document_download_end',
    'pre_bid_meeting',
    'clarification_deadline',
    'bid_submission_start',
    'bid_submission_deadline',
    'technical_bid_opening',
    'financial_bid_opening',
    'general_terms',
    'contract_conditions',
    'warranty',
    'penalties',
    'delay_conditions',
    'safety_responsibilities',
)

FIELD_SECTIONS = (
    ('Scope of Work', (
        ('Tender summary', 'description'),
        ('Service / contract model', 'scope_category'),
        ('Detailed scope', 'detailed_work_description'),
        ('Maintenance frequency', 'maintenance_frequency'),
        ('Breakdown response', 'breakdown_response_requirements'),
        ('Emergency support', 'emergency_support_requirements'),
        ('Expected deliverables', 'expected_deliverables'),
    )),
    ('Technical Requirements', (
        ('Technical specifications', 'technical_specifications'),
        ('Safety requirements', 'safety_requirements'),
        ('Performance requirements', 'performance_requirements'),
        ('Inspection requirements / applicable standards', 'inspection_requirements'),
    )),
    ('Eligibility and Bid Documents', (
        ('Minimum experience', 'minimum_experience'),
        ('Similar work experience', 'similar_work_experience'),
        ('Required licences', 'required_licences'),
        ('Technical manpower', 'technical_manpower'),
        ('Required certifications', 'required_certifications'),
        ('Financial eligibility', 'financial_eligibility'),
        ('Other eligibility criteria', 'other_eligibility'),
    )),
    ('Commercial and Contract Details', (
        ('Estimated tender value', 'estimated_value'),
        ('Tender document fee', 'tender_fee'),
        ('EMD / earnest money', 'emd_amount'),
        ('EMD exemption conditions', 'emd_exemption_conditions'),
        ('Contract duration', 'contract_duration'),
        ('Payment terms', 'payment_terms'),
        ('Applicable taxes', 'applicable_taxes'),
        ('Commercial conditions', 'commercial_conditions'),
    )),
    ('Terms and Conditions', (
        ('General terms and conditions', 'general_terms'),
        ('Special conditions', 'special_conditions'),
        ('Contract conditions', 'contract_conditions'),
        ('Warranty', 'warranty'),
        ('Penalties', 'penalties'),
        ('Delay conditions', 'delay_conditions'),
        ('Safety responsibilities', 'safety_responsibilities'),
    )),
)

DATE_FIELDS = {
    'publication_date',
    'document_download_start',
    'document_download_end',
    'pre_bid_meeting',
    'clarification_deadline',
    'bid_submission_start',
    'bid_submission_deadline',
    'technical_bid_opening',
    'financial_bid_opening',
}

NLETA_CONTACT = {
    'phones': '+91 9990058799 | +91 9211693664 | +91 9990029597',
    'emails': 'info@nleta.org.in | inspnleta@gmail.com | admissionnleta@gmail.com',
    'address': 'Ghaziabad, Uttar Pradesh, India',
    'instagram': 'https://www.instagram.com/nleta.inspection/',
    'facebook': 'https://www.facebook.com/profile.php?id=61580488436014',
}


class TenderDocumentStorageError(APIException):
    status_code = 503
    default_detail = 'Tender document storage is temporarily unavailable.'
    default_code = 'tender_document_storage_unavailable'


def _json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def build_tender_document_snapshot(tender, version_number, source, source_corrigendum=None):
    organisation = tender.organisation
    equipment = [
        {
            'equipment_type': item.equipment_type,
            'quantity': item.quantity,
            'manufacturer': item.manufacturer,
            'model': item.model,
            'rated_capacity': item.rated_capacity,
            'floors_stops': item.floors_stops,
            'installation_year': item.installation_year,
            'machine_type': item.machine_type,
            'existing_condition': item.existing_condition,
            'site_details': item.site_details,
        }
        for item in tender.equipment.order_by('pk')
    ]
    attachments = [
        {
            'title': attachment.title,
            'category': attachment.category,
            'uploaded_at': _json_value(attachment.uploaded_at),
        }
        for attachment in tender.attachments.order_by('pk')
    ]
    corrigenda = [
        {
            'amendment_number': item.amendment_number,
            'issue_date': _json_value(item.issue_date),
            'amendment_type': item.get_amendment_type_display(),
            'reason': item.reason,
            'details': item.details,
            'revised_bid_submission_deadline': _json_value(item.revised_bid_submission_deadline),
            'revised_document_title': item.revised_document_title,
        }
        for item in tender.corrigenda.filter(status=Corrigendum.Status.PUBLISHED).order_by('amendment_number')
    ]
    source_details = None
    if source_corrigendum is not None:
        source_details = {
            'amendment_number': source_corrigendum.amendment_number,
            'issue_date': _json_value(source_corrigendum.issue_date),
            'reason': source_corrigendum.reason,
            'details': source_corrigendum.details,
        }

    organisation_type = organisation.get_organisation_type_display()
    organisation_data = {
        'name': organisation.organisation_name,
        'type': organisation_type,
        'registration_number': organisation.registration_number,
        'registered_address': organisation.registered_address,
        'state': organisation.state,
        'district': organisation.district,
        'pin_code': organisation.pin_code,
        'authorised_representative': organisation.authorised_representative,
        'designation': organisation.designation,
        'official_email': organisation.official_email,
        'mobile_number': organisation.mobile_number,
    }
    tender_data = {
        field: _json_value(getattr(tender, field))
        for field in TENDER_FIELDS
    }
    return {
        'version_number': version_number,
        'source': source,
        'source_corrigendum': source_details,
        'generated_at': timezone.now().isoformat(),
        'tender': tender_data,
        'organisation': organisation_data,
        'equipment': equipment,
        'attachments': attachments,
        'published_corrigenda': corrigenda,
    }


def _safe_text(value):
    if value is None or value == '':
        return '-'
    if isinstance(value, list):
        return '\n'.join(f'- {item}' for item in value) if value else '-'
    text = str(value).replace('₹', 'INR ')
    return text.translate({
        0x2013: '-',
        0x2014: '-',
        0x2018: "'",
        0x2019: "'",
        0x201C: '"',
        0x201D: '"',
        0x2022: '-',
    })


def _paragraph(value, style):
    safe = escape(_safe_text(value)).replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br/>')
    return Paragraph(safe, style)


def _format_date(value):
    if not value:
        return 'Not specified'
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.strftime('%d %b %Y')
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return date.fromisoformat(value).strftime('%d %b %Y')
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return _safe_text(value)
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_default_timezone())
    parsed = timezone.localtime(parsed, ZoneInfo('Asia/Kolkata'))
    return parsed.strftime('%d %b %Y, %I:%M %p IST')


def _format_currency(value):
    if value in (None, ''):
        return '-'
    try:
        return f'INR {Decimal(str(value)):,.2f}'
    except (InvalidOperation, ValueError):
        return _safe_text(value)


def _document_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='TenderTitle',
        parent=styles['Title'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=NAVY,
        alignment=TA_LEFT,
        spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name='TenderSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=MUTED,
    ))
    styles.add(ParagraphStyle(
        name='TenderSection',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=15,
        textColor=NAVY,
        spaceBefore=13,
        spaceAfter=7,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name='TenderLabel',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        textColor=MUTED,
    ))
    styles.add(ParagraphStyle(
        name='TenderBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=TEXT,
        wordWrap='LTR',
    ))
    styles.add(ParagraphStyle(
        name='TenderSmall',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=10,
        textColor=TEXT,
    ))
    styles.add(ParagraphStyle(
        name='TenderTableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=9,
        textColor=colors.white,
    ))
    styles.add(ParagraphStyle(
        name='TenderContact',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=12,
        textColor=TEXT,
    ))
    return styles


def _table_style(header=False):
    commands = [
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.45, BORDER),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]
    if header:
        commands.extend([
            ('BACKGROUND', (0, 0), (-1, 0), NAVY),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, PALE_GREY]),
        ])
    else:
        commands.extend([
            ('BACKGROUND', (0, 0), (0, -1), PALE_BLUE),
            ('ROWBACKGROUNDS', (1, 0), (1, -1), [colors.white, PALE_GREY]),
        ])
    return TableStyle(commands)


def _field_table(items, styles, width):
    rows = []
    for label, value, field_name in items:
        if field_name in DATE_FIELDS:
            value = _format_date(value)
        elif field_name in {'estimated_value', 'tender_fee', 'emd_amount'}:
            value = _format_currency(value)
        rows.append([
            _paragraph(label, styles['TenderLabel']),
            _paragraph(value, styles['TenderBody']),
        ])
    table = Table(
        rows,
        colWidths=[1.75 * inch, width - (1.75 * inch)],
        hAlign='LEFT',
        splitByRow=1,
        splitInRow=1,
    )
    table.setStyle(_table_style())
    return table


def _section(title, items, tender, styles, width):
    rows = [(label, tender.get(field), field) for label, field in items]
    return [
        Paragraph(escape(title), styles['TenderSection']),
        _field_table(rows, styles, width),
    ]


class NumberedCanvas(Canvas):
    def __init__(self, *args, reference='', **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self.reference = reference

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        page_count = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_chrome(page_count)
            Canvas.showPage(self)
        Canvas.save(self)

    def _draw_page_chrome(self, page_count):
        page_width, page_height = A4
        self.saveState()
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.6)
        self.line(42, page_height - 37, page_width - 42, page_height - 37)
        self.setFont('Helvetica-Bold', 8)
        self.setFillColor(NAVY)
        self.drawString(42, page_height - 29, 'NLETA E-TENDER DOCUMENT')
        self.setFont('Helvetica', 7.5)
        self.setFillColor(MUTED)
        self.drawRightString(page_width - 42, page_height - 29, self.reference)
        self.line(42, 34, page_width - 42, 34)
        self.drawString(42, 22, 'NLETA | Ghaziabad, Uttar Pradesh, India')
        self.drawRightString(page_width - 42, 22, f'Page {self._pageNumber} of {page_count}')
        self.restoreState()


def render_tender_document_pdf(snapshot, draft=False):
    output = io.BytesIO()
    page_width, _page_height = A4
    usable_width = page_width - 84
    styles = _document_styles()
    tender = snapshot['tender']
    organisation = snapshot['organisation']
    source_corrigendum = snapshot.get('source_corrigendum')

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=42,
        rightMargin=42,
        topMargin=55,
        bottomMargin=48,
        title=f"{tender.get('tender_title') or 'Tender'} - NLETA",
        author='NLETA e-Tender',
        subject=f"Tender Reference {tender.get('tender_reference') or ''}",
    )
    story = []
    logo_path = Path(settings.BASE_DIR).parent / 'frontend' / 'src' / 'main-website' / 'assets' / 'logo.png'
    if logo_path.is_file():
        logo_reader = ImageReader(str(logo_path))
        logo_width, logo_height = logo_reader.getSize()
        logo = Image(str(logo_path), width=0.95 * inch, height=0.95 * inch * logo_height / logo_width)
        logo.hAlign = 'LEFT'
        heading = [
            Paragraph('NLETA', styles['TenderTitle']),
            Paragraph('NLETA E-TENDER DOCUMENT', styles['TenderSubtitle']),
            Paragraph('Issued tender particulars and conditions', styles['TenderSubtitle']),
        ]
        title_table = Table([[logo, heading]], colWidths=[1.15 * inch, usable_width - 1.15 * inch])
        title_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(title_table)
    else:
        story.extend([
            Paragraph('NLETA E-TENDER DOCUMENT', styles['TenderTitle']),
            Paragraph('Issued tender particulars and conditions', styles['TenderSubtitle']),
        ])

    version_label = 'DRAFT PREVIEW - NOT ISSUED' if draft else f"DOCUMENT VERSION {snapshot.get('version_number', 1)}"
    if source_corrigendum:
        version_label += f" | REVISION AFTER AMENDMENT {source_corrigendum.get('amendment_number')}"
    story.extend([
        Spacer(1, 10),
        Paragraph(escape(version_label), styles['TenderSubtitle']),
        Spacer(1, 8),
        Paragraph(escape(_safe_text(tender.get('tender_title'))), styles['TenderTitle']),
        Paragraph(
            f"Reference: {escape(_safe_text(tender.get('tender_reference')))}",
            styles['TenderSubtitle'],
        ),
    ])

    notice_items = [
        ('Issuing organisation', organisation.get('name'), 'organisation_name'),
        ('Organisation type', organisation.get('type'), 'organisation_type'),
        ('Registration number', organisation.get('registration_number'), 'registration_number'),
        ('Registered address', organisation.get('registered_address'), 'registered_address'),
        ('District / State / PIN', ' / '.join(filter(None, [
            organisation.get('district'),
            organisation.get('state'),
            organisation.get('pin_code'),
        ])), 'address'),
        ('Department / division', tender.get('department_division'), 'department_division'),
        ('Work category', tender.get('work_category'), 'work_category'),
        ('Tender type', tender.get('tender_type'), 'tender_type'),
        ('Project', tender.get('project_name'), 'project_name'),
        ('Project location', tender.get('project_location'), 'project_location'),
        ('Site address', tender.get('site_address'), 'site_address'),
        ('Tender contact', tender.get('contact_person'), 'contact_person'),
        ('Contact email', tender.get('contact_email'), 'contact_email'),
        ('Contact number', tender.get('contact_number'), 'contact_number'),
        ('Authorised representative', organisation.get('authorised_representative'), 'authorised_representative'),
        ('Representative designation', organisation.get('designation'), 'designation'),
        ('Organisation email', organisation.get('official_email'), 'official_email'),
        ('Organisation phone', organisation.get('mobile_number'), 'mobile_number'),
    ]
    story.extend([
        Paragraph('Notice Inviting Tender', styles['TenderSection']),
        _field_table(notice_items, styles, usable_width),
    ])

    story.append(Paragraph('Tender Schedule', styles['TenderSection']))
    schedule = [
        ('Publication date', 'publication_date'),
        ('Document download start', 'document_download_start'),
        ('Document download end', 'document_download_end'),
        ('Pre-bid meeting', 'pre_bid_meeting'),
        ('Clarification deadline', 'clarification_deadline'),
        ('Bid submission start', 'bid_submission_start'),
        ('Bid submission deadline', 'bid_submission_deadline'),
        ('Technical bid opening', 'technical_bid_opening'),
        ('Financial bid opening', 'financial_bid_opening'),
    ]
    schedule_rows = [[
        _paragraph('Milestone', styles['TenderTableHeader']),
        _paragraph('Date and time (IST)', styles['TenderTableHeader']),
    ]]
    for label, field in schedule:
        schedule_rows.append([
            _paragraph(label, styles['TenderSmall']),
            _paragraph(_format_date(tender.get(field)), styles['TenderSmall']),
        ])
    schedule_table = Table(schedule_rows, colWidths=[2.6 * inch, usable_width - (2.6 * inch)], repeatRows=1)
    schedule_table.setStyle(_table_style(header=True))
    story.append(schedule_table)

    story.extend([
        Paragraph('Equipment and Item Schedule', styles['TenderSection']),
    ])
    equipment_rows = [[
        _paragraph('Item / type', styles['TenderTableHeader']),
        _paragraph('Qty', styles['TenderTableHeader']),
        _paragraph('Make / model', styles['TenderTableHeader']),
        _paragraph('Capacity / floors', styles['TenderTableHeader']),
        _paragraph('Condition / site', styles['TenderTableHeader']),
    ]]
    for item in snapshot.get('equipment', []):
        equipment_rows.append([
            _paragraph(item.get('equipment_type'), styles['TenderSmall']),
            _paragraph(item.get('quantity'), styles['TenderSmall']),
            _paragraph(' / '.join(filter(None, [item.get('manufacturer'), item.get('model')])), styles['TenderSmall']),
            _paragraph(' / '.join(filter(None, [item.get('rated_capacity'), item.get('floors_stops')])), styles['TenderSmall']),
            _paragraph(' / '.join(filter(None, [item.get('existing_condition'), item.get('site_details')])), styles['TenderSmall']),
        ])
    if len(equipment_rows) == 1:
        equipment_rows.append([_paragraph('No equipment schedule provided', styles['TenderSmall'])] + [''] * 4)
    equipment_table = Table(
        equipment_rows,
        colWidths=[1.18 * inch, 0.42 * inch, 1.18 * inch, 1.32 * inch, usable_width - (4.10 * inch)],
        repeatRows=1,
    )
    equipment_table.setStyle(_table_style(header=True))
    story.append(equipment_table)

    for title, items in FIELD_SECTIONS:
        story.extend(_section(title, items, tender, styles, usable_width))

    story.append(Paragraph('Required Bid Documents', styles['TenderSection']))
    required_documents = tender.get('required_documents') or []
    document_rows = [[
        _paragraph('No.', styles['TenderTableHeader']),
        _paragraph('Document / compliance item', styles['TenderTableHeader']),
    ]]
    if required_documents:
        document_rows.extend([
            [_paragraph(index, styles['TenderSmall']), _paragraph(item, styles['TenderSmall'])]
            for index, item in enumerate(required_documents, start=1)
        ])
    else:
        document_rows.append([
            _paragraph('-', styles['TenderSmall']),
            _paragraph('No bid documents specified', styles['TenderSmall']),
        ])
    document_table = Table(document_rows, colWidths=[0.6 * inch, usable_width - (0.6 * inch)], repeatRows=1)
    document_table.setStyle(_table_style(header=True))
    story.append(document_table)

    story.append(Paragraph('Tender Attachments', styles['TenderSection']))
    attachment_rows = [[
        _paragraph('No.', styles['TenderTableHeader']),
        _paragraph('Document title', styles['TenderTableHeader']),
        _paragraph('Category', styles['TenderTableHeader']),
        _paragraph('Uploaded', styles['TenderTableHeader']),
    ]]
    attachments = snapshot.get('attachments', [])
    if attachments:
        attachment_rows.extend([
            [
                _paragraph(index, styles['TenderSmall']),
                _paragraph(item.get('title'), styles['TenderSmall']),
                _paragraph(item.get('category'), styles['TenderSmall']),
                _paragraph(_format_date(item.get('uploaded_at')), styles['TenderSmall']),
            ]
            for index, item in enumerate(attachments, start=1)
        ])
    else:
        attachment_rows.append([
            _paragraph('-', styles['TenderSmall']),
            _paragraph('No tender attachments provided', styles['TenderSmall']),
            _paragraph('-', styles['TenderSmall']),
            _paragraph('-', styles['TenderSmall']),
        ])
    attachment_table = Table(
        attachment_rows,
        colWidths=[0.45 * inch, 2.9 * inch, 1.5 * inch, usable_width - (4.85 * inch)],
        repeatRows=1,
    )
    attachment_table.setStyle(_table_style(header=True))
    story.append(attachment_table)

    published_corrigenda = snapshot.get('published_corrigenda', [])
    if published_corrigenda:
        story.append(Paragraph('Published Corrigenda / Amendments', styles['TenderSection']))
        corrigendum_rows = [[
            _paragraph('Amendment', styles['TenderTableHeader']),
            _paragraph('Date / type', styles['TenderTableHeader']),
            _paragraph('Reason and details', styles['TenderTableHeader']),
        ]]
        for item in published_corrigenda:
            details = '\n'.join(filter(None, [
                item.get('reason'),
                item.get('details'),
                (
                    f"Revised bid deadline: {_format_date(item.get('revised_bid_submission_deadline'))}"
                    if item.get('revised_bid_submission_deadline') else '',
                )[0],
                item.get('revised_document_title'),
            ]))
            corrigendum_rows.append([
                _paragraph(f"Amendment No. {item.get('amendment_number')}", styles['TenderSmall']),
                _paragraph(f"{_safe_text(item.get('issue_date'))} / {_safe_text(item.get('amendment_type'))}", styles['TenderSmall']),
                _paragraph(details, styles['TenderSmall']),
            ])
        corrigendum_table = Table(
            corrigendum_rows,
            colWidths=[1.2 * inch, 1.3 * inch, usable_width - (2.5 * inch)],
            repeatRows=1,
        )
        corrigendum_table.setStyle(_table_style(header=True))
        story.append(corrigendum_table)

    story.extend([
        Paragraph('NLETA Support Contact', styles['TenderSection']),
        _field_table([
            ('Phone', NLETA_CONTACT['phones'], 'phone'),
            ('Email', NLETA_CONTACT['emails'], 'email'),
            ('Address', NLETA_CONTACT['address'], 'address'),
            ('Instagram', NLETA_CONTACT['instagram'], 'instagram'),
            ('Facebook', NLETA_CONTACT['facebook'], 'facebook'),
        ], styles, usable_width),
        Spacer(1, 10),
        Paragraph(
            'This document is generated from the tender information recorded in the NLETA portal. '
            'Only the issuing organisation-provided conditions and published amendments are represented. '
            'Unspecified information is marked as not specified.',
            styles['TenderSmall'],
        ),
    ])

    canvasmaker = lambda *args, **kwargs: NumberedCanvas(
        *args,
        reference=_safe_text(tender.get('tender_reference')),
        **kwargs,
    )

    def draw_draft_watermark(canvas, _document):
        if not draft:
            return
        canvas.saveState()
        canvas.translate(page_width / 2, _page_height / 2)
        canvas.rotate(38)
        canvas.setFillColor(colors.HexColor('#e9edf2'))
        canvas.setFont('Helvetica-Bold', 31)
        canvas.drawCentredString(0, 0, 'DRAFT - NOT ISSUED')
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=draw_draft_watermark,
        onLaterPages=draw_draft_watermark,
        canvasmaker=canvasmaker,
    )
    return output.getvalue()


def create_tender_document_version(tender, source, actor=None, source_corrigendum=None):
    if not all((
        settings.SUPABASE_URL,
        settings.SUPABASE_SERVICE_ROLE_KEY,
        settings.SUPABASE_STORAGE_BUCKET,
    )):
        raise TenderDocumentStorageError('Supabase private document storage is not configured.')

    with transaction.atomic():
        locked_tender = Tender.objects.select_for_update().select_related('organisation').get(pk=tender.pk)
        if source_corrigendum is not None:
            source_corrigendum = Corrigendum.objects.select_for_update().get(pk=source_corrigendum.pk)
            if (
                source_corrigendum.tender_id != locked_tender.pk
                or source_corrigendum.status != Corrigendum.Status.PUBLISHED
            ):
                raise ValueError('Only a published amendment for this tender can create a document version.')
            existing = TenderDocumentVersion.objects.filter(source_corrigendum=source_corrigendum).first()
            if existing:
                return existing
        elif source == TenderDocumentVersion.Source.LEGACY:
            latest = TenderDocumentVersion.objects.filter(tender=locked_tender).first()
            if latest:
                return latest
        elif source == TenderDocumentVersion.Source.PUBLICATION:
            existing = TenderDocumentVersion.objects.filter(
                tender=locked_tender,
                source=source,
                source_corrigendum__isnull=True,
            ).first()
            if existing:
                return existing

        latest_version = TenderDocumentVersion.objects.filter(tender=locked_tender).aggregate(
            max_version=Max('version_number'),
        )['max_version'] or 0
        version_number = latest_version + 1
        snapshot = build_tender_document_snapshot(
            locked_tender,
            version_number,
            source,
            source_corrigendum=source_corrigendum,
        )
        pdf_bytes = render_tender_document_pdf(snapshot)
        sha256 = hashlib.sha256(pdf_bytes).hexdigest()
        filename = f'{locked_tender.tender_reference}-v{version_number}.pdf'
        upload = SimpleUploadedFile(filename, pdf_bytes, content_type='application/pdf')
        try:
            object_path = upload_supabase_private_file(
                upload,
                f'organisation/{locked_tender.organisation_id}/tenders/{locked_tender.pk}/documents',
            )
        except (URLError, OSError, TimeoutError, ValueError) as error:
            raise TenderDocumentStorageError(
                'Supabase Storage could not save the generated tender document.',
            ) from error
        if not object_path:
            raise TenderDocumentStorageError('Supabase Storage did not confirm the generated tender document.')
        return TenderDocumentVersion.objects.create(
            tender=locked_tender,
            source_corrigendum=source_corrigendum,
            version_number=version_number,
            source=source,
            snapshot=snapshot,
            pdf_file=object_path,
            sha256=sha256,
            generated_by=actor,
        )


def latest_tender_document_version(tender):
    return TenderDocumentVersion.objects.filter(tender=tender).order_by('-version_number').first()


def ensure_issued_tender_document(tender, actor=None):
    latest = latest_tender_document_version(tender)
    if latest:
        return latest
    return create_tender_document_version(
        tender,
        TenderDocumentVersion.Source.LEGACY,
        actor=actor,
    )


def read_tender_document_version(version, download=False):
    if not version.pdf_file:
        raise TenderDocumentStorageError('The generated tender document file is not available.')
    object_path = version.pdf_file.name
    if version.pdf_file.storage.exists(object_path):
        with version.pdf_file.open('rb') as pdf_file:
            pdf_bytes = pdf_file.read()
    else:
        signed_url = create_supabase_signed_url(object_path, expires_seconds=120, download=download)
        if not signed_url:
            raise TenderDocumentStorageError('Supabase Storage could not provide the generated document.')
        with urlopen(signed_url, timeout=20) as response:
            if response.status < 200 or response.status >= 300:
                raise TenderDocumentStorageError('Supabase Storage could not retrieve the generated document.')
            pdf_bytes = response.read()
    if hashlib.sha256(pdf_bytes).hexdigest() != version.sha256:
        raise TenderDocumentStorageError('The stored tender document failed its integrity check.')
    return pdf_bytes


def tender_document_response(pdf_bytes, tender, version_number=None, download=False, draft=False):
    from django.http import HttpResponse
    from django.utils.text import get_valid_filename

    suffix = 'draft' if draft else f'v{version_number or 1}'
    filename = get_valid_filename(f'{tender.tender_reference}-{suffix}.pdf')
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = content_disposition_header(download, filename)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


ATTACHMENT_CONTENT_TYPES = {
    '.pdf': 'application/pdf',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
}


def attachment_file_extension(attachment):
    file_name = str(getattr(getattr(attachment, 'file', None), 'name', '') or '')
    if not file_name:
        return ''
    return PurePath(file_name.replace('\\', '/')).suffix.lower()


def attachment_content_type(attachment):
    return ATTACHMENT_CONTENT_TYPES.get(
        attachment_file_extension(attachment),
        'application/octet-stream',
    )


def _match_attachment(attachments, categories, title_terms=()):
    normalized_categories = {value.casefold() for value in categories}
    for attachment in attachments:
        category = (attachment.category or '').strip().casefold()
        if category in normalized_categories:
            return attachment
    for attachment in attachments:
        title = (attachment.title or '').strip().casefold()
        if any(term in title for term in title_terms):
            return attachment
    return None


def find_uploaded_tender_attachment(tender, attachment_id=None, doc_type=''):
    if attachment_id is not None and str(attachment_id).strip():
        return tender.attachments.filter(pk=attachment_id).first()

    attachments = list(tender.attachments.order_by('id'))
    if not attachments:
        return None

    normalized = (doc_type or '').strip().lower()
    if normalized == 'boq':
        return _match_attachment(attachments, ('boq',), ('bill of quantities', 'boq'))
    if normalized == 'nit':
        return (
            _match_attachment(attachments, ('nit',), ('notice inviting tender', 'nit'))
            or _match_attachment(attachments, ('tender document',), ('tender document', 'terms & conditions'))
            or next((item for item in attachments if attachment_file_extension(item) == '.pdf'), None)
        )
    if normalized == 'technical_specifications':
        return _match_attachment(attachments, ('technical specifications',), ('technical specification',))
    if normalized == 'scope_of_work':
        return _match_attachment(attachments, ('scope of work',), ('scope of work',))
    if normalized == 'drawings':
        return _match_attachment(attachments, ('drawings',), ('drawing', 'layout', 'gad'))
    if normalized == 'supporting_documents':
        return _match_attachment(attachments, ('supporting documents',), ('supporting document',))

    return (
        _match_attachment(attachments, ('tender document',), ('tender document', 'terms & conditions'))
        or _match_attachment(attachments, ('nit',), ('notice inviting tender', 'nit'))
        or next((item for item in attachments if attachment_file_extension(item) == '.pdf'), None)
    )


def read_tender_attachment_bytes(attachment, download=False):
    if not attachment or not attachment.file:
        raise TenderDocumentStorageError('The uploaded tender file is not available.')
    object_path = attachment.file.name
    if attachment.file.storage.exists(object_path):
        with attachment.file.open('rb') as stored_file:
            return stored_file.read()
    if not all((
        settings.SUPABASE_URL,
        settings.SUPABASE_SERVICE_ROLE_KEY,
        settings.SUPABASE_STORAGE_BUCKET,
    )):
        raise TenderDocumentStorageError('Supabase private document storage is not configured.')
    signed_url = create_supabase_signed_url(object_path, expires_seconds=120, download=download)
    if not signed_url:
        raise TenderDocumentStorageError('Supabase Storage could not provide the uploaded tender document.')
    with urlopen(signed_url, timeout=20) as response:
        if response.status < 200 or response.status >= 300:
            raise TenderDocumentStorageError('Supabase Storage could not retrieve the uploaded tender document.')
        return response.read()


def tender_attachment_response(file_bytes, tender, attachment, download=False):
    from django.http import HttpResponse
    from django.utils.text import get_valid_filename

    extension = attachment_file_extension(attachment) or '.pdf'
    raw_name = (attachment.title or attachment.category or 'tender-document').strip()
    filename_base = get_valid_filename(f'{tender.tender_reference}-{raw_name}') or 'tender-document'
    if not filename_base.lower().endswith(extension):
        filename_base = f'{filename_base}{extension}'
    response = HttpResponse(file_bytes, content_type=attachment_content_type(attachment))
    response['Content-Disposition'] = content_disposition_header(download, filename_base)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
