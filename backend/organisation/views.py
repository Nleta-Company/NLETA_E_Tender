import logging
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from urllib.error import URLError
from uuid import UUID

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, OuterRef, Prefetch, Q, Subquery
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.text import get_valid_filename
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.reverse import reverse
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import APIException, ValidationError

from .models import (
    Bid,
    BidClarification,
    BidClarificationHistory,
    Contract,
    Corrigendum,
    CorrigendumDocument,
    FinancialBid,
    FinancialBidEvaluationHistory,
    OrganisationNotification,
    OrganisationProfile,
    OrganisationDocument,
    OrganisationDocumentRevision,
    SupportTicket,
    TechnicalEvaluation,
    Tender,
    TenderAttachment,
    TenderBOQ,
    TenderAward,
    TenderCancellation,
    TenderEquipment,
    TenderPayment,
    TenderStatusHistory,
    PaymentHistory,
    TenderCancellationHistory,
    TenderAwardHistory,
    ContractMilestone,
    ProgressRecord,
    BidDocument,
    SupportTicketHistory,
    OrganisationAuditLog,
)
from .permissions import IsOrganisationUser
from .serializers import (
    BidClarificationSerializer,
    BidSerializer,
    ContractSerializer,
    CorrigendumSerializer,
    FinancialBidEvaluationHistorySerializer,
    OrganisationNotificationSerializer,
    OrganisationDocumentSerializer,
    OrganisationProfileSerializer,
    SupportTicketSerializer,
    TechnicalEvaluationSerializer,
    TenderAttachmentSerializer,
    TenderBOQSerializer,
    TenderAwardSerializer,
    TenderCancellationSerializer,
    TenderPaymentSerializer,
    TenderSerializer,
    PaymentHistorySerializer,
    TenderCancellationHistorySerializer,
    TenderAwardHistorySerializer,
    ContractMilestoneSerializer,
    ProgressRecordSerializer,
    BidDocumentSerializer,
    SupportTicketHistorySerializer,
    OrganisationAuditLogSerializer,
)
from .services import (
    ALLOWED_TENDER_TRANSITIONS,
    AMENDMENT_TENDER_FIELDS,
    add_audit_log,
    amendment_snapshot_value,
    change_tender_status,
    create_notification,
    generate_unique_bid_reference,
    upload_supabase_private_file,
    create_supabase_signed_url,
    delete_supabase_private_file,
    validate_tender_amendment_stage,
)
from .boq import serialize_tender_boq_sheet, tender_boq_download_response
from .tender_documents import (
    TenderDocumentStorageError,
    build_tender_document_snapshot,
    ensure_issued_tender_document,
    find_uploaded_tender_attachment,
    latest_tender_document_version,
    read_tender_attachment_bytes,
    read_tender_document_version,
    render_tender_document_pdf,
    tender_attachment_response,
    tender_document_response,
)
from investor.models import InvestorSavedTender
from investor.models import InvestorCompanyProfile, InvestorDocument, InvestorTenderRegistration

ALLOWED_FILE_TYPES = {
    'application/pdf',
    'image/jpeg',
    'image/png',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
}
MAX_FILE_SIZE = 10 * 1024 * 1024
FINANCIAL_BID_ELIGIBLE_STATUSES = (
    Bid.Status.SUBMITTED,
    Bid.Status.TECHNICAL_PENDING,
    Bid.Status.QUALIFIED,
    Bid.Status.AWARDED,
)
TECHNICAL_REQUIREMENT_FIELDS = (
    ('technical_specifications', 'Technical specifications'),
    ('safety_requirements', 'Safety requirements'),
    ('performance_requirements', 'Performance requirements'),
    ('inspection_requirements', 'Inspection requirements'),
    ('special_conditions', 'Special conditions'),
    ('technical_manpower', 'Technical manpower'),
)
ELIGIBILITY_REQUIREMENT_FIELDS = (
    ('required_licences', 'Required licences'),
    ('required_certifications', 'Required certifications'),
    ('financial_eligibility', 'Financial eligibility'),
    ('other_eligibility', 'Other eligibility'),
)
def cancelled_tender_response():
    return Response(
        {'detail': 'This tender was cancelled by Admin and is read-only.'},
        status=status.HTTP_409_CONFLICT,
    )


PROFILE_DOCUMENT_TYPES = {
    value for value, _label in OrganisationDocument.DocumentType.choices
}
PROFILE_DOCUMENT_MIME_TYPES = {
    '.pdf': ('application/pdf', b'%PDF-'),
    '.jpg': ('image/jpeg', b'\xff\xd8\xff'),
    '.jpeg': ('image/jpeg', b'\xff\xd8\xff'),
    '.png': ('image/png', b'\x89PNG\r\n\x1a\n'),
}
logger = logging.getLogger(__name__)


def get_profile(request):
    profile, _created = OrganisationProfile.objects.get_or_create(
        owner=request.user,
        defaults={
            'organisation_name': request.user.full_name,
            'organisation_type': OrganisationProfile.OrganisationType.OTHER,
            'official_email': request.user.email,
        },
    )
    return profile


def validate_owned_file(upload):
    if upload is None:
        return
    content_type = getattr(upload, 'content_type', '')
    if content_type not in ALLOWED_FILE_TYPES:
        raise ValidationError('Unsupported file type.')
    if getattr(upload, 'size', 0) > MAX_FILE_SIZE:
        raise ValidationError('A file must not exceed 10 MB.')


def parse_amendment_changes(raw_changes):
    if raw_changes in (None, ''):
        return {}
    if isinstance(raw_changes, str):
        try:
            raw_changes = json.loads(raw_changes)
        except json.JSONDecodeError as error:
            raise ValidationError({'changes': 'Enter amendment changes as valid JSON.'}) from error
    if not isinstance(raw_changes, list):
        raise ValidationError({'changes': 'Amendment changes must be a list.'})

    changes = {}
    for item in raw_changes:
        if not isinstance(item, dict):
            raise ValidationError({'changes': 'Each change must contain a field and revised value.'})
        field_name = item.get('field')
        raw_value = item.get('new_value')
        if not isinstance(field_name, str) or field_name not in AMENDMENT_TENDER_FIELDS:
            raise ValidationError({'changes': 'A selected tender field cannot be amended.'})
        if field_name in changes:
            raise ValidationError({'changes': 'A tender field can only be changed once per amendment.'})
        if not isinstance(raw_value, (str, int, float)) or isinstance(raw_value, bool):
            raise ValidationError({'changes': 'Revised values must be text or numeric values.'})

        model_field = Tender._meta.get_field(field_name)
        if model_field.get_internal_type() == 'DecimalField':
            try:
                value = Decimal(str(raw_value).strip())
                if not value.is_finite():
                    raise InvalidOperation
                model_field.run_validators(value)
            except (InvalidOperation, DjangoValidationError):
                raise ValidationError({'changes': f'Enter a valid value for {field_name.replace("_", " ")}.'})
        else:
            value = str(raw_value).strip()
            if model_field.max_length and len(value) > model_field.max_length:
                raise ValidationError({'changes': f'{field_name.replace("_", " ").capitalize()} is too long.'})
        changes[field_name] = value
    return changes


def validate_corrigendum_file(upload):
    if upload is None:
        return
    validate_owned_file(upload)
    extension = PurePath(upload.name.replace('\\', '/')).suffix.lower()
    allowed_extensions = {
        '.pdf': 'application/pdf',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.doc': 'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.xls': 'application/vnd.ms-excel',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }
    if upload.size == 0 or allowed_extensions.get(extension) != upload.content_type:
        raise ValidationError('Choose a non-empty PDF, image, Word or Excel document with a matching file type.')


def cleanup_corrigendum_uploads(object_paths):
    for object_path in object_paths:
        try:
            delete_supabase_private_file(object_path)
        except (URLError, OSError, TimeoutError, RuntimeError):
            logger.exception('Could not remove an uncommitted Corrigendum file from Supabase Storage.')


class StorageUploadFailed(APIException):
    status_code = 502
    default_detail = 'File storage upload failed. Please try again.'
    default_code = 'storage_upload_failed'


def store_organisation_file(upload, prefix):
    if upload is None:
        return None
    try:
        object_path = upload_supabase_private_file(upload, prefix)
    except (URLError, OSError, TimeoutError, ValueError) as exc:
        logger.exception('Could not upload private file for prefix %s.', prefix)
        raise StorageUploadFailed() from exc
    if object_path:
        return object_path
    return upload


def validate_profile_document(upload):
    if upload is None:
        raise ValidationError({'file': 'Choose a PDF, JPG, JPEG or PNG file.'})
    if upload.size <= 0:
        raise ValidationError({'file': 'The selected file is empty.'})
    if upload.size > MAX_FILE_SIZE:
        raise ValidationError({'file': 'A document must not exceed 10 MB.'})

    extension = PurePath(upload.name.replace('\\', '/')).suffix.lower()
    accepted = PROFILE_DOCUMENT_MIME_TYPES.get(extension)
    if accepted is None:
        raise ValidationError({'file': 'Only PDF, JPG, JPEG and PNG files are allowed.'})
    expected_mime, signature = accepted
    upload.seek(0)
    file_signature = upload.read(len(signature))
    upload.seek(0)
    if not file_signature.startswith(signature):
        raise ValidationError({'file': 'The file contents do not match a supported document type.'})
    if getattr(upload, 'content_type', '') != expected_mime:
        raise ValidationError({'file': 'The file MIME type does not match its contents.'})

    supplied_name = PurePath(upload.name.replace('\\', '/')).name
    filename = get_valid_filename(supplied_name)[:255]
    return filename or f'document{extension}', expected_mime


def delete_organisation_document_file(file_path, storage):
    if not file_path:
        return
    if storage.exists(file_path):
        storage.delete(file_path)
        return
    delete_supabase_private_file(file_path)


def validate_profile_logo(upload):
    if upload is None:
        raise ValidationError({'logo': 'Choose a PNG, JPG or JPEG image.'})
    if upload.size <= 0:
        raise ValidationError({'logo': 'The selected image is empty.'})
    if upload.size > MAX_FILE_SIZE:
        raise ValidationError({'logo': 'The profile image must not exceed 10 MB.'})

    extension = PurePath(upload.name.replace('\\', '/')).suffix.lower()
    accepted = {
        '.jpg': ('image/jpeg', b'\xff\xd8\xff'),
        '.jpeg': ('image/jpeg', b'\xff\xd8\xff'),
        '.png': ('image/png', b'\x89PNG\r\n\x1a\n'),
    }.get(extension)
    if accepted is None:
        raise ValidationError({'logo': 'Only PNG, JPG and JPEG profile images are allowed.'})
    expected_mime, signature = accepted
    upload.seek(0)
    file_signature = upload.read(len(signature))
    upload.seek(0)
    if not file_signature.startswith(signature) or upload.content_type != expected_mime:
        raise ValidationError({'logo': 'The image contents do not match the selected file type.'})


def parse_boolean(value):
    return value is True or str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def missing_profile_documents_response(profile):
    required_documents = profile.required_documents_status()
    missing_documents = [item for item in required_documents if not item['is_complete']]
    return Response({
        'detail': 'Upload or replace all required supporting documents before continuing.',
        'code': 'required_documents_missing',
        'required_documents': required_documents,
        'missing_documents': missing_documents,
    }, status=status.HTTP_409_CONFLICT)


def tender_owned_by_profile(tender, profile):
    return tender.organisation_id == profile.pk


class ProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        return Response(OrganisationProfileSerializer(profile, context={'request': request}).data)

    def put(self, request):
        profile = get_profile(request)
        serializer = OrganisationProfileSerializer(profile, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        for field in ('logo',):
            if field in request.data:
                validate_owned_file(request.data.get(field))
        with transaction.atomic():
            serializer.save()
            add_audit_log(profile, request.user, 'organisation_profile_updated', profile, 'Organisation profile details updated.')
        return Response(serializer.data)

    patch = put


class ProfileDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def get(self, request):
        profile = get_profile(request)
        documents = profile.documents.order_by('document_type', '-uploaded_at')
        return Response({
            'documents': OrganisationDocumentSerializer(
                documents,
                many=True,
                context={'request': request},
            ).data,
            'required_documents': profile.required_documents_status(),
            'documents_complete': profile.required_documents_complete(),
            'documents_verified': profile.required_documents_verified(),
        })

    @transaction.atomic
    def post(self, request):
        profile = get_profile(request)
        document_type = request.data.get('document_type')
        if document_type not in PROFILE_DOCUMENT_TYPES:
            return Response({'document_type': 'Select one of the four required document types.'}, status=400)
        if profile.documents.filter(document_type=document_type).exists():
            return Response({
                'detail': 'This document type already has a record. Replace that document instead.',
                'code': 'document_already_exists',
            }, status=409)

        title = OrganisationDocument.DocumentType(document_type).label
        is_exempt = parse_boolean(request.data.get('is_exempt', False))
        if is_exempt:
            reason = str(request.data.get('exemption_reason', '')).strip()
            if document_type != OrganisationDocument.DocumentType.GSTIN_DOCUMENT:
                return Response({'is_exempt': 'Only GSTIN can use an exemption declaration.'}, status=400)
            if not profile.gstin_exemption_allowed():
                return Response({'is_exempt': 'GSTIN exemption is not available for this organisation type.'}, status=400)
            if len(reason) < 15:
                return Response({'exemption_reason': 'Explain why GSTIN is not applicable (at least 15 characters).'}, status=400)
            document = OrganisationDocument.objects.create(
                profile=profile,
                document_type=document_type,
                title=title,
                is_exempt=True,
                exemption_reason=reason,
                verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
            )
        else:
            uploaded = request.FILES.get('file')
            filename, file_type = validate_profile_document(uploaded)
            try:
                stored = upload_supabase_private_file(uploaded, f'organisation/{profile.pk}/documents')
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not upload Organisation profile document to private storage.')
                return Response({'detail': 'Document storage upload failed. Please retry.'}, status=502)
            if not stored:
                return Response({
                    'detail': 'Upload was not saved: private document storage is not configured. Ask the portal administrator to configure the private Supabase bucket.',
                    'code': 'document_storage_unavailable',
                }, status=503)
            try:
                document = OrganisationDocument.objects.create(
                    profile=profile,
                    document_type=document_type,
                    title=title,
                    file=stored,
                    original_filename=filename,
                    file_type=file_type,
                    file_size=uploaded.size,
                    verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
                )
                add_audit_log(profile, request.user, 'organisation_document_uploaded', document, f'{title} submitted for verification.')
            except Exception:
                try:
                    delete_supabase_private_file(stored)
                except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
                    logger.exception('Could not clean up an Organisation document after its database save failed.')
                raise

        if is_exempt:
            add_audit_log(profile, request.user, 'organisation_document_uploaded', document, f'{title} submitted for verification.')
        return Response(
            OrganisationDocumentSerializer(document, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class ProfileDocumentDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    @transaction.atomic
    def patch(self, request, document_id):
        profile = get_profile(request)
        document = profile.documents.filter(pk=document_id, document_type__isnull=False).first()
        if document is None:
            return Response({'detail': 'Supporting document not found.'}, status=404)

        is_exempt = parse_boolean(request.data.get('is_exempt', False))
        filename = ''
        file_type = ''
        uploaded = None
        uploaded_size = None
        stored = None
        reason = ''
        if is_exempt:
            reason = str(request.data.get('exemption_reason', '')).strip()
            if document.document_type != OrganisationDocument.DocumentType.GSTIN_DOCUMENT:
                return Response({'is_exempt': 'Only GSTIN can use an exemption declaration.'}, status=400)
            if not profile.gstin_exemption_allowed():
                return Response({'is_exempt': 'GSTIN exemption is not available for this organisation type.'}, status=400)
            if len(reason) < 15:
                return Response({'exemption_reason': 'Explain why GSTIN is not applicable (at least 15 characters).'}, status=400)
        else:
            uploaded = request.FILES.get('file')
            if uploaded is None:
                raise ValidationError({'file': 'Choose a PDF, JPG, JPEG or PNG file.'})
            filename, file_type = validate_profile_document(uploaded)
            uploaded_size = uploaded.size
            try:
                stored = upload_supabase_private_file(uploaded, f'organisation/{profile.pk}/documents')
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not replace Organisation profile document in private storage.')
                return Response({'detail': 'Document storage upload failed. Please retry.'}, status=502)
            if not stored:
                return Response({
                    'detail': 'Replacement was not saved: private document storage is not configured. Ask the portal administrator to configure the private Supabase bucket.',
                    'code': 'document_storage_unavailable',
                }, status=503)

        try:
            OrganisationDocumentRevision.objects.create(
                document=document,
                previous_file_path=document.file.name if document.file else '',
                previous_filename=document.original_filename,
                previous_file_type=document.file_type,
                previous_file_size=document.file_size,
                previous_verification_status=document.verification_status,
                previous_rejection_reason=document.rejection_reason,
                previous_is_exempt=document.is_exempt,
                previous_exemption_reason=document.exemption_reason,
                replaced_by=request.user,
            )
            if is_exempt:
                document.file = ''
                document.original_filename = ''
                document.file_type = ''
                document.file_size = None
                document.is_exempt = True
                document.exemption_reason = reason
            else:
                document.file = stored
                document.original_filename = filename
                document.file_type = file_type
                document.file_size = uploaded_size
                document.is_exempt = False
                document.exemption_reason = ''
            document.verification_status = OrganisationDocument.VerificationStatus.VERIFICATION_PENDING
            document.rejection_reason = ''
            document.verified_by = None
            document.verified_at = None
            document.uploaded_at = timezone.now()
            document.save()
            add_audit_log(profile, request.user, 'organisation_document_replaced', document, f'{document.title} resubmitted for verification.')
        except Exception:
            if stored:
                try:
                    delete_supabase_private_file(stored)
                except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
                    logger.exception('Could not clean up an Organisation document replacement after its database save failed.')
            raise
        return Response(OrganisationDocumentSerializer(document, context={'request': request}).data)

    put = patch

    @transaction.atomic
    def delete(self, request, document_id):
        profile = get_profile(request)
        document = profile.documents.filter(pk=document_id, document_type__isnull=False).first()
        if document is None:
            return Response({'detail': 'Supporting document not found.'}, status=404)

        file_paths = [document.file.name if document.file else '']
        file_paths.extend(document.revisions.values_list('previous_file_path', flat=True))
        try:
            for file_path in dict.fromkeys(path for path in file_paths if path):
                delete_organisation_document_file(file_path, document.file.storage)
        except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
            logger.exception('Could not remove Organisation document files from private storage.')
            return Response({'detail': 'Document could not be deleted from private storage. Please retry.'}, status=502)

        add_audit_log(profile, request.user, 'organisation_document_deleted', document, f'{document.title} removed.')
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        tenders = Tender.objects.filter(organisation=profile).select_related('boq').prefetch_related('attachments', 'equipment').select_related('boq')
        status_counts = tenders.values('status').annotate(count=Count('id'))
        counts = {row['status']: row['count'] for row in status_counts}
        return Response({
            'organisation': OrganisationProfileSerializer(profile, context={'request': request}).data,
            'summary': {
                'total_tenders': tenders.count(),
                'draft_tenders': counts.get('draft', 0),
                'payment_pending': counts.get('payment_verification_pending', 0) + counts.get('payment_submitted', 0),
                'payment_verification_pending': counts.get('payment_verification_pending', 0),
                'admin_approval_pending': counts.get('awaiting_publication_approval', 0),
                'published_tenders': counts.get('published', 0) + counts.get('active', 0),
                'active_tenders': counts.get('active', 0),
                'closed_tenders': counts.get('closed', 0),
                'awarded_tenders': counts.get('awarded', 0),
            },
            'recent_activity': [
                {
                    'id': tender.pk,
                    'tender_reference': tender.tender_reference,
                    'title': tender.tender_title,
                    'status': tender.status,
                    'updated_at': tender.updated_at,
                }
                for tender in tenders.order_by('-updated_at')[:8]
            ],
            'notifications': OrganisationNotificationSerializer(
                OrganisationNotification.objects.filter(
                    organisation=profile,
                    recipient=request.user,
                ).order_by('-created_at')[:5],
                many=True,
            ).data,
        })


class TenderListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        status_filter = request.query_params.get('status')
        tenders = Tender.objects.filter(organisation=profile).select_related('boq').prefetch_related('attachments', 'equipment')
        if status_filter:
            tenders = tenders.filter(status=status_filter)
        return Response(TenderSerializer(tenders.order_by('-updated_at'), many=True, context={'request': request}).data)

    @transaction.atomic
    def post(self, request):
        profile = get_profile(request)
        if not profile.required_documents_complete():
            return missing_profile_documents_response(profile)
        profile = OrganisationProfile.objects.select_for_update().get(pk=profile.pk)
        serializer = TenderSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        equipment_data = serializer.validated_data.pop('equipment', [])
        organisation_initials = ''.join(
            word[0].upper()
            for word in re.findall(r'[^\W_]+', profile.organisation_name)
        ) or 'ORG'
        reference_prefix = f'{organisation_initials}{timezone.localdate():%d%m%Y}'
        existing_references = Tender.objects.filter(
            organisation=profile,
            tender_reference__startswith=reference_prefix,
        ).values_list('tender_reference', flat=True)
        next_number = max(
            (
                int(reference[len(reference_prefix):])
                for reference in existing_references
                if reference[len(reference_prefix):].isdigit()
            ),
            default=0,
        ) + 1
        while True:
            reference = f'{reference_prefix}{next_number:02d}'
            if Tender.objects.filter(tender_reference=reference).exists():
                next_number += 1
                continue
            try:
                with transaction.atomic():
                    tender = Tender.objects.create(
                        organisation=profile,
                        created_by=request.user,
                        tender_reference=reference,
                        status=Tender.Status.DRAFT,
                        **serializer.validated_data,
                    )
                break
            except IntegrityError:
                if not Tender.objects.filter(tender_reference=reference).exists():
                    raise
                next_number += 1
        for item in equipment_data:
            TenderEquipment.objects.create(tender=tender, **item)
        TenderStatusHistory.objects.create(
            tender=tender,
            to_status=tender.status,
            changed_by=request.user,
        )
        add_audit_log(profile, request.user, 'tender_created', tender, 'Tender draft created.')
        return Response(TenderSerializer(tender, context={'request': request}).data, status=status.HTTP_201_CREATED)


class TenderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get_tender(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_related('organisation', 'boq').prefetch_related('attachments', 'equipment').filter(
            pk=tender_id,
            organisation=profile,
        ).first()
        if tender is None:
            return None
        return tender

    def get(self, request, tender_id):
        tender = self.get_tender(request, tender_id)
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        return Response(TenderSerializer(tender, context={'request': request}).data)

    @transaction.atomic
    def patch(self, request, tender_id):
        tender = self.get_tender(request, tender_id)
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status not in {Tender.Status.DRAFT, Tender.Status.RESUBMISSION_REQUIRED, Tender.Status.PAYMENT_REJECTED}:
            return Response({'detail': 'This tender can no longer be edited.'}, status=409)
        serializer = TenderSerializer(tender, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        equipment_data = serializer.validated_data.pop('equipment', None)
        serializer.save()
        if equipment_data is not None:
            TenderEquipment.objects.filter(tender=tender).delete()
            for item in equipment_data:
                TenderEquipment.objects.create(tender=tender, **item)
        profile = get_profile(request)
        add_audit_log(profile, request.user, 'tender_updated', tender, 'Tender draft updated.')
        return Response(TenderSerializer(tender, context={'request': request}).data)


class TenderBOQView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def serialize_boq(self, boq, request):
        if boq is None:
            return None
        data = dict(TenderBOQSerializer(boq).data)
        data['download_url'] = reverse(
            'organisation-tender-boq-download',
            kwargs={'tender_id': boq.tender_id},
            request=request,
        )
        data['sheet'] = serialize_tender_boq_sheet(boq.tender, boq)
        return data

    def get_tender(self, request, tender_id):
        return Tender.objects.select_related('organisation', 'boq').filter(
            pk=tender_id,
            organisation=get_profile(request),
        ).first()

    def get(self, request, tender_id):
        tender = self.get_tender(request, tender_id)
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=status.HTTP_404_NOT_FOUND)
        boq = TenderBOQ.objects.filter(tender=tender).first()
        return Response({'boq': self.serialize_boq(boq, request)})


class TenderBOQDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        tender = Tender.objects.select_related('organisation', 'boq').filter(
            pk=tender_id,
            organisation=get_profile(request),
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=status.HTTP_404_NOT_FOUND)
        boq = TenderBOQ.objects.filter(tender=tender).first()
        if boq is None:
            return Response({'detail': 'The BOQ is generated automatically when the tender is published.'}, status=status.HTTP_404_NOT_FOUND)
        return tender_boq_download_response(tender, boq)


class TenderDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_related('organisation').filter(
            pk=tender_id,
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)

        download = parse_boolean(request.query_params.get('download', False))
        attachment_id = request.query_params.get('attachment_id')
        doc_type = (request.query_params.get('doc') or '').strip().lower()
        source = (request.query_params.get('source') or '').strip().lower()
        if attachment_id:
            attachment = find_uploaded_tender_attachment(tender, attachment_id=attachment_id)
            if attachment is None:
                return Response({'detail': 'Uploaded tender document not found.'}, status=404)
            try:
                file_bytes = read_tender_attachment_bytes(attachment, download=download)
            except TenderDocumentStorageError:
                raise
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not read uploaded tender attachment from private storage.')
                return Response(
                    {'detail': 'The uploaded tender document is temporarily unavailable.'},
                    status=502,
                )
            return tender_attachment_response(file_bytes, tender, attachment, download=download)

        if source != 'generated':
            uploaded_attachment = find_uploaded_tender_attachment(tender, doc_type=doc_type)
            if uploaded_attachment is not None:
                try:
                    file_bytes = read_tender_attachment_bytes(uploaded_attachment, download=download)
                except TenderDocumentStorageError:
                    raise
                except (URLError, OSError, TimeoutError, ValueError):
                    logger.exception('Could not read uploaded tender attachment from private storage.')
                    return Response(
                        {'detail': 'The uploaded tender document is temporarily unavailable.'},
                        status=502,
                    )
                return tender_attachment_response(file_bytes, tender, uploaded_attachment, download=download)
            if doc_type:
                return Response({'detail': 'Requested uploaded tender document was not found.'}, status=404)

        version = latest_tender_document_version(tender)
        issued_statuses = {
            Tender.Status.PUBLISHED,
            Tender.Status.ACTIVE,
            Tender.Status.CLOSED,
            Tender.Status.AWARDED,
        }
        if version is None and (tender.publication_date or tender.status in issued_statuses):
            version = ensure_issued_tender_document(tender, actor=request.user)

        if version:
            try:
                pdf_bytes = read_tender_document_version(version, download=download)
            except TenderDocumentStorageError:
                raise
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not read the generated tender document from private storage.')
                return Response(
                    {'detail': 'The generated tender document is temporarily unavailable.'},
                    status=502,
                )
            return tender_document_response(
                pdf_bytes,
                tender,
                version_number=version.version_number,
                download=download,
            )

        snapshot = build_tender_document_snapshot(
            tender,
            version_number=1,
            source='draft_preview',
        )
        return tender_document_response(
            render_tender_document_pdf(snapshot, draft=True),
            tender,
            download=download,
            draft=True,
        )


class TenderSubmitPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.filter(pk=tender_id, organisation=profile).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        payment = TenderPayment.objects.filter(tender=tender, organisation=profile).first()
        if payment is None:
            if tender.status not in {
                Tender.Status.AWAITING_PAYMENT,
                Tender.Status.PAYMENT_REJECTED,
                Tender.Status.RESUBMISSION_REQUIRED,
            }:
                return Response({'detail': 'No payment record exists for this tender.'}, status=404)
            payment, _ = TenderPayment.objects.get_or_create(
                tender=tender,
                defaults={
                    'organisation': profile,
                    'charge_amount': Decimal('0.00'),
                },
            )
        fee_error = ''
        if not payment.has_assigned_fee():
            fee_error = 'The publication fee is awaiting Admin assignment.'
        payment_configuration = tender_payment_configuration_payload()
        if isinstance(payment_configuration, Response):
            return payment_configuration
        return Response({
            'tender_reference': tender.tender_reference,
            'tender_status': tender.status,
            'fee_assigned': payment.has_assigned_fee(),
            'fee_error': fee_error,
            'charge_amount': (
                str(payment.charge_amount) if payment.has_assigned_fee() else None
            ),
            'payment': {
                'status': payment.status,
                'payment_method': payment.payment_method,
                'approved_charge_amount': (
                    str(payment.approved_charge_amount)
                    if payment.approved_charge_amount is not None else None
                ),
                'utr_reference': payment.utr_reference,
                'payment_date': payment.payment_date,
                'paid_amount': payment.paid_amount,
                'has_screenshot': bool(payment.payment_screenshot),
                'has_receipt': bool(payment.receipt),
            },
            'payment_configuration': payment_configuration,
        })

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        if not profile.required_documents_complete():
            return missing_profile_documents_response(profile)
        tender = Tender.objects.select_for_update().filter(pk=tender_id, organisation=profile).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status not in {
            Tender.Status.AWAITING_PAYMENT,
            Tender.Status.PAYMENT_REJECTED,
            Tender.Status.RESUBMISSION_REQUIRED,
        }:
            return Response({'detail': 'Payment proof cannot be submitted in the current tender status.'}, status=409)

        payment = TenderPayment.objects.select_for_update().filter(
            tender=tender,
            organisation=profile,
        ).first()
        if payment is None:
            return Response({
                'code': 'tender_fee_unavailable',
                'detail': 'Submit the tender to calculate its publication fee.',
            }, status=409)
        if not payment.has_assigned_fee():
            return Response({
                'code': 'tender_fee_unavailable',
                'detail': 'Wait until Admin assigns a publication fee before submitting payment proof.',
            }, status=409)

        screenshot = request.FILES.get('payment_screenshot')
        receipt = request.FILES.get('receipt')
        utr_reference = str(request.data.get('utr_reference', '')).strip()
        payment_date_value = str(request.data.get('payment_date', '')).strip()
        paid_amount_value = request.data.get('paid_amount')
        payment_method = str(request.data.get('payment_method', '')).strip()
        if not utr_reference or not payment_date_value or not paid_amount_value or not payment_method or screenshot is None:
            return Response({
                'detail': 'Payment method, transaction reference, payment date, amount and payment screenshot are required.',
            }, status=400)
        payment_configuration = get_tender_payment_configuration()
        if payment_method not in payment_configuration.enabled_methods:
            return Response({'detail': 'Select an available payment method.'}, status=400)
        if (
            payment_method == TenderPayment.PaymentMethod.UPI
            and not (
                payment_configuration.upi_id.strip()
                or payment_configuration.upi_qr_storage_path.strip()
            )
        ):
            return Response({
                'detail': 'UPI payment is unavailable until Admin configures a UPI ID or QR code.',
            }, status=400)
        try:
            payment_date = date.fromisoformat(payment_date_value)
            paid_amount = Decimal(str(paid_amount_value))
        except (ValueError, InvalidOperation):
            return Response({'detail': 'Enter a valid payment date and amount.'}, status=400)
        if not paid_amount.is_finite() or paid_amount <= 0:
            return Response({'detail': 'The amount paid must be greater than zero.'}, status=400)
        charge_amount = payment.charge_amount
        if paid_amount != charge_amount:
            return Response({
                'detail': f'The amount paid must match the calculated tender fee of ₹{charge_amount}.',
            }, status=400)
        validate_owned_file(screenshot)
        validate_owned_file(receipt)
        payment.utr_reference = utr_reference
        payment.payment_method = payment_method
        payment.payment_date = payment_date
        payment.paid_amount = paid_amount
        payment.remarks = request.data.get('remarks', '')
        if screenshot:
            payment.payment_screenshot = store_organisation_file(
                screenshot,
                f'organisation/{profile.pk}/payments/screenshots',
            )
        if receipt:
            payment.receipt = store_organisation_file(
                receipt,
                f'organisation/{profile.pk}/payments/receipts',
            )
        payment.status = TenderPayment.Status.VERIFICATION_PENDING
        payment.submitted_at = timezone.now()
        payment.save()
        PaymentHistory.objects.create(
            payment=payment,
            changed_by=request.user,
            status=payment.status,
            remarks='Organisation submitted payment proof.',
        )

        old_status = tender.status
        tender.status = Tender.Status.PAYMENT_VERIFICATION_PENDING
        tender.save(update_fields=['status', 'updated_at'])
        tender.status_history.create(
            from_status=old_status,
            to_status=tender.status,
            changed_by=request.user,
            remarks='Payment proof submitted for verification.',
        )
        add_audit_log(profile, request.user, 'payment_proof_submitted', payment, 'Payment proof submitted; approval remains pending.')
        try:
            from admin_panel.models import ApprovalRequest
            ApprovalRequest.objects.get_or_create(
                request_type=ApprovalRequest.RequestType.TENDER_PAYMENT,
                reference_id=payment.tender.tender_reference,
                defaults={
                    'submitted_by': request.user,
                    'subject_user': request.user,
                    'status': ApprovalRequest.Status.PENDING,
                },
            )
        except Exception:
            logger.exception('Could not create tender payment approval queue item.')
        create_notification(
            profile,
            request.user,
            'Payment proof submitted',
            f'Payment proof for tender {tender.tender_reference} is awaiting verification.',
        )
        return Response(TenderPaymentSerializer(payment, context={'request': request}).data, status=202)





def get_tender_payment_configuration():
    from admin_panel.models import TenderPaymentConfiguration

    configuration, _ = TenderPaymentConfiguration.objects.get_or_create(
        pk=1,
        defaults={
            'base_charge': Decimal('0.00'),
            'enabled_methods': list(TenderPayment.PaymentMethod.values),
        },
    )
    return configuration


def tender_payment_configuration_payload():
    configuration = get_tender_payment_configuration()
    qr_url = ''
    qr_error = ''
    if configuration.upi_qr_storage_path:
        try:
            qr_url = create_supabase_signed_url(
                configuration.upi_qr_storage_path,
                expires_seconds=900,
            ) or ''
        except (OSError, RuntimeError) as error:
            logger.error('Could not generate a signed URL for the configured UPI QR: %s', error)
        if not qr_url:
            qr_error = 'The UPI QR image is temporarily unavailable from Supabase Storage.'

    bank_details_configured = all((
        configuration.bank_name.strip(),
        configuration.bank_account_number.strip(),
        configuration.bank_ifsc.strip(),
    ))
    bank_methods = {
        TenderPayment.PaymentMethod.NEFT,
        TenderPayment.PaymentMethod.BANK_TRANSFER,
    }
    upi_configured = bool(
        configuration.upi_id.strip() or configuration.upi_qr_storage_path.strip()
    )
    available_methods = [
        method for method in configuration.enabled_methods
        if method != TenderPayment.PaymentMethod.UPI or upi_configured
    ]
    available_methods = [
        method for method in available_methods
        if method not in bank_methods or bank_details_configured
    ]
    return {
        'enabled_methods': available_methods,
        'upi_id': configuration.upi_id,
        'upi_qr_url': qr_url,
        'upi_qr_error': qr_error,
        'bank_name': configuration.bank_name,
        'bank_branch': configuration.bank_branch,
        'bank_account_number': configuration.bank_account_number,
        'bank_ifsc': configuration.bank_ifsc,
        'bank_micr': configuration.bank_micr,
    }


class TenderSubmitView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(pk=tender_id, organisation=profile).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if not profile.required_documents_complete():
            return missing_profile_documents_response(profile)
        required = [
            'tender_title', 'work_category', 'tender_type', 'description',
            'project_name', 'project_location', 'site_address', 'contact_person',
            'contact_email', 'contact_number', 'detailed_work_description',
            'estimated_value',
        ]
        missing = [field for field in required if not getattr(tender, field, None)]
        if not tender.terms_confirmed:
            missing.append('terms_confirmed')
        if missing:
            return Response({'detail': 'Complete the required tender fields before submission.', 'missing': missing}, status=400)
        if tender.status != Tender.Status.DRAFT:
            return Response({'detail': 'Only a draft tender can enter the payment workflow.'}, status=409)
        if not change_tender_status(tender, Tender.Status.AWAITING_PAYMENT, request.user, 'Submitted for payment workflow.'):
            return Response({'detail': 'Tender submission state transition is not allowed.'}, status=409)
        payment, _ = TenderPayment.objects.get_or_create(
            tender=tender,
            defaults={
                'organisation': profile,
                'charge_amount': Decimal('0.00'),
            },
        )
        add_audit_log(
            profile,
            request.user,
            'tender_submitted_for_payment',
            tender,
            'Tender submitted for Admin to assign its publication fee.',
        )
        return Response({
            'detail': 'Tender submitted. Admin will assign the publication fee and notify your Organisation.',
            'status': tender.status,
            'estimated_value': str(tender.estimated_value),
            'fee_assigned': payment.has_assigned_fee(),
            'fee_amount': str(payment.charge_amount) if payment.has_assigned_fee() else None,
        })


class TenderStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.filter(pk=tender_id, organisation=profile).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        history = list(tender.status_history.values(
            'from_status', 'to_status', 'remarks', 'created_at',
        ).order_by('-created_at'))
        payment = getattr(tender, 'payment', None)
        return Response({
            'status': tender.status,
            'status_remarks': history[0]['remarks'] if history else '',
            'tender_reference': tender.tender_reference,
            'publication_status': (
                'cancelled'
                if tender.status == Tender.Status.CANCELLED
                else 'published'
                if tender.status in {
                    Tender.Status.PUBLISHED,
                    Tender.Status.ACTIVE,
                    Tender.Status.CLOSED,
                    Tender.Status.AWARDED,
                }
                else 'pending'
            ),
            'publication_date': tender.publication_date,
            'closing_date': tender.bid_submission_deadline,
            'payment_status': payment.status if payment else 'not_submitted',
            'history': history,
        })


class TenderAttachmentView(generics.CreateAPIView):
    serializer_class = TenderAttachmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser]

    def perform_create(self, serializer):
        profile = get_profile(self.request)
        tender = Tender.objects.filter(pk=self.kwargs['tender_id'], organisation=profile).first()
        if tender is None:
            raise PermissionError
        if tender.status == Tender.Status.CANCELLED:
            raise ValidationError({'detail': 'This tender was cancelled by Admin and is read-only.'})
        validate_owned_file(self.request.FILES.get('file'))
        uploaded = self.request.FILES.get('file')
        stored = store_organisation_file(uploaded, f'organisation/{profile.pk}/tenders/{tender.pk}/attachments')
        attachment = serializer.save(tender=tender, file=stored)
        add_audit_log(profile, self.request.user, 'tender_attachment_uploaded', attachment, 'Tender attachment uploaded.')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            pk=kwargs['tender_id'],
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        return super().create(request, *args, **kwargs)


class CorrigendumView(generics.ListCreateAPIView):
    serializer_class = CorrigendumSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        profile = get_profile(self.request)
        return Corrigendum.objects.filter(
            tender__organisation=profile,
            tender_id=self.kwargs['tender_id'],
        ).select_related('tender', 'created_by', 'replaces_attachment').prefetch_related(
            'supporting_documents',
        ).order_by('-amendment_number')

    def get(self, request, *args, **kwargs):
        return Response(CorrigendumSerializer(
            self.get_queryset(),
            many=True,
            context={'request': request},
        ).data)

    def post(self, request, *args, **kwargs):
        profile = get_profile(request)
        try:
            submission_id = UUID(str(request.data.get('client_submission_id', '')))
        except (ValueError, TypeError, AttributeError):
            raise ValidationError({'client_submission_id': 'A valid submission ID is required.'})

        tender = Tender.objects.filter(
            pk=kwargs['tender_id'],
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=status.HTTP_404_NOT_FOUND)

        existing = Corrigendum.objects.filter(
            tender=tender,
            created_by=request.user,
            client_submission_id=submission_id,
        ).select_related('tender', 'created_by', 'replaces_attachment').prefetch_related(
            'supporting_documents',
        ).first()
        if existing is not None:
            return Response(
                CorrigendumSerializer(existing, context={'request': request}).data,
                status=status.HTTP_200_OK,
            )

        reason = str(request.data.get('reason') or '').strip()
        details = str(request.data.get('details') or '').strip()
        amendment_type = str(request.data.get('amendment_type') or '')
        if not reason:
            raise ValidationError({'reason': 'Reason for amendment is required.'})
        if not details:
            raise ValidationError({'details': 'Amendment details are required.'})
        if amendment_type not in Corrigendum.AmendmentType.values:
            raise ValidationError({'amendment_type': 'Select a valid amendment type.'})

        changes = parse_amendment_changes(request.data.get('changes'))
        deadline_value = request.data.get('revised_bid_submission_deadline')
        revised_deadline = None
        if deadline_value:
            revised_deadline = parse_datetime(str(deadline_value))
            if revised_deadline is None:
                raise ValidationError({'revised_bid_submission_deadline': 'Enter a valid revised deadline.'})
            if timezone.is_naive(revised_deadline):
                revised_deadline = timezone.make_aware(revised_deadline, timezone.get_current_timezone())
            if revised_deadline <= timezone.now():
                raise ValidationError({'revised_bid_submission_deadline': 'The revised deadline must be in the future.'})

        revised_document = request.FILES.get('revised_document')
        supporting_uploads = request.FILES.getlist('supporting_documents')
        if len(supporting_uploads) > 5:
            raise ValidationError({'supporting_documents': 'A maximum of five supporting documents may be attached.'})
        validate_corrigendum_file(revised_document)
        for upload in supporting_uploads:
            validate_corrigendum_file(upload)

        revised_document_title = str(request.data.get('revised_document_title') or '').strip()
        if revised_document and not revised_document_title:
            revised_document_title = revised_document.name[:200]
        if len(revised_document_title) > 200:
            raise ValidationError({'revised_document_title': 'Document title must not exceed 200 characters.'})

        replaces_attachment = None
        replacement_id = request.data.get('replaces_attachment')
        if replacement_id not in (None, ''):
            try:
                replacement_id = int(replacement_id)
            except (TypeError, ValueError):
                raise ValidationError({'replaces_attachment': 'Select a valid tender document.'})
            replaces_attachment = TenderAttachment.objects.filter(
                pk=replacement_id,
                tender=tender,
            ).first()
            if replaces_attachment is None:
                raise ValidationError({'replaces_attachment': 'The selected document does not belong to this tender.'})
            if revised_document is None:
                raise ValidationError({'revised_document': 'Upload the replacement document you selected.'})

        if not all((settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY, settings.SUPABASE_STORAGE_BUCKET)) and (
            revised_document or supporting_uploads
        ):
            return Response({
                'detail': 'Supabase private document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        deadline_change_explanation = str(
            request.data.get('deadline_change_explanation') or '',
        ).strip()

        uploaded_paths = []
        try:
            with transaction.atomic():
                tender = Tender.objects.select_for_update().filter(
                    pk=kwargs['tender_id'],
                    organisation=profile,
                ).first()
                if tender is None:
                    return Response({'detail': 'Tender not found.'}, status=status.HTTP_404_NOT_FOUND)
                existing = Corrigendum.objects.filter(
                    tender=tender,
                    created_by=request.user,
                    client_submission_id=submission_id,
                ).select_related('tender', 'created_by', 'replaces_attachment').prefetch_related(
                    'supporting_documents',
                ).first()
                if existing is not None:
                    return Response(
                        CorrigendumSerializer(existing, context={'request': request}).data,
                        status=status.HTTP_200_OK,
                    )
                if Corrigendum.objects.filter(
                    tender=tender,
                    status=Corrigendum.Status.REQUESTED,
                ).exists():
                    return Response(
                        {'detail': 'An amendment for this tender is already awaiting Admin review.'},
                        status=status.HTTP_409_CONFLICT,
                    )

                validate_tender_amendment_stage(
                    tender,
                    revised_deadline,
                    deadline_change_explanation,
                    changes,
                    revised_document,
                    replaces_attachment,
                )
                max_number = tender.corrigenda.aggregate(value=Max('amendment_number'))['value'] or 0
                previous_values = {}
                new_values = {}
                for field_name, value in changes.items():
                    previous_values[field_name] = amendment_snapshot_value(getattr(tender, field_name))
                    new_values[field_name] = amendment_snapshot_value(value)
                if revised_deadline:
                    previous_values['bid_submission_deadline'] = amendment_snapshot_value(
                        tender.bid_submission_deadline,
                    )
                    new_values['bid_submission_deadline'] = amendment_snapshot_value(revised_deadline)

                document_path = ''
                if revised_document:
                    try:
                        document_path = upload_supabase_private_file(
                            revised_document,
                            f'organisation/{profile.pk}/tenders/{tender.pk}/corrigenda',
                        )
                    except (URLError, OSError, TimeoutError, ValueError):
                        logger.exception('Could not upload the Corrigendum document to Supabase Storage.')
                        return Response(
                            {'detail': 'The revised document could not be uploaded. Please try again.'},
                            status=status.HTTP_502_BAD_GATEWAY,
                        )
                    if not document_path:
                        return Response({
                            'detail': 'Supabase private document storage is not available.',
                            'code': 'document_storage_unavailable',
                        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
                    uploaded_paths.append(document_path)

                supporting_paths = []
                for upload in supporting_uploads:
                    try:
                        path = upload_supabase_private_file(
                            upload,
                            f'organisation/{profile.pk}/tenders/{tender.pk}/corrigenda/supporting',
                        )
                    except (URLError, OSError, TimeoutError, ValueError):
                        logger.exception('Could not upload a Corrigendum supporting document to Supabase Storage.')
                        cleanup_corrigendum_uploads(uploaded_paths)
                        return Response(
                            {'detail': 'A supporting document could not be uploaded. Please try again.'},
                            status=status.HTTP_502_BAD_GATEWAY,
                        )
                    if not path:
                        cleanup_corrigendum_uploads(uploaded_paths)
                        return Response({
                            'detail': 'Supabase private document storage is not available.',
                            'code': 'document_storage_unavailable',
                        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
                    supporting_paths.append(path)
                    uploaded_paths.append(path)

                corrigendum = Corrigendum.objects.create(
                    tender=tender,
                    created_by=request.user,
                    amendment_number=max_number + 1,
                    issue_date=timezone.localdate(),
                    amendment_type=amendment_type,
                    reason=reason,
                    details=details,
                    deadline_change_explanation=deadline_change_explanation,
                    revised_bid_submission_deadline=revised_deadline,
                    revised_document=document_path,
                    revised_document_title=revised_document_title,
                    replaces_attachment=replaces_attachment,
                    previous_values=previous_values,
                    new_values=new_values,
                    status=Corrigendum.Status.REQUESTED,
                    published_at=None,
                    client_submission_id=submission_id,
                )

                for upload, path in zip(supporting_uploads, supporting_paths):
                    CorrigendumDocument.objects.create(
                        corrigendum=corrigendum,
                        title=upload.name[:200],
                        file=path,
                    )

                add_audit_log(
                    profile,
                    request.user,
                    'corrigendum_created',
                    corrigendum,
                    f'Amendment No. {corrigendum.amendment_number} submitted for Admin review.',
                )
                if revised_document or supporting_paths:
                    add_audit_log(
                        profile,
                        request.user,
                        'corrigendum_document_uploaded',
                        corrigendum,
                        f'{int(bool(revised_document)) + len(supporting_paths)} amendment document(s) uploaded.',
                    )
                user_model = get_user_model()
                for admin_user in user_model.objects.filter(
                    role=user_model.Role.ADMIN,
                    is_active=True,
                ):
                    OrganisationNotification.objects.get_or_create(
                        recipient=admin_user,
                        corrigendum=corrigendum,
                        defaults={
                            'organisation': profile,
                            'tender': tender,
                            'title': f'Amendment No. {corrigendum.amendment_number} needs review',
                            'message': (
                                f'{tender.tender_reference}: {reason} '
                                'Review this amendment in Tender Amendments.'
                            ),
                        },
                    )
                add_audit_log(
                    profile,
                    request.user,
                    'corrigendum_submitted_for_review',
                    corrigendum,
                    f'Amendment No. {corrigendum.amendment_number} submitted for Admin approval.',
                )
        except (IntegrityError, DjangoValidationError, ValidationError):
            cleanup_corrigendum_uploads(uploaded_paths)
            raise

        created_corrigendum = Corrigendum.objects.select_related(
            'tender',
            'created_by',
            'replaces_attachment',
        ).prefetch_related('supporting_documents').get(pk=corrigendum.pk)
        return Response(
            CorrigendumSerializer(created_corrigendum, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class CancellationView(generics.ListCreateAPIView):
    serializer_class = TenderCancellationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser]

    def get_queryset(self):
        profile = get_profile(self.request)
        return TenderCancellation.objects.filter(tender__organisation=profile, tender_id=self.kwargs['tender_id']).order_by('-created_at')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            pk=self.kwargs['tender_id'],
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if Tender.Status.CANCELLED not in ALLOWED_TENDER_TRANSITIONS.get(tender.status, set()):
            return Response(
                {'detail': 'This tender is not in a state that can be cancelled.'},
                status=409,
            )
        if tender.cancellation_requests.filter(status=TenderCancellation.Status.REQUESTED).exists():
            return Response(
                {'detail': 'A cancellation request is already awaiting Admin review.'},
                status=409,
            )
        try:
            with transaction.atomic():
                return super().create(request, *args, **kwargs)
        except IntegrityError:
            return Response(
                {'detail': 'A cancellation request is already awaiting Admin review.'},
                status=409,
            )

    def perform_create(self, serializer):
        profile = get_profile(self.request)
        tender = Tender.objects.filter(pk=self.kwargs['tender_id'], organisation=profile).first()
        if tender is None:
            raise ValidationError({'detail': 'Tender not found.'})
        uploaded = self.request.FILES.get('supporting_document')
        validate_owned_file(uploaded)
        stored = store_organisation_file(
            uploaded,
            f'organisation/{profile.pk}/tenders/{tender.pk}/cancellations',
        ) if uploaded else ''
        request_record = serializer.save(
            tender=tender,
            requested_by=self.request.user,
            supporting_document=stored,
        )
        TenderCancellationHistory.objects.create(
            cancellation=request_record,
            changed_by=self.request.user,
            status=request_record.status,
            remarks='Cancellation request submitted.',
        )
        add_audit_log(profile, self.request.user, 'cancellation_requested', request_record, 'Tender cancellation request submitted.')
        user_model = get_user_model()
        for admin_user in user_model.objects.filter(
            role=user_model.Role.ADMIN,
            is_active=True,
        ):
            OrganisationNotification.objects.get_or_create(
                recipient=admin_user,
                cancellation=request_record,
                defaults={
                    'organisation': profile,
                    'tender': tender,
                    'title': 'Tender cancellation request',
                    'message': f'{tender.tender_reference}: {request_record.reason}',
                },
            )


class ReceivedBidView(generics.ListAPIView):
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get_queryset(self):
        profile = get_profile(self.request)
        tender_id = self.request.query_params.get('tender')
        bids = Bid.objects.filter(tender__organisation=profile)
        if tender_id:
            bids = bids.filter(tender_id=tender_id)
        return bids.select_related(
            'bidder',
            'bidder__investor_profile',
            'tender',
            'financial_bid',
        ).prefetch_related(
            'documents',
            'submission_versions',
        ).order_by('-submission_time')


def _tender_evaluation_requirements(tender):
    def configured(fields):
        return [
            {'key': key, 'label': label, 'description': getattr(tender, key)}
            for key, label in fields
            if str(getattr(tender, key) or '').strip()
        ]

    return {
        'eligibility': configured(ELIGIBILITY_REQUIREMENT_FIELDS),
        'technical': configured(TECHNICAL_REQUIREMENT_FIELDS),
        'experience': configured((
            ('minimum_experience', 'Minimum experience'),
            ('similar_work_experience', 'Similar work experience'),
        )),
        'documents': [
            {'key': str(category).strip(), 'label': str(category).strip(), 'mandatory': True}
            for category in (tender.required_documents or [])
            if str(category).strip()
        ],
    }


class EvaluationBidPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class TechnicalEvaluationBidsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.filter(pk=tender_id, organisation=profile).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)

        bids = Bid.objects.filter(tender=tender)
        search = request.query_params.get('search', '').strip()
        if search:
            bids = bids.filter(
                Q(bid_reference__icontains=search)
                | Q(bidder__full_name__icontains=search)
                | Q(bidder__investor_profile__legal_company_name__icontains=search)
            )
        status_filter = request.query_params.get('status', '').strip()
        if status_filter in {choice[0] for choice in Bid.Status.choices}:
            bids = bids.filter(status=status_filter)

        all_bids = Bid.objects.filter(tender=tender)
        total = all_bids.count()
        admin_verified = all_bids.filter(
            bidder__investor_profile__verification_status=InvestorCompanyProfile.VerificationStatus.VERIFIED,
        ).count()
        admin_review_pending = all_bids.filter(
            bidder__investor_profile__verification_status__in=[
                InvestorCompanyProfile.VerificationStatus.PENDING,
                InvestorCompanyProfile.VerificationStatus.UNDER_REVIEW,
            ],
        ).count()

        bids = bids.select_related(
            'bidder',
            'bidder__investor_profile',
            'tender',
        ).prefetch_related(
            Prefetch(
                'technical_evaluations',
                queryset=TechnicalEvaluation.objects.select_related('evaluator').order_by('-created_at', '-pk'),
                to_attr='ordered_technical_evaluations',
            ),
            Prefetch(
                'clarifications',
                queryset=BidClarification.objects.order_by('-created_at'),
                to_attr='prefetched_clarifications',
            ),
            Prefetch('documents', to_attr='prefetched_bid_documents'),
        ).order_by('-submission_time', '-pk')
        paginator = EvaluationBidPagination()
        page = paginator.paginate_queryset(bids, request, view=self)
        results = BidSerializer(page, many=True, context={'request': request}).data
        page_number = paginator.page.number
        page_size = paginator.get_page_size(request) or paginator.page.paginator.per_page
        return Response({
            'tender': {
                'id': tender.pk,
                'reference': tender.tender_reference,
                'title': tender.tender_title,
                'submission_deadline': tender.bid_submission_deadline,
                'technical_bid_opening': tender.technical_bid_opening,
                'status': tender.status,
                'requirements': _tender_evaluation_requirements(tender),
            },
            'summary': {
                'total_applications': total,
                'admin_verified_profiles': admin_verified,
                'admin_review_pending': admin_review_pending,
            },
            'results': results,
            'pagination': {
                'page': page_number,
                'page_size': page_size,
                'total': paginator.page.paginator.count,
                'pages': paginator.page.paginator.num_pages,
            },
        })


def _evaluation_document_urls(request, document, category, field_name='file'):
    base = reverse(
        'organisation-private-file',
        kwargs={
            'category': category,
            'object_id': document.pk,
            'field_name': field_name,
        },
        request=request,
    )
    return {
        'preview_url': f'{base}?inline=1',
        'download_url': f'{base}?download=1',
    }


class TechnicalEvaluationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, bid_id):
        profile = get_profile(request)
        bid = Bid.objects.filter(
            pk=bid_id,
            tender__organisation=profile,
        ).select_related(
            'tender',
            'bidder',
            'bidder__investor_profile',
        ).prefetch_related(
            'documents',
            'submission_versions',
            Prefetch(
                'technical_evaluations',
                queryset=TechnicalEvaluation.objects.select_related('evaluator').order_by('-created_at', '-pk'),
            ),
            Prefetch(
                'clarifications',
                queryset=BidClarification.objects.select_related(
                    'submitted_by',
                    'responded_by',
                ).prefetch_related('history__changed_by').order_by('-created_at', '-pk'),
            ),
        ).first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)

        company_profile = InvestorCompanyProfile.objects.filter(owner_id=bid.bidder_id).first()
        profile_documents = []
        if company_profile:
            for document in InvestorDocument.objects.filter(
                profile=company_profile,
            ).select_related('reviewed_by').order_by('document_type', '-is_current', '-uploaded_at', '-pk'):
                profile_documents.append({
                    'id': document.pk,
                    'document_type': document.document_type,
                    'title': document.title,
                    'file_name': document.original_filename or document.file.name,
                    'file_type': document.file_type,
                    'file_size': document.file_size,
                    'expiry_date': document.expiry_date,
                    'status': document.status,
                    'remarks': document.remarks,
                    'reviewed_by_name': document.reviewed_by.full_name if document.reviewed_by else '',
                    'reviewed_at': document.reviewed_at,
                    'is_current': document.is_current,
                    'uploaded_at': document.uploaded_at,
                    **_evaluation_document_urls(request, document, 'investor-document'),
                })

        registration_status = InvestorTenderRegistration.objects.filter(
            investor_id=bid.bidder_id,
            tender_id=bid.tender_id,
        ).values_list('payment_status', flat=True).first() or 'not_registered'
        evaluations = list(bid.technical_evaluations.all())
        clarifications = list(bid.clarifications.all())
        bidder_id = bid.bidder_id
        bidder_applications = Bid.objects.filter(
            bidder_id=bidder_id,
        ).exclude(tender__status=Tender.Status.CANCELLED)
        bidder_awards = TenderAward.objects.filter(
            selected_bid__bidder_id=bidder_id,
            status=TenderAward.Status.AWARD_APPROVED,
        ).exclude(tender__status=Tender.Status.CANCELLED)
        bidder_contracts = Contract.objects.filter(
            award__selected_bid__bidder_id=bidder_id,
        ).exclude(tender__status=Tender.Status.CANCELLED)
        return Response({
            'bid': BidSerializer(bid, context={'request': request}).data,
            'tender': {
                'id': bid.tender_id,
                'reference': bid.tender.tender_reference,
                'title': bid.tender.tender_title,
                'submission_deadline': bid.tender.bid_submission_deadline,
                'requirements': _tender_evaluation_requirements(bid.tender),
            },
            'registration_status': registration_status,
            'bidder_history': {
                'applications': bidder_applications.count(),
                'awards': bidder_awards.count(),
                'contracts': bidder_contracts.count(),
                'completed_contracts': bidder_contracts.filter(
                    completion_status__iexact='completed',
                ).count(),
            },
            'company_profile': {
                'legal_company_name': company_profile.legal_company_name,
                'business_type': company_profile.business_type,
                'registration_number': company_profile.registration_number,
                'pan_number': company_profile.pan_number,
                'gst_number': company_profile.gst_number,
                'registered_address': company_profile.registered_address,
                'office_address': company_profile.office_address,
                'state': company_profile.state,
                'district': company_profile.district,
                'city': company_profile.city,
                'pin_code': company_profile.pin_code,
                'authorised_representative': company_profile.authorised_representative,
                'designation': company_profile.designation,
                'previous_experience': company_profile.previous_experience,
                'technical_capabilities': company_profile.technical_capabilities,
                'relevant_certifications': company_profile.relevant_certifications,
                'verification_status': company_profile.verification_status,
                'verification_remarks': company_profile.verification_remarks,
                'documents': profile_documents,
            } if company_profile else None,
            'evaluations': TechnicalEvaluationSerializer(
                evaluations,
                many=True,
                context={'request': request},
            ).data,
            'clarifications': BidClarificationSerializer(
                clarifications,
                many=True,
                context={'request': request},
            ).data,
        })

    def post(self, request, bid_id):
        return Response(
            {'detail': 'Technical Evaluation is read-only. Review submitted evidence and use the award workflow to select a winner.'},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class ClarificationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, bid_id):
        profile = get_profile(request)
        bid = Bid.objects.filter(pk=bid_id, tender__organisation=profile).first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)
        return Response(BidClarificationSerializer(
            BidClarification.objects.filter(bid=bid).select_related(
                'submitted_by',
                'responded_by',
            ).prefetch_related(
                'history__changed_by',
            ).order_by('-created_at'),
            many=True,
            context={'request': request},
        ).data)

    @transaction.atomic
    def post(self, request, bid_id):
        profile = get_profile(request)
        bid = Bid.objects.filter(pk=bid_id, tender__organisation=profile).first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        clarification_id = request.data.get('clarification_id')
        clarification = BidClarification.objects.select_related('submitted_by').filter(
            pk=clarification_id,
            bid=bid,
        ).first()
        if clarification is None:
            return Response({'detail': 'Clarification not found.'}, status=404)
        if clarification.submitted_by.role != 'investor' or clarification.status != BidClarification.Status.OPEN:
            return Response({'detail': 'This clarification is not awaiting an Organisation response.'}, status=409)
        response_text = request.data.get('response', '')
        if not isinstance(response_text, str) or not response_text.strip():
            return Response({'detail': 'A clarification response is required.'}, status=400)
        if len(response_text) > 4000:
            return Response({'detail': 'A clarification response cannot exceed 4,000 characters.'}, status=400)
        clarification.response = response_text.strip()
        clarification.responded_by = request.user
        clarification.responded_at = timezone.now()
        clarification.status = BidClarification.Status.RESPONDED
        response_attachment = request.FILES.get('response_attachment')
        validate_owned_file(response_attachment)
        if response_attachment:
            clarification.response_attachment = store_organisation_file(
                response_attachment,
                f'organisation/{profile.pk}/bids/{bid.pk}/clarifications/responses',
            )
        clarification.save(update_fields=[
            'response',
            'responded_by',
            'responded_at',
            'status',
            'response_attachment',
        ])
        BidClarificationHistory.objects.create(
            clarification=clarification,
            changed_by=request.user,
            event_type=BidClarificationHistory.EventType.RESPONSE,
            status=clarification.status,
            remarks=clarification.response,
        )
        OrganisationNotification.objects.create(
            organisation=profile,
            recipient=bid.bidder,
            tender=bid.tender,
            title='Organisation clarification response',
            message=f'A response is available for your clarification on {bid.tender.tender_reference}.',
        )
        add_audit_log(profile, request.user, 'clarification_response_recorded', clarification, 'Organisation clarification response recorded.')
        return Response(BidClarificationSerializer(
            clarification,
            context={'request': request},
        ).data)


class ClarificationRequestView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    @transaction.atomic
    def post(self, request, bid_id):
        profile = get_profile(request)
        bid = Bid.objects.filter(
            pk=bid_id,
            tender__organisation=profile,
        ).select_related('tender', 'bidder').first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        query = request.data.get('query', '')
        if not isinstance(query, str) or not query.strip():
            return Response({'detail': 'A clarification question is required.'}, status=400)
        if len(query) > 4000:
            return Response({'detail': 'A clarification question cannot exceed 4,000 characters.'}, status=400)
        deadline = request.data.get('deadline')
        if deadline and isinstance(deadline, str):
            deadline = parse_datetime(deadline)
            if deadline is None:
                return Response({'detail': 'Enter a valid clarification deadline.'}, status=400)
            if timezone.is_naive(deadline):
                deadline = timezone.make_aware(deadline, timezone.get_current_timezone())
        if deadline and deadline <= timezone.now():
            return Response({'detail': 'The bidder response deadline must be in the future.'}, status=400)
        attachment = request.FILES.get('attachment')
        validate_owned_file(attachment)
        if attachment:
            attachment = store_organisation_file(
                attachment,
                f'organisation/{profile.pk}/bids/{bid.pk}/clarifications/requests',
            )
        clarification = BidClarification.objects.create(
            bid=bid,
            submitted_by=request.user,
            query=query.strip(),
            attachment=attachment or '',
            deadline=deadline,
            status=BidClarification.Status.OPEN,
        )
        BidClarificationHistory.objects.create(
            clarification=clarification,
            changed_by=request.user,
            event_type=BidClarificationHistory.EventType.REQUESTED,
            status=clarification.status,
            remarks=clarification.query,
        )
        OrganisationNotification.objects.create(
            organisation=profile,
            recipient=bid.bidder,
            tender=bid.tender,
            title='Tender clarification requested',
            message=f'Your response is requested for {bid.tender.tender_reference}.',
        )
        add_audit_log(
            profile,
            request.user,
            'clarification_requested',
            clarification,
            f'Clarification requested for bid {bid.bid_reference}.',
        )
        return Response(
            BidClarificationSerializer(clarification, context={'request': request}).data,
            status=201,
        )


class ClarificationStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, bid_id, clarification_id):
        profile = get_profile(request)
        clarification = BidClarification.objects.select_for_update().filter(
            pk=clarification_id,
            bid_id=bid_id,
            bid__tender__organisation=profile,
        ).select_related('bid__tender').first()
        if clarification is None:
            return Response({'detail': 'Clarification not found.'}, status=404)
        if clarification.bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        next_status = request.data.get('status')
        if next_status not in {
            BidClarification.Status.RESOLVED,
            BidClarification.Status.FURTHER_REVIEW,
        }:
            return Response({'detail': 'Choose Resolved or Further Review.'}, status=400)
        remarks = request.data.get('remarks', '')
        if not isinstance(remarks, str) or (next_status == BidClarification.Status.FURTHER_REVIEW and not remarks.strip()):
            return Response({'detail': 'A reason is required when further review is needed.'}, status=400)
        clarification.status = next_status
        clarification.save(update_fields=['status'])
        BidClarificationHistory.objects.create(
            clarification=clarification,
            changed_by=request.user,
            event_type=BidClarificationHistory.EventType.STATUS_CHANGED,
            status=next_status,
            remarks=remarks.strip(),
        )
        add_audit_log(
            profile,
            request.user,
            'clarification_status_changed',
            clarification,
            f'Clarification status changed to {next_status}.',
        )
        return Response(BidClarificationSerializer(
            clarification,
            context={'request': request},
        ).data)


class FinancialEvaluationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.filter(
            pk=tender_id,
            organisation=profile,
        ).select_related('financial_evaluation_finalised_by').first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        eligible_bids = Bid.objects.filter(
            tender=tender,
            status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
        ).select_related(
            'bidder',
            'bidder__investor_profile',
            'financial_bid',
        ).prefetch_related(
            Prefetch(
                'technical_evaluations',
                queryset=TechnicalEvaluation.objects.order_by('-created_at', '-pk'),
                to_attr='ordered_technical_evaluations',
            ),
        ).order_by('submission_time', 'pk')
        financial_bids = FinancialBid.objects.filter(
            bid__in=eligible_bids,
        ).select_related(
            'bid',
            'bid__bidder',
            'bid__bidder__investor_profile',
            'opened_by',
            'evaluated_by',
        ).prefetch_related(
            Prefetch(
                'evaluation_history',
                queryset=FinancialBidEvaluationHistory.objects.select_related('changed_by').order_by('-created_at', '-pk'),
            ),
        ).order_by('quoted_amount', 'bid__submission_time', 'pk')
        eligible_count = eligible_bids.count()
        submitted_count = financial_bids.count()
        opened_count = financial_bids.filter(opened=True).count()
        opening_allowed = bool(
            tender.status != Tender.Status.CANCELLED
            and (
                tender.status in {Tender.Status.CLOSED, Tender.Status.AWARDED}
                or (
                    tender.financial_bid_opening
                    and tender.financial_bid_opening <= timezone.now()
                )
            )
        )
        bidder_rows = []
        for bid in eligible_bids:
            financial = getattr(bid, 'financial_bid', None)
            evaluations = getattr(bid, 'ordered_technical_evaluations', [])
            latest_evaluation = evaluations[0] if evaluations else None
            bidder_profile = getattr(bid.bidder, 'investor_profile', None)
            bidder_rows.append({
                'bid_id': bid.pk,
                'bid_reference': bid.bid_reference,
                'bidder_name': bid.bidder.full_name,
                'bidder_company_name': bidder_profile.legal_company_name if bidder_profile else '',
                'bidder_profile_image_url': (
                    f"{reverse('investor-profile-image', request=request)}?investor_id={bid.bidder_id}&bid_id={bid.pk}"
                    if bidder_profile and bidder_profile.profile_image else ''
                ),
                'technical_decision_at': latest_evaluation.created_at if latest_evaluation else None,
                'technical_remarks': latest_evaluation.remarks if latest_evaluation else '',
                'boq_status': 'submitted' if financial else 'not_submitted',
                'boq_submitted_at': financial.created_at if financial else None,
                'opening_status': (
                    'opened' if financial and financial.opened
                    else 'sealed' if financial
                    else 'not_submitted'
                ),
                'financial_status': financial.evaluation_status if financial else 'not_submitted',
            })

        result = []
        responsive_rank = 0
        for financial in financial_bids.filter(opened=True):
            bid = financial.bid
            bid_details = BidSerializer(
                bid,
                context={'request': request},
            ).data
            if financial.evaluation_status == FinancialBid.EvaluationStatus.RESPONSIVE:
                responsive_rank += 1
                rank = responsive_rank
            else:
                rank = None
            result.append({
                'rank': rank,
                'bid_id': bid.pk,
                'bid_reference': bid.bid_reference,
                'bidder_name': bid.bidder.full_name,
                'bidder_company_name': bid_details['bidder_company_name'],
                'bidder_profile_image_url': bid_details['bidder_profile_image_url'],
                'quoted_amount': financial.quoted_amount,
                'boq_data': financial.boq_data,
                'remarks': financial.remarks,
                'evaluation_status': financial.evaluation_status,
                'evaluation_remarks': financial.evaluation_remarks,
                'evaluated_by_name': financial.evaluated_by.full_name if financial.evaluated_by else '',
                'evaluated_at': financial.evaluated_at,
                'opened_by_name': financial.opened_by.full_name if financial.opened_by else '',
                'opened_at': financial.opened_at,
                'evaluation_history': FinancialBidEvaluationHistorySerializer(
                    financial.evaluation_history.all(),
                    many=True,
                ).data,
                'original_workbook_url': reverse(
                    'organisation-submitted-boq-workbook',
                    kwargs={'bid_id': bid.pk},
                    request=request,
                ) if financial.original_workbook_path else '',
            })
        return Response({
            'tender': {
                'id': tender.pk,
                'reference': tender.tender_reference,
                'title': tender.tender_title,
                'status': tender.status,
                'financial_opening': tender.financial_bid_opening,
                'evaluation_finalised': tender.financial_evaluation_finalised,
                'evaluation_finalised_at': tender.financial_evaluation_finalised_at,
                'evaluation_finalised_by': (
                    tender.financial_evaluation_finalised_by.full_name
                    if tender.financial_evaluation_finalised_by else ''
                ),
            },
            'opening_allowed': opening_allowed,
            'financial_opened': opened_count > 0,
            'eligible_bidders': bidder_rows,
            'summary': {
                'eligible_applications': eligible_count,
                'boqs_submitted': submitted_count,
                'boqs_missing': max(eligible_count - submitted_count, 0),
                'bids_awaiting_opening': financial_bids.filter(opened=False).count(),
                'bids_opened': opened_count,
                'under_evaluation': financial_bids.filter(
                    evaluation_status__in=[
                        FinancialBid.EvaluationStatus.PENDING,
                        FinancialBid.EvaluationStatus.UNDER_REVIEW,
                        FinancialBid.EvaluationStatus.FURTHER_REVIEW,
                    ],
                    opened=True,
                ).count(),
                'financially_responsive': financial_bids.filter(
                    evaluation_status=FinancialBid.EvaluationStatus.RESPONSIVE,
                    opened=True,
                ).count(),
                'financially_non_responsive': financial_bids.filter(
                    evaluation_status=FinancialBid.EvaluationStatus.NON_RESPONSIVE,
                    opened=True,
                ).count(),
                'evaluation_finalised': tender.financial_evaluation_finalised,
            },
            'comparative_statement': result,
        })


class FinancialBidEvaluationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, bid_id):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            bids__pk=bid_id,
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'An opened financial bid for this Organisation was not found.'}, status=404)
        if tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if tender.financial_evaluation_finalised:
            return Response({'detail': 'Financial evaluation is finalised. Reopen it with a recorded reason first.'}, status=409)
        financial = FinancialBid.objects.select_for_update().filter(
            bid_id=bid_id,
            bid__tender=tender,
            bid__status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
            opened=True,
        ).select_related('bid').first()
        if financial is None:
            return Response({'detail': 'An opened financial bid for this Organisation was not found.'}, status=404)
        next_status = request.data.get('status')
        allowed_statuses = {choice[0] for choice in FinancialBid.EvaluationStatus.choices}
        if next_status not in allowed_statuses:
            return Response({'detail': 'Choose a valid financial evaluation status.'}, status=400)
        remarks = request.data.get('remarks', '')
        if not isinstance(remarks, str) or len(remarks) > 4000:
            return Response({'detail': 'Financial remarks must be text no longer than 4,000 characters.'}, status=400)
        if next_status == FinancialBid.EvaluationStatus.NON_RESPONSIVE and not remarks.strip():
            return Response({'detail': 'A reason is required for a financially non-responsive decision.'}, status=400)
        if next_status == FinancialBid.EvaluationStatus.FURTHER_REVIEW and not remarks.strip():
            return Response({'detail': 'A reason is required when further review is needed.'}, status=400)
        if (
            financial.evaluation_status in {
                FinancialBid.EvaluationStatus.RESPONSIVE,
                FinancialBid.EvaluationStatus.NON_RESPONSIVE,
            }
            and next_status == FinancialBid.EvaluationStatus.UNDER_REVIEW
            and not remarks.strip()
        ):
            return Response({'detail': 'A reason is required to reopen this financial review.'}, status=400)

        financial.evaluation_status = next_status
        financial.evaluation_remarks = remarks.strip()
        financial.evaluated_by = request.user
        financial.evaluated_at = timezone.now()
        financial.save(update_fields=[
            'evaluation_status',
            'evaluation_remarks',
            'evaluated_by',
            'evaluated_at',
        ])
        FinancialBidEvaluationHistory.objects.create(
            financial_bid=financial,
            changed_by=request.user,
            status=next_status,
            remarks=remarks.strip(),
        )
        add_audit_log(
            profile,
            request.user,
            'financial_bid_evaluation_recorded',
            financial,
            f'Financial decision recorded as {next_status}.',
        )
        return Response({
            'bid_id': financial.bid_id,
            'evaluation_status': financial.evaluation_status,
            'evaluation_remarks': financial.evaluation_remarks,
            'evaluated_by_name': request.user.full_name,
            'evaluated_at': financial.evaluated_at,
            'evaluation_history': FinancialBidEvaluationHistorySerializer(
                financial.evaluation_history.select_related('changed_by').order_by('-created_at', '-pk'),
                many=True,
            ).data,
        })


class FinancialEvaluationFinaliseView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            pk=tender_id,
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        action = request.data.get('action', 'finalise')
        if action == 'reopen':
            reason = request.data.get('reason', '')
            if not isinstance(reason, str) or not reason.strip():
                return Response({'detail': 'A reason is required to reopen financial evaluation.'}, status=400)
            if not tender.financial_evaluation_finalised:
                return Response({'detail': 'Financial evaluation is not finalised.'}, status=409)
            tender.financial_evaluation_finalised = False
            tender.financial_evaluation_finalised_at = None
            tender.financial_evaluation_finalised_by = None
            tender.save(update_fields=[
                'financial_evaluation_finalised',
                'financial_evaluation_finalised_at',
                'financial_evaluation_finalised_by',
                'updated_at',
            ])
            add_audit_log(
                profile,
                request.user,
                'financial_evaluation_reopened',
                tender,
                reason.strip(),
            )
            return Response({'evaluation_finalised': False})
        if action != 'finalise':
            return Response({'detail': 'Choose a valid financial evaluation action.'}, status=400)
        if not tender.financial_evaluation_finalised:
            opening_allowed = (
                tender.status in {Tender.Status.CLOSED, Tender.Status.AWARDED}
                or bool(tender.financial_bid_opening and tender.financial_bid_opening <= timezone.now())
            )
            if not opening_allowed:
                return Response({'detail': 'Financial evaluation cannot be finalised before the opening date.'}, status=409)
            eligible_ids = list(Bid.objects.filter(
                tender=tender,
                status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
            ).values_list('pk', flat=True))
            if not eligible_ids:
                return Response({'detail': 'There are no eligible applications to finalise.'}, status=409)
            financial_bids = FinancialBid.objects.filter(bid_id__in=eligible_ids)
            missing_count = len(eligible_ids) - financial_bids.count()
            if missing_count:
                return Response({
                    'detail': f'{missing_count} eligible bidder(s) have no submitted financial BOQ.',
                    'missing_boqs': missing_count,
                }, status=409)
            unopened_count = financial_bids.filter(opened=False).count()
            if unopened_count:
                return Response({
                    'detail': 'Open all submitted financial BOQs before finalising the evaluation.',
                    'unopened_bids': unopened_count,
                }, status=409)
            unresolved_count = financial_bids.exclude(
                evaluation_status__in=[
                    FinancialBid.EvaluationStatus.RESPONSIVE,
                    FinancialBid.EvaluationStatus.NON_RESPONSIVE,
                ],
            ).count()
            if unresolved_count:
                return Response({
                    'detail': 'Complete or explicitly mark every opened financial bid before finalising.',
                    'unresolved_bids': unresolved_count,
                }, status=409)
            tender.financial_evaluation_finalised = True
            tender.financial_evaluation_finalised_at = timezone.now()
            tender.financial_evaluation_finalised_by = request.user
            tender.save(update_fields=[
                'financial_evaluation_finalised',
                'financial_evaluation_finalised_at',
                'financial_evaluation_finalised_by',
                'updated_at',
            ])
            add_audit_log(
                profile,
                request.user,
                'financial_evaluation_finalised',
                tender,
                'Financial evaluation finalised by the Organisation.',
            )
        return Response({
            'evaluation_finalised': tender.financial_evaluation_finalised,
            'finalised_at': tender.financial_evaluation_finalised_at,
            'finalised_by': request.user.full_name,
        })


class OrganisationSubmittedBOQWorkbookView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, bid_id):
        profile = get_profile(request)
        financial = FinancialBid.objects.select_related('bid', 'bid__tender').filter(
            bid_id=bid_id,
            bid__tender__organisation=profile,
            opened=True,
        ).first()
        if financial is None:
            return Response({'detail': 'Opened submitted BOQ workbook not found.'}, status=404)
        if not financial.original_workbook_path:
            return Response({'detail': 'This application was completed in the in-app BOQ editor.'}, status=404)
        from django.core.files.storage import default_storage
        try:
            if default_storage.exists(financial.original_workbook_path):
                return FileResponse(
                    default_storage.open(financial.original_workbook_path, 'rb'),
                    as_attachment=True,
                    filename=financial.original_workbook_name or f'submitted-boq-{bid_id}',
                )
        except (FileNotFoundError, OSError):
            logger.exception('Could not read local opened BOQ workbook.')
        try:
            signed_url = create_supabase_signed_url(
                financial.original_workbook_path,
                download=True,
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an opened Organisation BOQ workbook.')
            return Response({'detail': 'Submitted BOQ workbook is temporarily unavailable.'}, status=502)
        if not signed_url:
            return Response({
                'detail': 'Submitted BOQ workbook storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        return HttpResponseRedirect(signed_url)


class TenderAwardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            pk=tender_id,
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if TenderAward.objects.filter(tender=tender).exists():
            return Response({'detail': 'An award has already been saved for this tender.'}, status=409)
        selected_bid_id = request.data.get('selected_bid')
        bid = Bid.objects.filter(
            pk=selected_bid_id,
            tender=tender,
            status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
        ).first()
        if bid is None:
            return Response({'detail': 'Select an eligible bidder for this tender.'}, status=400)
        if not tender.financial_evaluation_finalised:
            return Response({'detail': 'Finalise financial evaluation before saving the award.'}, status=409)
        financial_bid = FinancialBid.objects.filter(
            bid=bid,
            opened=True,
            evaluation_status=FinancialBid.EvaluationStatus.RESPONSIVE,
        ).first()
        if financial_bid is None:
            return Response({'detail': 'The selected bidder must have a financially responsive, opened BOQ.'}, status=409)
        raw_award_amount = request.data.get('award_amount')
        award_date = parse_date(str(request.data.get('award_date') or ''))
        if not raw_award_amount or award_date is None:
            return Response({'detail': 'Award amount and award date are required.'}, status=400)
        try:
            award_amount = Decimal(str(raw_award_amount))
        except (InvalidOperation, TypeError, ValueError):
            return Response({'detail': 'Enter a valid award amount.'}, status=400)
        amount_exponent = award_amount.as_tuple().exponent
        if (
            not award_amount.is_finite()
            or award_amount <= 0
            or award_amount > Decimal('9999999999999999.99')
            or not isinstance(amount_exponent, int)
            or amount_exponent < -2
        ):
            return Response({'detail': 'Award amount must be positive and use at most two decimal places.'}, status=400)
        remarks = request.data.get('remarks', '')
        if not isinstance(remarks, str) or len(remarks) > 4000:
            return Response({'detail': 'Award remarks must be text no longer than 4,000 characters.'}, status=400)
        letter = request.FILES.get('letter_of_award')
        work_order = request.FILES.get('work_order')
        validate_owned_file(letter)
        validate_owned_file(work_order)
        award = TenderAward.objects.create(
            tender=tender,
            selected_bid=bid,
            award_amount=award_amount,
            award_date=award_date,
            remarks=remarks.strip(),
            letter_of_award=store_organisation_file(letter, f'organisation/{profile.pk}/tenders/{tender.pk}/award/letters') if letter else '',
            work_order=store_organisation_file(work_order, f'organisation/{profile.pk}/tenders/{tender.pk}/award/work-orders') if work_order else '',
            status=TenderAward.Status.AWARD_APPROVED,
            created_by=request.user,
        )
        TenderAwardHistory.objects.create(
            award=award,
            changed_by=request.user,
            status=award.status,
            remarks='Tender award published to the selected Investor.',
        )
        bid.status = 'awarded'
        bid.save(update_fields=['status'])
        if not change_tender_status(tender, Tender.Status.AWARDED, request.user, 'Tender award record created.'):
            raise ValidationError('Tender status does not allow award creation.')
        create_notification(
            profile,
            bid.bidder,
            'Tender award decision',
            f'{tender.tender_reference} has been awarded to you. View the award in Investor Awards.',
        )
        add_audit_log(profile, request.user, 'tender_award_created', award, 'Tender award record created.')
        return Response(TenderAwardSerializer(award, context={'request': request}).data, status=201)

    def get(self, request, tender_id):
        profile = get_profile(request)
        award = TenderAward.objects.filter(tender__organisation=profile, tender_id=tender_id).first()
        if award is None:
            return Response(None)
        return Response(TenderAwardSerializer(award, context={'request': request}).data)


class ContractView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        contract = Contract.objects.filter(tender__organisation=profile, tender_id=tender_id).select_related('award').first()
        if contract is None:
            return Response({'detail': 'No contract record found.'}, status=404)
        return Response(ContractSerializer(contract, context={'request': request}).data)

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.filter(pk=tender_id, organisation=profile).first()
        if tender is not None and tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        award = getattr(tender, 'award', None) if tender else None
        if tender is None or award is None:
            return Response({'detail': 'A tender award is required before creating a contract.'}, status=400)
        contract_number = request.data.get('contract_number')
        start_date = request.data.get('start_date')
        end_date = request.data.get('end_date')
        contract_amount = request.data.get('contract_amount')
        if not all([contract_number, start_date, end_date, contract_amount]):
            return Response({'detail': 'Contract number, dates and amount are required.'}, status=400)
        agreement = request.FILES.get('agreement_document')
        work_order = request.FILES.get('work_order')
        completion = request.FILES.get('completion_certificate')
        validate_owned_file(agreement)
        validate_owned_file(work_order)
        validate_owned_file(completion)
        contract = Contract.objects.create(
            tender=tender,
            award=award,
            contract_number=contract_number,
            start_date=start_date,
            end_date=end_date,
            contract_amount=contract_amount,
            agreement_document=store_organisation_file(agreement, f'organisation/{profile.pk}/contracts/{contract_number}/agreements') if agreement else '',
            work_order=store_organisation_file(work_order, f'organisation/{profile.pk}/contracts/{contract_number}/work-orders') if work_order else '',
            completion_certificate=store_organisation_file(completion, f'organisation/{profile.pk}/contracts/{contract_number}/completion') if completion else '',
            completion_status=request.data.get('completion_status', 'in_progress'),
        )
        add_audit_log(profile, request.user, 'contract_created', contract, 'Contract record created.')
        return Response(ContractSerializer(contract, context={'request': request}).data, status=201)


class NotificationListView(generics.ListAPIView):
    serializer_class = OrganisationNotificationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get_queryset(self):
        profile = get_profile(self.request)
        return OrganisationNotification.objects.filter(
            organisation=profile,
            recipient=self.request.user,
        ).order_by('-created_at')


class NotificationUnreadCountView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        unread_count = OrganisationNotification.objects.filter(
            organisation=profile,
            recipient=request.user,
            is_read=False,
        ).count()
        return Response({'unread_count': unread_count})


class NotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def post(self, request, notification_id):
        profile = get_profile(request)
        notification = OrganisationNotification.objects.filter(pk=notification_id, organisation=profile, recipient=request.user).first()
        if notification is None:
            return Response({'detail': 'Notification not found.'}, status=404)
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=['is_read', 'read_at'])
        return Response(OrganisationNotificationSerializer(notification).data)


class SupportTicketView(generics.ListCreateAPIView):
    serializer_class = SupportTicketSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        profile = get_profile(self.request)
        return SupportTicket.objects.filter(organisation=profile, created_by=self.request.user).order_by('-created_at')

    def perform_create(self, serializer):
        profile = get_profile(self.request)
        uploaded = self.request.FILES.get('attachment')
        validate_owned_file(uploaded)
        stored_attachment = (
            store_organisation_file(uploaded, f'organisation/{profile.pk}/support')
            if uploaded
            else ''
        )
        ticket = serializer.save(
            organisation=profile,
            created_by=self.request.user,
            attachment=stored_attachment,
        )
        SupportTicketHistory.objects.create(
            ticket=ticket,
            changed_by=self.request.user,
            status=ticket.status,
            remarks='Support ticket created.',
        )
        add_audit_log(profile, self.request.user, 'support_ticket_created', ticket, 'Organisation support ticket created.')


class ReportsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        tenders = Tender.objects.filter(organisation=profile).select_related('boq').prefetch_related('attachments', 'equipment')
        bids = Bid.objects.filter(tender__organisation=profile)
        payments = TenderPayment.objects.filter(organisation=profile)
        contracts = Contract.objects.filter(tender__organisation=profile)
        awards = TenderAward.objects.filter(tender__organisation=profile)
        return Response({
            'tenders': tenders.values(
                'id', 'tender_reference', 'tender_title', 'status', 'estimated_value',
                'bid_submission_deadline', 'updated_at',
            ),
            'bids': bids.values(
                'id', 'bid_reference', 'tender_id', 'status', 'submission_time',
            ),
            'comparative_statements': [
                {
                    'tender_id': tender.pk,
                    'bids': list(FinancialBid.objects.filter(
                        bid__tender=tender,
                        opened=True,
                    ).select_related('bid', 'bid__bidder').order_by('quoted_amount').values(
                        'bid__bid_reference', 'bid__bidder__full_name', 'quoted_amount',
                    )),
                }
                for tender in tenders
                if FinancialBid.objects.filter(bid__tender=tender, opened=True).exists()
            ],
            'awards': awards.values(
                'id', 'tender_id', 'selected_bid_id', 'award_amount', 'award_date', 'status',
            ),
            'payments': payments.values(
                'id', 'tender_id', 'charge_amount', 'utr_reference', 'status', 'submitted_at',
            ),
            'contracts': contracts.values(
                'id', 'tender_id', 'contract_number', 'start_date', 'end_date', 'contract_amount',
                'completion_status',
            ),
        })


class PaymentHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        payment = TenderPayment.objects.filter(tender_id=tender_id, organisation=profile).first()
        if payment is None:
            return Response({'detail': 'No payment record found.'}, status=404)
        return Response(PaymentHistorySerializer(payment.history.order_by('-created_at'), many=True).data)


class CancellationHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        cancellations = TenderCancellation.objects.filter(
            tender_id=tender_id,
            tender__organisation=profile,
        ).prefetch_related('history').order_by('-created_at')
        if not cancellations.exists():
            return Response({'detail': 'No cancellation record found.'}, status=404)
        return Response([
            {
                'id': cancellation.pk,
                'status': cancellation.status,
                'reason': cancellation.reason,
                'remarks': cancellation.remarks,
                'created_at': cancellation.created_at,
                'history': TenderCancellationHistorySerializer(
                    cancellation.history.order_by('-created_at'),
                    many=True,
                ).data,
            }
            for cancellation in cancellations
        ])


class AwardHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        award = TenderAward.objects.filter(tender_id=tender_id, tender__organisation=profile).first()
        if award is None:
            return Response({'detail': 'No award record found.'}, status=404)
        return Response(TenderAwardHistorySerializer(award.history.order_by('-created_at'), many=True).data)


class ContractMilestoneView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        contract = Contract.objects.filter(tender_id=tender_id, tender__organisation=profile).first()
        if contract is None:
            return Response({'detail': 'No contract record found.'}, status=404)
        return Response(ContractMilestoneSerializer(contract.milestones.order_by('target_date'), many=True).data)

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        contract = Contract.objects.filter(tender_id=tender_id, tender__organisation=profile).first()
        if contract is None:
            return Response({'detail': 'No contract record found.'}, status=404)
        if contract.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        serializer = ContractMilestoneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        milestone = serializer.save(contract=contract)
        add_audit_log(profile, request.user, 'contract_milestone_created', milestone, 'Contract milestone created.')
        return Response(ContractMilestoneSerializer(milestone).data, status=201)


class ContractProgressView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, tender_id):
        profile = get_profile(request)
        contract = Contract.objects.filter(tender_id=tender_id, tender__organisation=profile).first()
        if contract is None:
            return Response({'detail': 'No contract record found.'}, status=404)
        return Response(ProgressRecordSerializer(contract.progress_records.order_by('-created_at'), many=True).data)

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        contract = Contract.objects.filter(tender_id=tender_id, tender__organisation=profile).first()
        if contract is None:
            return Response({'detail': 'No contract record found.'}, status=404)
        if contract.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        serializer = ProgressRecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = request.FILES.get('attachment')
        validate_owned_file(uploaded)
        stored_attachment = (
            store_organisation_file(uploaded, f'organisation/{profile.pk}/contracts/{contract.contract_number}/progress')
            if uploaded
            else ''
        )
        progress = serializer.save(contract=contract, attachment=stored_attachment)
        add_audit_log(profile, request.user, 'contract_progress_recorded', progress, 'Contract progress recorded.')
        return Response(ProgressRecordSerializer(progress).data, status=201)


class BidSubmissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, tender_id):
        if getattr(request.user, 'role', None) != 'investor':
            return Response({'detail': 'Only Investor accounts can submit bids.'}, status=403)
        tender = Tender.objects.filter(
            pk=tender_id,
        ).filter(
            Q(status=Tender.Status.PUBLISHED) | Q(status=Tender.Status.ACTIVE)
        ).first()
        if tender is None:
            return Response({'detail': 'Tender is not open for bid submission.'}, status=404)
        if tender.bid_submission_deadline and timezone.now() >= tender.bid_submission_deadline:
            return Response({'detail': 'The bid submission deadline has passed.'}, status=400)
        bid_reference = generate_unique_bid_reference(Bid)
        bid, created = Bid.objects.get_or_create(
            tender=tender,
            bidder=request.user,
            defaults={'bid_reference': bid_reference},
        )
        if not created:
            return Response({'detail': 'A bid has already been submitted for this tender.'}, status=409)
        profile = tender.organisation
        create_notification(
            profile,
            tender.created_by,
            'Bid submitted',
            f'A bid was submitted for tender {tender.tender_reference}.',
        )
        add_audit_log(profile, request.user, 'bid_submitted', bid, 'Investor bid submitted.')
        return Response(BidSerializer(bid).data, status=201)


class BidDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request, bid_id):
        bid = Bid.objects.select_related('tender').filter(pk=bid_id, bidder=request.user).first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        validate_owned_file(request.FILES.get('file'))
        serializer = BidDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = request.FILES.get('file')
        stored = store_organisation_file(uploaded, f'organisation/{bid.tender.organisation_id}/bids/{bid.pk}/documents')
        document = serializer.save(bid=bid, file=stored)
        add_audit_log(
            bid.tender.organisation,
            request.user,
            'bid_document_uploaded',
            document,
            'Investor bid document uploaded.',
        )
        return Response(BidDocumentSerializer(document).data, status=201)


class ClarificationSubmissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, bid_id):
        bid = Bid.objects.select_related('tender').filter(pk=bid_id, bidder=request.user).first()
        if bid is None:
            return Response({'detail': 'Bid not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if bid.tender.clarification_deadline and timezone.now() > bid.tender.clarification_deadline:
            return Response({'detail': 'The clarification deadline has passed.'}, status=400)
        validate_owned_file(request.FILES.get('attachment'))
        clarification = BidClarification.objects.create(
            bid=bid,
            submitted_by=request.user,
            query=request.data.get('query', ''),
            attachment=store_organisation_file(
                request.FILES.get('attachment'),
                f'organisation/{bid.tender.organisation_id}/bids/{bid.pk}/clarifications',
            ) if request.FILES.get('attachment') else '',
            deadline=bid.tender.clarification_deadline,
        )
        if not clarification.query:
            clarification.delete()
            return Response({'detail': 'Clarification query is required.'}, status=400)
        create_notification(
            bid.tender.organisation,
            bid.tender.created_by,
            'Bid clarification received',
            f'A clarification was submitted for tender {bid.tender.tender_reference}.',
        )
        add_audit_log(
            bid.tender.organisation,
            request.user,
            'clarification_submitted',
            clarification,
            'Investor clarification submitted.',
        )
        return Response(BidClarificationSerializer(clarification).data, status=201)


class FinancialBidSubmissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, tender_id=None):
        return Response(
            {'detail': 'Scalar financial bids are no longer accepted. Complete the published BOQ from your application.'},
            status=410,
        )


class FinancialBidOpeningView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_profile(request)
        tender = Tender.objects.select_for_update().filter(
            pk=tender_id,
            organisation=profile,
        ).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        if tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if tender.status not in {Tender.Status.CLOSED, Tender.Status.AWARDED}:
            now = timezone.now()
            if not tender.financial_bid_opening or tender.financial_bid_opening > now:
                return Response({'detail': 'Financial bid opening date has not been reached.'}, status=409)
        if tender.financial_evaluation_finalised:
            return Response({'detail': 'Financial evaluation is finalised and cannot be reopened by opening bids.'}, status=409)
        now = timezone.now()
        opened = FinancialBid.objects.filter(
            bid__tender=tender,
            bid__status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
            opened=False,
        ).update(opened=True, opened_at=now, opened_by=request.user)
        add_audit_log(
            profile,
            request.user,
            'financial_bids_opened',
            tender,
            f'{opened} previously sealed financial bid(s) opened.',
        )
        return Response({
            'detail': 'Qualified financial bids are now open.',
            'opened_count': opened,
            'already_open': FinancialBid.objects.filter(
                bid__tender=tender,
                bid__status__in=FINANCIAL_BID_ELIGIBLE_STATUSES,
                opened=True,
            ).count(),
        })


class SupportTicketHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request, ticket_id):
        profile = get_profile(request)
        ticket = SupportTicket.objects.filter(pk=ticket_id, organisation=profile, created_by=request.user).first()
        if ticket is None:
            return Response({'detail': 'Support ticket not found.'}, status=404)
        return Response(SupportTicketHistorySerializer(ticket.history.order_by('-created_at'), many=True).data)


class OrganisationAuditHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]

    def get(self, request):
        profile = get_profile(request)
        logs = OrganisationAuditLog.objects.filter(organisation=profile).order_by('-created_at')[:500]
        return Response(OrganisationAuditLogSerializer(logs, many=True).data)


class ProfileLogoView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOrganisationUser]
    parser_classes = [MultiPartParser]

    def post(self, request):
        profile = get_profile(request)
        logo = request.FILES.get('logo')
        validate_profile_logo(logo)
        try:
            object_path = upload_supabase_private_file(logo, f'organisation/{profile.pk}/logo')
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not upload the Organisation logo to private Supabase Storage.')
            return Response({'detail': 'Logo storage upload failed. Please retry.'}, status=502)
        if not object_path:
            return Response({
                'detail': 'Logo was not saved: private Supabase storage is not configured.',
                'code': 'logo_storage_unavailable',
            }, status=503)
        profile.logo = object_path
        profile.save(update_fields=['logo', 'updated_at'])
        add_audit_log(profile, request.user, 'organisation_logo_uploaded', profile, 'Organisation logo uploaded.')
        return Response(OrganisationProfileSerializer(profile, context={'request': request}).data)


class PrivateFileView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, category, object_id, field_name):
        is_organisation = getattr(request.user, 'role', None) == 'organisation'
        is_admin = getattr(request.user, 'role', None) == 'admin' or request.user.is_superuser
        is_investor = getattr(request.user, 'role', None) == 'investor'
        is_public_logo = category == 'profile' and not is_admin
        if not is_organisation and not is_admin and not is_investor and not is_public_logo:
            return Response({'detail': 'Document access denied.'}, status=403)
        profile = get_profile(request) if is_organisation else None
        file_field = None
        object_map = {
            'profile': (OrganisationProfile, 'logo'),
            'profile-document': (OrganisationDocument, 'file'),
            'tender-document': (TenderAttachment, 'file'),
            'payment-screenshot': (TenderPayment, 'payment_screenshot'),
            'payment-receipt': (TenderPayment, 'receipt'),
            'corrigendum': (Corrigendum, 'revised_document'),
            'corrigendum-supporting-document': (CorrigendumDocument, 'file'),
            'cancellation': (TenderCancellation, 'supporting_document'),
            'bid-document': (BidDocument, 'file'),
            'investor-document': (InvestorDocument, 'file'),
            'clarification': (BidClarification, 'attachment'),
            'clarification-response': (BidClarification, 'response_attachment'),
        }
        model_field = object_map.get(category)
        if model_field is None:
            return Response({'detail': 'Unknown document category.'}, status=404)
        model, default_field = model_field
        if field_name != default_field:
            return Response({'detail': 'Document not found.'}, status=404)
        file_field_name = default_field
        obj = model.objects.filter(pk=object_id).first()
        if obj is None:
            return Response({'detail': 'Document not found.'}, status=404)

        is_own_profile_logo = bool(
            is_organisation
            and category == 'profile'
            and obj.owner_id == request.user.pk
        )
        if is_public_logo and not is_own_profile_logo and (
            not obj.logo
            or not obj.tenders.filter(
                status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
            ).exists()
        ):
            return Response({'detail': 'Document access denied.'}, status=403)

        if is_investor and not is_admin and category != 'profile':
            if category in {'corrigendum', 'corrigendum-supporting-document'}:
                corrigendum = obj if category == 'corrigendum' else obj.corrigendum
                tender = corrigendum.tender
                if tender.status == Tender.Status.CANCELLED:
                    return Response({'detail': 'Document access denied.'}, status=403)
                has_interest = (
                    Bid.objects.filter(tender=tender, bidder=request.user).exists()
                    or InvestorSavedTender.objects.filter(tender=tender, investor=request.user).exists()
                )
                is_public = tender.status in {Tender.Status.PUBLISHED, Tender.Status.ACTIVE}
                if corrigendum.status != Corrigendum.Status.PUBLISHED or not (is_public or has_interest):
                    return Response({'detail': 'Document access denied.'}, status=403)
            elif category == 'tender-document':
                tender = obj.tender
                if tender.status == Tender.Status.CANCELLED:
                    return Response({'detail': 'Document access denied.'}, status=403)
                has_interest = (
                    Bid.objects.filter(tender=tender, bidder=request.user).exists()
                    or InvestorSavedTender.objects.filter(tender=tender, investor=request.user).exists()
                    or InvestorTenderRegistration.objects.filter(tender=tender, investor=request.user).exists()
                )
                is_public = tender.status in {
                    Tender.Status.PUBLISHED,
                    Tender.Status.ACTIVE,
                    Tender.Status.CLOSED,
                    Tender.Status.AWARDED,
                }
                if not (is_public or has_interest):
                    return Response({'detail': 'Document access denied.'}, status=403)
            elif category == 'bid-document':
                if obj.bid.tender.status == Tender.Status.CANCELLED or obj.bid.bidder_id != request.user.pk:
                    return Response({'detail': 'Document access denied.'}, status=403)
            elif category in {'clarification', 'clarification-response'}:
                if obj.bid.tender.status == Tender.Status.CANCELLED or obj.bid.bidder_id != request.user.pk:
                    return Response({'detail': 'Document access denied.'}, status=403)
            else:
                return Response({'detail': 'Document access denied.'}, status=403)

        if is_organisation:
            if category == 'profile-document' and obj.profile_id != profile.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if hasattr(obj, 'organisation') and getattr(obj, 'organisation_id', None) != profile.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if category == 'profile-document' and obj.profile.owner_id != request.user.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if hasattr(obj, 'tender') and getattr(obj.tender, 'organisation_id', None) != profile.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if hasattr(obj, 'bid') and getattr(obj.bid.tender, 'organisation_id', None) != profile.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if category == 'investor-document' and not Bid.objects.filter(
                bidder_id=obj.profile.owner_id,
                tender__organisation=profile,
            ).exists():
                return Response({'detail': 'Document access denied.'}, status=403)
            if isinstance(obj, CorrigendumDocument) and obj.corrigendum.tender.organisation_id != profile.pk:
                return Response({'detail': 'Document access denied.'}, status=403)
            if isinstance(obj, OrganisationProfile) and category != 'profile' and obj.owner_id != request.user.pk:
                return Response({'detail': 'Document access denied.'}, status=403)

        file_field = getattr(obj, file_field_name, None)
        if not file_field:
            return Response({'detail': 'Document unavailable.'}, status=404)
        object_name = str(file_field.name)
        download = parse_boolean(request.query_params.get('download', False))
        inline = parse_boolean(request.query_params.get('inline', False))
        stream = parse_boolean(request.query_params.get('stream', False))
        try:
            if file_field.storage.exists(object_name):
                return FileResponse(file_field.open('rb'), as_attachment=download or not inline)
        except (FileNotFoundError, OSError):
            logger.exception('Could not read the local Organisation private document.')

        if not all((settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY, settings.SUPABASE_STORAGE_BUCKET)):
            return Response({
                'detail': 'Private document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        try:
            signed_url = create_supabase_signed_url(object_name, download=download)
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an Organisation private document.')
            return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
        if signed_url:
            if stream:
                import mimetypes
                from pathlib import PurePath
                from urllib.request import urlopen
                from django.http import HttpResponse
                from django.utils.http import content_disposition_header

                try:
                    with urlopen(signed_url, timeout=20) as storage_response:
                        if storage_response.status < 200 or storage_response.status >= 300:
                            return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
                        content = storage_response.read()
                except (URLError, OSError, TimeoutError, ValueError):
                    logger.exception('Could not stream an Organisation private document.')
                    return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
                content_type, _ = mimetypes.guess_type(object_name)
                filename = PurePath(object_name.replace('\\', '/')).name or 'document'
                http_response = HttpResponse(content, content_type=content_type or 'application/octet-stream')
                http_response['Content-Disposition'] = content_disposition_header(download or not inline, filename)
                http_response['Cache-Control'] = 'private, no-store'
                http_response['X-Content-Type-Options'] = 'nosniff'
                return http_response
            return HttpResponseRedirect(signed_url)
        return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
