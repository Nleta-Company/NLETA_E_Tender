import logging
import mimetypes
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from urllib.error import URLError

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import TruncMonth
from django.http import FileResponse, HttpResponseRedirect
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.reverse import reverse
from rest_framework.response import Response
from rest_framework.views import APIView

from admin_panel.tender_fees import calculate_tender_fee
from organisation.models import (
    Bid,
    BidClarification,
    BidClarificationHistory,
    BidDocument,
    Contract,
    Corrigendum,
    FinancialBid,
    OrganisationNotification,
    ProgressRecord,
    Tender,
    TenderBOQ,
    TenderAward,
    TechnicalEvaluation,
)
from organisation.serializers import (
    BidClarificationSerializer,
    CorrigendumSerializer as OrganisationCorrigendumSerializer,
    TenderBOQSerializer,
)
from organisation.boq import (
    BOQ_UPLOAD_CATEGORY,
    parse_tender_boq_workbook,
    serialize_tender_boq_sheet,
    tender_boq_download_response,
)
from organisation.services import (
    create_supabase_signed_url,
    delete_supabase_private_file,
    generate_unique_bid_reference,
    upload_supabase_private_file,
)
from organisation.views import (
    StorageUploadFailed,
    cancelled_tender_response,
    validate_owned_file,
    validate_profile_document,
    validate_profile_logo,
)
from organisation.tender_documents import (
    TenderDocumentStorageError,
    ensure_issued_tender_document,
    find_uploaded_tender_attachment,
    read_tender_attachment_bytes,
    read_tender_document_version,
    tender_attachment_response,
    tender_document_response,
)
from .models import (
    ApplicationAcknowledgement,
    BidSubmissionVersion,
    InvestorApplicationDraft,
    InvestorApplicationDraftDocument,
    InvestorCompanyProfile,
    InvestorDocument,
    InvestorFinancialBidDraft,
    InvestorSavedTender,
    InvestorTenderRegistration,
)
from .boq import calculate_boq_total, validate_boq_draft
from .permissions import IsInvestorUser
from .serializers import (
    BidDocumentSerializer,
    InvestorDocumentSerializer,
    InvestorDocumentUploadSerializer,
    InvestorProfileSerializer,
    PublicTenderAttachmentSerializer,
    PublicTenderSerializer,
    SavedTenderSerializer,
)
from .services import create_acknowledgement, create_investor_notification


logger = logging.getLogger(__name__)


def get_investor_profile(request):
    profile = InvestorCompanyProfile.objects.filter(owner=request.user).first()
    if profile is None:
        profile = InvestorCompanyProfile.objects.create(
            owner=request.user,
            legal_company_name=request.user.full_name,
            company_email=request.user.email,
        )
    return profile


def get_public_tender_queryset(investor=None):
    queryset = Tender.objects.filter(
        status__in=[
            Tender.Status.PUBLISHED,
            Tender.Status.ACTIVE,
            Tender.Status.CLOSED,
            Tender.Status.AWARDED,
        ],
    ).select_related('organisation', 'award', 'boq').prefetch_related('attachments')
    if investor is not None:
        registration = InvestorTenderRegistration.objects.filter(
            investor=investor,
            tender_id=OuterRef('pk'),
        )
        queryset = queryset.annotate(
            is_registered=Exists(registration.filter(
                payment_status=InvestorTenderRegistration.PaymentStatus.APPROVED,
            )),
            registration_payment_status=Subquery(registration.values('payment_status')[:1]),
            registration_fee_amount=Subquery(registration.values('fee_amount')[:1]),
            has_applied=Exists(Bid.objects.filter(
                bidder=investor,
                tender_id=OuterRef('pk'),
            )),
            has_application_draft=Exists(InvestorApplicationDraft.objects.filter(
                investor=investor,
                tender_id=OuterRef('pk'),
            )),
            is_saved=Exists(InvestorSavedTender.objects.filter(
                investor=investor,
                tender_id=OuterRef('pk'),
            )),
        )
    return queryset


def _tender_boq_payload(tender, request, include_sheet=False):
    boq = getattr(tender, 'boq', None)
    if boq is None:
        return None
    data = dict(TenderBOQSerializer(boq).data)
    data['download_url'] = reverse(
        'investor-tender-boq-download',
        kwargs={'tender_id': tender.pk},
        request=request,
    )
    if include_sheet:
        data['sheet'] = serialize_tender_boq_sheet(tender, boq)
    return data


def _investor_notification_payload(notification):
    url = ''
    if notification.tender_id and notification.corrigendum_id:
        url = f'/investor/tenders/{notification.tender_id}#amendment-{notification.corrigendum_id}'
    elif notification.tender_id:
        url = f'/investor/tenders/{notification.tender_id}'
    return {
        'id': notification.id,
        'title': notification.title,
        'message': notification.message,
        'is_read': notification.is_read,
        'created_at': notification.created_at,
        'tender_id': notification.tender_id,
        'tender_reference': notification.tender.tender_reference if notification.tender_id else '',
        'corrigendum_id': notification.corrigendum_id,
        'url': url,
    }


def _investor_notifications(investor, limit=None):
    queryset = OrganisationNotification.objects.filter(
        recipient=investor,
    ).filter(
        Q(tender__isnull=True) | ~Q(tender__status=Tender.Status.CANCELLED),
    ).select_related('tender').order_by('-created_at')
    if limit is not None:
        queryset = queryset[:limit]
    return [_investor_notification_payload(item) for item in queryset]


PUBLIC_TENDER_CATEGORY_FILTERS = {
    'lift installation': Q(work_category__icontains='lift') & Q(work_category__icontains='installation'),
    'lift amc': Q(work_category__icontains='lift') & (
        Q(work_category__icontains='maintenance') | Q(work_category__icontains='amc')
    ),
    'lift annual maintenance': Q(work_category__icontains='lift') & (
        Q(work_category__icontains='maintenance') | Q(work_category__icontains='amc')
    ),
    'escalator': Q(work_category__icontains='escalator'),
    'escalator installation': Q(work_category__icontains='escalator') & Q(work_category__icontains='installation'),
    'escalator maintenance': Q(work_category__icontains='escalator') & Q(work_category__icontains='maintenance'),
    'modernization': Q(work_category__icontains='modern'),
    'lift modernization': Q(work_category__icontains='modern'),
    'lift modernisation': Q(work_category__icontains='modern'),
    'safety audit': Q(work_category__icontains='safety') | Q(work_category__icontains='audit'),
    'safety inspection / audit': Q(work_category__icontains='safety') | Q(work_category__icontains='audit'),
    'spare parts': Q(work_category__icontains='spare'),
    'lift spare parts': Q(work_category__icontains='spare'),
    'car stacker': Q(work_category__icontains='car') & Q(work_category__icontains='stacker'),
    'scissor lift': Q(work_category__icontains='scissor') & Q(work_category__icontains='lift'),
    'hydraulic lift': Q(work_category__icontains='hydraulic') & Q(work_category__icontains='lift'),
    'moving walk': Q(work_category__icontains='moving walk') | Q(work_category__icontains='travelator'),
    'travelator': Q(work_category__icontains='moving walk') | Q(work_category__icontains='travelator'),
}


def _store_investor_optional_file(upload, prefix):
    if upload is None:
        return ''
    try:
        stored_path = upload_supabase_private_file(upload, prefix)
    except (URLError, OSError, TimeoutError, ValueError) as exc:
        logger.exception('Could not upload Investor file for prefix %s.', prefix)
        raise StorageUploadFailed() from exc
    return stored_path or upload


class InvestorDashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        profile = get_investor_profile(request)
        bids = Bid.objects.filter(
            bidder=request.user,
        ).exclude(
            tender__status=Tender.Status.CANCELLED,
        ).select_related('tender')
        saved = InvestorSavedTender.objects.filter(
            investor=request.user,
        ).exclude(tender__status=Tender.Status.CANCELLED)
        now = timezone.now()
        published = get_public_tender_queryset(investor=request.user)
        open_tenders = published.filter(
            status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
        )
        clarifications = BidClarification.objects.filter(
            bid__bidder=request.user,
            responded_at__isnull=True,
        ).exclude(bid__tender__status=Tender.Status.CANCELLED)
        awards = TenderAward.objects.filter(selected_bid__bidder=request.user)
        unsuccessful = bids.exclude(status='awarded').exclude(status='submitted').exclude(status='technical_pending')
        month_rows = list(
            bids.annotate(month=TruncMonth('submission_time'))
            .values('month')
            .annotate(count=Count('id'))
            .order_by('month')
        )
        status_rows = list(
            bids.values('status').annotate(count=Count('id')).order_by('status')
        )
        category_rows = list(
            bids.values('tender__work_category').annotate(count=Count('id')).order_by('tender__work_category')
        )

        actions = []
        if profile.verification_status not in {'verified'}:
            actions.append({
                'action': 'Complete company verification',
                'link': '/investor/profile',
                'priority': 'high',
            })
        if clarifications.exists():
            actions.append({
                'action': 'Respond to clarification',
                'link': '/investor/clarifications',
                'count': clarifications.count(),
                'priority': 'high',
            })
        incomplete = bids.filter(status__in=['submitted', 'technical_pending'])
        if incomplete.exists():
            actions.append({
                'action': 'Complete application',
                'link': '/investor/applications',
                'count': incomplete.count(),
                'priority': 'medium',
            })

        return Response({
            'profile': InvestorProfileSerializer(profile).data,
            'statistics': {
                'saved_tenders': saved.count(),
                'total_applications': bids.count(),
                'draft_applications': 0,
                'submitted_applications': bids.filter(status__in=['submitted', 'technical_pending', 'qualified', 'disqualified']).count(),
                'active_bids': bids.exclude(status__in=['awarded', 'disqualified']).count(),
                'pending_actions': len(actions),
                'financial_bids_submitted': bids.exclude(status='disqualified').exclude(financial_bid=None).count(),
                'awarded_tenders': awards.count(),
                'unsuccessful_applications': unsuccessful.filter(status='disqualified').count(),
            },
            'charts': {
                'participation_trends': [
                    {'month': row['month'].strftime('%Y-%m') if row['month'] else '', 'count': row['count']}
                    for row in month_rows
                ],
                'status_distribution': [
                    {'status': row['status'], 'count': row['count']}
                    for row in status_rows
                ],
                'category_participation': [
                    {'category': row['tender__work_category'] or 'Other', 'count': row['count']}
                    for row in category_rows
                ],
            },
            'action_required': actions,
            'recommended_tenders': PublicTenderSerializer(
                published.order_by('-publication_date')[:6],
                many=True,
                context={'request': request},
            ).data,
            'tenders': PublicTenderSerializer(
                published.order_by('-publication_date', '-created_at')[:12],
                many=True,
                context={'request': request},
            ).data,
            'upcoming_deadlines': PublicTenderSerializer(
                open_tenders.filter(
                    Q(bid_submission_deadline__isnull=True) | Q(bid_submission_deadline__gte=now),
                ).order_by('bid_submission_deadline')[:8],
                many=True,
                context={'request': request},
            ).data,
            'recent_submissions': list(
                bids.order_by('-submission_time').values(
                    'id', 'bid_reference', 'status', 'submission_time',
                    'tender__tender_reference', 'tender__tender_title',
                )[:8]
            ),
            'notifications': _investor_notifications(request.user, limit=10),
        })


class InvestorProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        profile = get_investor_profile(request)
        return Response(InvestorProfileSerializer(
            profile,
            context={'request': request},
        ).data)

    def patch(self, request):
        profile = get_investor_profile(request)
        serializer = InvestorProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(InvestorProfileSerializer(
            profile,
            context={'request': request},
        ).data)

    put = patch


class InvestorProfileImageView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    @staticmethod
    def _profile_for_request(request):
        is_admin = (
            getattr(request.user, 'role', None) == 'admin'
            or getattr(request.user, 'is_superuser', False)
        )
        if is_admin:
            investor_id = request.query_params.get('investor_id')
            if not investor_id:
                return None, Response({'detail': 'Investor ID is required for Admin access.'}, status=400)
            try:
                investor_id = int(investor_id)
            except (TypeError, ValueError):
                return None, Response({'detail': 'Investor ID must be a number.'}, status=400)
            profile = InvestorCompanyProfile.objects.filter(
                owner_id=investor_id,
                owner__role='investor',
            ).first()
            return profile, None
        if getattr(request.user, 'role', None) == 'organisation':
            investor_id = request.query_params.get('investor_id')
            bid_id = request.query_params.get('bid_id')
            if not investor_id or not bid_id:
                return None, Response({'detail': 'Investor and bid IDs are required for Organisation access.'}, status=400)
            try:
                investor_id = int(investor_id)
                bid_id = int(bid_id)
            except (TypeError, ValueError):
                return None, Response({'detail': 'Investor and bid IDs must be numbers.'}, status=400)
            if not Bid.objects.filter(
                pk=bid_id,
                bidder_id=investor_id,
                tender__organisation__owner=request.user,
            ).exists():
                return None, Response({'detail': 'Profile image access denied.'}, status=404)
            profile = InvestorCompanyProfile.objects.filter(
                owner_id=investor_id,
                owner__role='investor',
            ).first()
            return profile, None
        if getattr(request.user, 'role', None) != 'investor':
            return None, Response({'detail': 'Profile image access denied.'}, status=403)
        return get_investor_profile(request), None

    def get(self, request):
        profile, error_response = self._profile_for_request(request)
        if error_response:
            return error_response
        if profile is None or not profile.profile_image:
            return Response({'url': '', 'is_local': False, 'has_image': False})

        object_path = profile.profile_image.name
        if request.query_params.get('signed') == '1':
            try:
                if profile.profile_image.storage.exists(object_path):
                    return Response({'url': '', 'is_local': True, 'has_image': True})
            except (FileNotFoundError, OSError):
                logger.exception('Could not check the local Investor profile image.')
            if not all((
                settings.SUPABASE_URL,
                settings.SUPABASE_SERVICE_ROLE_KEY,
                settings.SUPABASE_STORAGE_BUCKET,
            )):
                return Response({
                    'detail': 'Private profile image storage is not configured.',
                    'code': 'profile_image_storage_unavailable',
                }, status=503)
            try:
                signed_url = create_supabase_signed_url(object_path)
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not create a signed URL for an Investor profile image.')
                return Response({'detail': 'Profile image is temporarily unavailable.'}, status=502)
            if signed_url:
                return Response({'url': signed_url, 'is_local': False, 'has_image': True})
            return Response({'detail': 'Profile image is temporarily unavailable.'}, status=502)

        try:
            if profile.profile_image.storage.exists(object_path):
                content_type = mimetypes.guess_type(object_path)[0] or 'application/octet-stream'
                return FileResponse(profile.profile_image.open('rb'), content_type=content_type)
        except (FileNotFoundError, OSError):
            logger.exception('Could not read the local Investor profile image.')
        if not all((
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY,
            settings.SUPABASE_STORAGE_BUCKET,
        )):
            return Response({
                'detail': 'Private profile image storage is not configured.',
                'code': 'profile_image_storage_unavailable',
            }, status=503)
        try:
            signed_url = create_supabase_signed_url(object_path)
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an Investor profile image.')
            return Response({'detail': 'Profile image is temporarily unavailable.'}, status=502)
        if signed_url:
            return HttpResponseRedirect(signed_url)
        return Response({'detail': 'Profile image is temporarily unavailable.'}, status=502)

    def post(self, request):
        if getattr(request.user, 'role', None) != 'investor':
            return Response({'detail': 'Only the Investor can update this profile image.'}, status=403)
        profile, error_response = self._profile_for_request(request)
        if error_response:
            return error_response
        if profile is None:
            return Response({'detail': 'Investor company profile not found.'}, status=404)
        uploaded = request.FILES.get('image')
        try:
            validate_profile_logo(uploaded)
        except DRFValidationError as error:
            messages = error.detail.get('logo', error.detail) if isinstance(error.detail, dict) else error.detail
            return Response({'image': messages}, status=400)

        try:
            stored = upload_supabase_private_file(
                uploaded,
                f'investor/{profile.pk}/profile-image',
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not upload an Investor profile image to private Supabase Storage.')
            return Response({'detail': 'Profile image storage upload failed. Please retry.'}, status=502)
        if not stored:
            return Response({
                'detail': 'Upload was not saved: private Supabase image storage is not configured.',
                'code': 'profile_image_storage_unavailable',
            }, status=503)

        previous_path = profile.profile_image.name if profile.profile_image else ''
        try:
            profile.profile_image = stored
            profile.save(update_fields=['profile_image', 'updated_at'])
        except Exception:
            try:
                delete_supabase_private_file(stored)
            except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
                logger.exception('Could not clean up an Investor profile image after its database save failed.')
            raise

        if previous_path and previous_path != stored:
            try:
                delete_supabase_private_file(previous_path)
            except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
                logger.exception('Could not remove the replaced Investor profile image from private storage.')
        return Response(InvestorProfileSerializer(
            profile,
            context={'request': request},
        ).data)


class InvestorDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]
    parser_classes = [MultiPartParser]

    def get(self, request):
        profile = get_investor_profile(request)
        documents = InvestorDocument.objects.filter(profile=profile).select_related(
            'reviewed_by',
            'replaces',
        ).order_by(
            'document_type',
            '-is_current',
            '-uploaded_at',
            '-pk',
        )
        return Response(InvestorDocumentSerializer(
            documents,
            many=True,
            context={'request': request},
        ).data)

    @transaction.atomic
    def post(self, request):
        profile = get_investor_profile(request)
        serializer = InvestorDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = request.FILES.get('file')
        if uploaded is None:
            return Response({'detail': 'Document file is required.'}, status=400)
        filename, file_type = validate_profile_document(uploaded)
        try:
            stored = upload_supabase_private_file(
                uploaded,
                f'investor/{profile.pk}/company-documents',
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not upload an Investor document to private Supabase Storage.')
            return Response({'detail': 'Document storage upload failed. Please retry.'}, status=502)
        if not stored:
            return Response({
                'detail': 'Upload was not saved: private Supabase document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)

        validated_data = cast(dict[str, Any], serializer.validated_data)
        document_type = validated_data['document_type']
        profile = InvestorCompanyProfile.objects.select_for_update().get(pk=profile.pk)
        previous = InvestorDocument.objects.select_for_update().filter(
            profile=profile,
            document_type=document_type,
            is_current=True,
        ).order_by('-uploaded_at', '-pk').first()
        try:
            if previous:
                InvestorDocument.objects.filter(
                    profile=profile,
                    document_type=document_type,
                    is_current=True,
                ).update(is_current=False)
            document = InvestorDocument.objects.create(
                profile=profile,
                document_type=document_type,
                title=validated_data['title'],
                file=stored,
                original_filename=filename,
                file_type=file_type,
                file_size=uploaded.size,
                expiry_date=validated_data.get('expiry_date'),
                status=InvestorDocument.Status.PENDING,
                remarks='',
                reviewed_by=None,
                reviewed_at=None,
                is_current=True,
                replaces=previous,
            )
            required_types = {
                item['document_type']
                for item in profile.required_documents_status()
            }
            if document_type in required_types and (
                profile.verification_status != InvestorCompanyProfile.VerificationStatus.NOT_SUBMITTED
                or (
                    profile.profile_details_complete()
                    and not profile.missing_documents()
                )
            ):
                profile.verification_status = InvestorCompanyProfile.VerificationStatus.PENDING
                profile.verification_remarks = ''
                profile.save(update_fields=['verification_status', 'verification_remarks', 'updated_at'])
        except Exception:
            try:
                delete_supabase_private_file(stored)
            except (URLError, OSError, TimeoutError, ValueError, RuntimeError):
                logger.exception('Could not clean up an Investor document after its database save failed.')
            raise

        return Response(InvestorDocumentSerializer(
            document,
            context={'request': request},
        ).data, status=status.HTTP_201_CREATED)


class InvestorPrivateDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, document_id):
        is_admin = (
            getattr(request.user, 'role', None) == 'admin'
            or getattr(request.user, 'is_superuser', False)
        )
        documents = InvestorDocument.objects.select_related('profile')
        if not is_admin:
            if getattr(request.user, 'role', None) != 'investor':
                return Response({'detail': 'Document access denied.'}, status=403)
            documents = documents.filter(profile__owner=request.user)
        document = documents.filter(pk=document_id).first()
        if document is None:
            return Response({'detail': 'Document not found.'}, status=404)
        if not document.file:
            return Response({'detail': 'Document unavailable.'}, status=404)

        object_path = document.file.name
        download = request.GET.get('download') == '1'
        inline = request.GET.get('inline') == '1'
        if request.GET.get('signed') == '1':
            try:
                if document.file.storage.exists(object_path):
                    return Response({'is_local': True})
            except (FileNotFoundError, OSError):
                logger.exception('Could not check the local Investor private document.')
            if not all((
                settings.SUPABASE_URL,
                settings.SUPABASE_SERVICE_ROLE_KEY,
                settings.SUPABASE_STORAGE_BUCKET,
            )):
                return Response({
                    'detail': 'Private document storage is not configured.',
                    'code': 'document_storage_unavailable',
                }, status=503)
            try:
                signed_url = create_supabase_signed_url(object_path, download=download)
            except (URLError, OSError, TimeoutError, ValueError):
                logger.exception('Could not create a signed URL for an Investor private document.')
                return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
            if signed_url:
                return Response({'url': signed_url, 'is_local': False})
            return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)

        try:
            if document.file.storage.exists(object_path):
                return FileResponse(
                    document.file.open('rb'),
                    as_attachment=download or not inline,
                )
        except (FileNotFoundError, OSError):
            logger.exception('Could not read the local Investor private document.')

        if not all((
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY,
            settings.SUPABASE_STORAGE_BUCKET,
        )):
            return Response({
                'detail': 'Private document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        try:
            signed_url = create_supabase_signed_url(object_path, download=download)
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an Investor private document.')
            return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)
        if signed_url:
            return HttpResponseRedirect(signed_url)
        return Response({'detail': 'Document preview is temporarily unavailable.'}, status=502)


class PublishedTenderListView(generics.ListAPIView):
    serializer_class = PublicTenderSerializer
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get_queryset(self):
        queryset = get_public_tender_queryset(investor=self.request.user)
        search = self.request.query_params.get('search')
        category = self.request.query_params.get('category')
        location = self.request.query_params.get('location')
        if search:
            queryset = queryset.filter(
                Q(tender_reference__icontains=search) |
                Q(tender_title__icontains=search) |
                Q(organisation__organisation_name__icontains=search)
            )
        if category:
            category_filter = PUBLIC_TENDER_CATEGORY_FILTERS.get(category.strip().casefold())
            queryset = queryset.filter(category_filter if category_filter is not None else Q(work_category__icontains=category))
        if location:
            queryset = queryset.filter(
                Q(project_location__icontains=location) |
                Q(site_address__icontains=location)
            )
        return queryset.order_by('-publication_date', '-created_at')


class PublicTenderPagination(PageNumberPagination):
    page_size = 25


class PublicTenderListView(generics.ListAPIView):
    serializer_class = PublicTenderSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = PublicTenderPagination

    def get_queryset(self):
        queryset = get_public_tender_queryset()
        tender_type = self.request.query_params.get('tender_type', '').strip()
        if tender_type:
            queryset = queryset.filter(tender_type__icontains=tender_type)
        location = self.request.query_params.get('location', '').strip()
        if location:
            queryset = queryset.filter(
                Q(organisation__district__icontains=location)
                | Q(project_location__icontains=location)
                | Q(organisation__state__icontains=location)
            )
        now = timezone.now()
        status_filter = self.request.query_params.get('status', '').strip().casefold()
        if status_filter == 'open':
            queryset = queryset.filter(
                status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
            ).filter(
                Q(bid_submission_deadline__isnull=True)
                | Q(bid_submission_deadline__gte=now)
            ).filter(
                Q(bid_submission_start__isnull=True)
                | Q(bid_submission_start__lte=now)
            ).filter(
                Q(award__isnull=True)
                | ~Q(award__status=TenderAward.Status.AWARD_APPROVED)
            )
        elif status_filter == 'upcoming':
            queryset = queryset.filter(
                status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
                bid_submission_start__gt=now,
            ).filter(
                Q(bid_submission_deadline__isnull=True)
                | Q(bid_submission_deadline__gte=now)
            ).filter(
                Q(award__isnull=True)
                | ~Q(award__status=TenderAward.Status.AWARD_APPROVED)
            )
        elif status_filter == 'closed':
            queryset = queryset.filter(
                Q(status__in=[Tender.Status.CLOSED, Tender.Status.AWARDED])
                | Q(bid_submission_deadline__lt=now)
            ).filter(
                Q(award__isnull=True)
                | ~Q(award__status=TenderAward.Status.AWARD_APPROVED)
            )
        elif status_filter == 'awarded':
            queryset = queryset.filter(award__status=TenderAward.Status.AWARD_APPROVED)
        category = self.request.query_params.get('category', '').strip().casefold()
        if category:
            category_filter = PUBLIC_TENDER_CATEGORY_FILTERS.get(category)
            if category_filter is None:
                return queryset.none()
            queryset = queryset.filter(category_filter)

        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(tender_reference__icontains=search)
                | Q(tender_title__icontains=search)
                | Q(organisation__organisation_name__icontains=search)
                | Q(work_category__icontains=search)
            )
        return queryset.order_by('-publication_date', '-created_at')


class PublicTenderBOQDownloadView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset().filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        boq = getattr(tender, 'boq', None)
        if boq is None:
            return Response({'detail': 'The BOQ is not available for this tender.'}, status=404)
        return tender_boq_download_response(tender, boq)


class PublicTenderDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset().filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        return Response({
            'tender': PublicTenderSerializer(
                tender,
                context={'request': request, 'include_boq_sheet': True},
            ).data,
            'equipment': list(tender.equipment.values()),
            'attachments': PublicTenderAttachmentSerializer(
                tender.attachments.order_by('id'),
                many=True,
                context={'request': request},
            ).data,
        })


class PublishedTenderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        saved = InvestorSavedTender.objects.filter(investor=request.user, tender=tender).exists()
        existing_bid = Bid.objects.filter(tender=tender, bidder=request.user).first()
        award = getattr(tender, 'award', None)
        result = None
        if award and award.status == TenderAward.Status.AWARD_APPROVED:
            result = {
                'award_date': award.award_date,
                'your_outcome': (
                    'awarded'
                    if existing_bid and award.selected_bid_id == existing_bid.id
                    else 'not_selected' if existing_bid else 'no_application'
                ),
            }
        return Response({
            'tender': PublicTenderSerializer(tender, context={'request': request}).data,
            'equipment': list(tender.equipment.values()),
            'attachments': PublicTenderAttachmentSerializer(
                tender.attachments.order_by('id'),
                many=True,
                context={'request': request},
            ).data,
            'boq': _tender_boq_payload(tender, request, include_sheet=True),
            'corrigenda': OrganisationCorrigendumSerializer(
                tender.corrigenda.filter(status=Corrigendum.Status.PUBLISHED).select_related(
                    'tender',
                    'created_by',
                    'replaces_attachment',
                ).prefetch_related('supporting_documents').order_by('-amendment_number'),
                many=True,
                context={'request': request},
            ).data,
            'is_saved': saved,
            'application': {
                'id': existing_bid.id,
                'bid_reference': existing_bid.bid_reference,
                'status': existing_bid.status,
            } if existing_bid else None,
            'result': result,
        })


class InvestorTenderBOQView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get_tender_and_boq(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return None, None
        return tender, getattr(tender, 'boq', None)

    def get(self, request, tender_id):
        tender, boq = self.get_tender_and_boq(request, tender_id)
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        if boq is None:
            return Response({'detail': 'The final BOQ is not available for this tender.'}, status=404)
        return Response(_tender_boq_payload(tender, request, include_sheet=True))


class InvestorTenderBOQDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        boq = getattr(tender, 'boq', None)
        if boq is None:
            return Response({'detail': 'The final BOQ is not available for this tender.'}, status=404)
        return tender_boq_download_response(tender, boq)


class InvestorTenderDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender document is not available.'}, status=404)
        download = request.query_params.get('download') == '1'
        attachment_id = request.query_params.get('attachment_id')
        doc_type = (request.query_params.get('doc') or '').strip().lower()
        source = (request.query_params.get('source') or '').strip().lower()
        if attachment_id:
            attachment = find_uploaded_tender_attachment(tender, attachment_id=attachment_id)
            if attachment is None:
                return Response({'detail': 'Tender document is not available.'}, status=404)
            try:
                file_bytes = read_tender_attachment_bytes(attachment, download=download)
            except (TenderDocumentStorageError, URLError, OSError, TimeoutError, ValueError):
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
                except (TenderDocumentStorageError, URLError, OSError, TimeoutError, ValueError):
                    return Response(
                        {'detail': 'The uploaded tender document is temporarily unavailable.'},
                        status=502,
                    )
                return tender_attachment_response(file_bytes, tender, uploaded_attachment, download=download)
            if doc_type:
                return Response({'detail': 'Tender document is not available.'}, status=404)

        version = ensure_issued_tender_document(tender, actor=request.user)
        try:
            pdf_bytes = read_tender_document_version(version, download=download)
        except (URLError, OSError, TimeoutError, ValueError):
            return Response(
                {'detail': 'The published tender document is temporarily unavailable.'},
                status=502,
            )
        return tender_document_response(
            pdf_bytes,
            tender,
            version_number=version.version_number,
            download=download,
        )


class SavedTenderListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        saved = InvestorSavedTender.objects.filter(investor=request.user).select_related(
            'tender', 'tender__organisation', 'tender__boq', 'tender__award',
        ).prefetch_related('tender__attachments').exclude(
            tender__status=Tender.Status.CANCELLED,
        ).order_by('-created_at')
        return Response(SavedTenderSerializer(saved, many=True, context={'request': request}).data)


class SavedTenderActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def post(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        saved, created = InvestorSavedTender.objects.get_or_create(
            investor=request.user,
            tender=tender,
        )
        if not created:
            return Response({'detail': 'Tender is already saved.'}, status=409)
        return Response(SavedTenderSerializer(saved, context={'request': request}).data, status=201)

    def delete(self, request, tender_id):
        deleted, _ = InvestorSavedTender.objects.filter(
            investor=request.user,
            tender_id=tender_id,
        ).delete()
        if not deleted:
            return Response({'detail': 'Saved tender not found.'}, status=404)
        return Response({'detail': 'Saved tender removed.'})


class InvestorTenderRegistrationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    @transaction.atomic
    def post(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        opening_time = tender.bid_submission_start
        if opening_time is None:
            return Response({
                'detail': 'Registration is unavailable because the tender opening time has not been set.',
            }, status=400)
        if timezone.now() >= opening_time:
            return Response({'detail': 'Registration is available only before the tender opens.'}, status=400)

        registration = InvestorTenderRegistration.objects.select_for_update().filter(
            investor=request.user,
            tender=tender,
        ).first()
        fee_assigned = bool(registration and registration.fee_amount is not None)
        if not fee_assigned:
            try:
                fee_amount = calculate_tender_fee(tender.estimated_value)
            except ValueError as error:
                return Response({'detail': f'Could not calculate the registration fee: {error}'}, status=400)

        created = registration is None
        if created:
            registration = InvestorTenderRegistration.objects.create(
                investor=request.user,
                tender=tender,
                fee_amount=fee_amount,
            )
        elif not fee_assigned and not registration.payment_submitted_at:
            registration.fee_amount = fee_amount
            registration.save(update_fields=['fee_amount', 'payment_updated_at'])

        if created:
            create_investor_notification(
                tender.organisation,
                request.user,
                'Tender registration request received',
                (
                    f'Your request to register for {tender.tender_reference} is recorded. '
                    f'The registration fee is ₹{registration.fee_amount}. Pay it and wait for Admin verification '
                    'to complete registration.'
                ),
                tender=tender,
            )
        elif not fee_assigned and registration.fee_amount is not None:
            create_investor_notification(
                tender.organisation,
                request.user,
                'Tender registration fee calculated',
                (
                    f'The registration fee for {tender.tender_reference} is ₹{registration.fee_amount}. '
                    'Pay it and wait for Admin verification to complete registration.'
                ),
                tender=tender,
            )
        return Response({
            'registered': registration.payment_status == InvestorTenderRegistration.PaymentStatus.APPROVED,
            'registration_requested': True,
            'registration_id': registration.pk,
            'registered_at': registration.registered_at,
            'opening_time': opening_time,
            'payment_status': registration.payment_status,
            'fee_assigned': registration.fee_amount is not None,
            'fee_amount': str(registration.fee_amount) if registration.fee_amount is not None else None,
        }, status=201 if created else 200)


class InvestorRegistrationPaymentListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        registrations = InvestorTenderRegistration.objects.select_related(
            'tender',
            'tender__organisation',
            'tender__award',
            'tender__boq',
        ).prefetch_related(
            'tender__attachments',
        ).annotate(
            has_applied=Exists(Bid.objects.filter(
                bidder=request.user,
                tender_id=OuterRef('tender_id'),
            )),
            has_application_draft=Exists(InvestorApplicationDraft.objects.filter(
                investor=request.user,
                tender_id=OuterRef('tender_id'),
            )),
        ).filter(
            investor=request.user,
        ).order_by('-registered_at')
        tender_serializer = PublicTenderSerializer()
        return Response([
            {
                'registration_id': registration.pk,
                'tender_id': registration.tender_id,
                'tender_reference': registration.tender.tender_reference,
                'tender_title': registration.tender.tender_title,
                'organisation_name': registration.tender.organisation.organisation_name,
                'phase': (
                    'cancelled'
                    if registration.tender.status == Tender.Status.CANCELLED
                    else tender_serializer.get_phase(registration.tender)
                ),
                'opening_time': registration.tender.bid_submission_start,
                'deadline': registration.tender.bid_submission_deadline,
                'fee_amount': (
                    str(registration.fee_amount)
                    if registration.fee_amount is not None
                    else None
                ),
                'payment_status': registration.payment_status,
                'payment_remarks': registration.payment_remarks,
                'payment_submitted_at': registration.payment_submitted_at,
                'has_applied': registration.has_applied,
                'has_application_draft': registration.has_application_draft,
                'boq': _tender_boq_payload(registration.tender, request),
                'attachments': PublicTenderAttachmentSerializer(
                    sorted(registration.tender.attachments.all(), key=lambda item: item.pk),
                    many=True,
                    context={'request': request},
                ).data,
            }
            for registration in registrations
        ])


class InvestorTenderRegistrationPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, tender_id):
        registration = InvestorTenderRegistration.objects.select_related(
            'tender',
        ).filter(investor=request.user, tender_id=tender_id).first()
        if registration is None:
            return Response({'detail': 'You have not registered for this tender.'}, status=404)

        from admin_panel.models import TenderPaymentConfiguration
        configuration = TenderPaymentConfiguration.objects.first()
        if configuration is None:
            config_payload = {
                'enabled_methods': [],
                'upi_id': '',
                'bank_name': '',
                'bank_branch': '',
                'bank_account_number': '',
                'bank_ifsc': '',
                'bank_micr': '',
            }
        else:
            config_payload = {
                'enabled_methods': configuration.enabled_methods,
                'upi_id': configuration.upi_id,
                'bank_name': configuration.bank_name,
                'bank_branch': configuration.bank_branch,
                'bank_account_number': configuration.bank_account_number,
                'bank_ifsc': configuration.bank_ifsc,
                'bank_micr': configuration.bank_micr,
                'upi_qr_url': '',
            }
            if configuration.upi_qr_storage_path:
                try:
                    config_payload['upi_qr_url'] = create_supabase_signed_url(
                        configuration.upi_qr_storage_path,
                        expires_seconds=300,
                    ) or ''
                except (URLError, OSError, TimeoutError, ValueError):
                    logger.exception('Could not generate signed URL for tender registration payment UPI QR.')
        return Response({
            'registration_id': registration.pk,
            'tender': {
                'id': registration.tender_id,
                'tender_reference': registration.tender.tender_reference,
                'tender_title': registration.tender.tender_title,
                'opening_time': registration.tender.bid_submission_start,
            },
            'fee_amount': str(registration.fee_amount) if registration.fee_amount is not None else None,
            'fee_assigned': registration.fee_amount is not None,
            'payment_status': registration.payment_status,
            'payment': {
                'payment_method': registration.payment_method,
                'utr_reference': registration.utr_reference,
                'payment_date': registration.payment_date,
                'paid_amount': str(registration.paid_amount) if registration.paid_amount is not None else None,
                'remarks': registration.payment_remarks,
                'submitted_at': registration.payment_submitted_at,
                'has_screenshot': bool(registration.payment_screenshot),
                'has_receipt': bool(registration.receipt),
            },
            'payment_configuration': config_payload,
        })

    @transaction.atomic
    def post(self, request, tender_id):
        registration = InvestorTenderRegistration.objects.select_for_update().select_related(
            'tender',
        ).filter(investor=request.user, tender_id=tender_id).first()
        if registration is None:
            return Response({'detail': 'You have not registered for this tender.'}, status=404)
        if registration.fee_amount is None:
            return Response({'detail': 'Payment is unavailable because the registration fee could not be calculated.'}, status=409)
        if registration.payment_status in {
            InvestorTenderRegistration.PaymentStatus.APPROVED,
            InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING,
        }:
            return Response({'detail': 'This registration payment is already submitted or approved.'}, status=409)

        payment_method = str(request.data.get('payment_method', '')).strip()
        utr_reference = str(request.data.get('utr_reference', '')).strip()
        payment_date = str(request.data.get('payment_date', '')).strip()
        paid_amount_value = str(request.data.get('paid_amount', '')).strip()
        screenshot = request.FILES.get('payment_screenshot')

        if not payment_method or not utr_reference or not payment_date or not paid_amount_value or screenshot is None:
            return Response({
                'detail': 'Enter the payment method, transaction reference, payment date, amount and payment screenshot.',
            }, status=400)
        try:
            paid_amount = Decimal(paid_amount_value)
            parsed_payment_date = date.fromisoformat(payment_date)
        except (InvalidOperation, ValueError, TypeError):
            return Response({'detail': 'Enter a valid payment date and amount.'}, status=400)
        if paid_amount != registration.fee_amount:
            return Response({
                'detail': f'The payment amount must match the registration fee of ₹{registration.fee_amount}.',
            }, status=400)
        from admin_panel.models import TenderPaymentConfiguration
        configuration = TenderPaymentConfiguration.objects.first()
        if configuration is None or payment_method not in configuration.enabled_methods:
            return Response({'detail': 'Select a payment method currently enabled by Admin.'}, status=400)
        try:
            validate_owned_file(screenshot)
        except DRFValidationError:
            raise

        try:
            stored_path = upload_supabase_private_file(
                screenshot,
                f'investor/registration-payments/{registration.pk}/screenshots',
            )
            if stored_path:
                registration.payment_screenshot = stored_path
            else:
                registration.payment_screenshot.save(
                    screenshot.name,
                    screenshot,
                    save=False,
                )
        except (OSError, URLError):
            return Response({
                'detail': 'The payment screenshot could not be stored. Please try again.',
            }, status=502)

        receipt = request.FILES.get('receipt')
        if receipt is not None:
            try:
                validate_owned_file(receipt)
                stored_receipt = upload_supabase_private_file(
                    receipt,
                    f'investor/registration-payments/{registration.pk}/receipts',
                )
                if stored_receipt:
                    registration.receipt = stored_receipt
                else:
                    registration.receipt.save(receipt.name, receipt, save=False)
            except (DRFValidationError, OSError, URLError):
                return Response({'detail': 'The optional receipt could not be stored. Please try again.'}, status=502)

        registration.payment_method = payment_method
        registration.utr_reference = utr_reference
        registration.payment_date = parsed_payment_date
        registration.paid_amount = paid_amount
        registration.payment_remarks = str(request.data.get('remarks', '')).strip()
        registration.payment_status = InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING
        registration.payment_submitted_at = timezone.now()
        registration.payment_updated_at = timezone.now()
        registration.save()

        create_investor_notification(
            registration.tender.organisation,
            registration.investor,
            'Registration payment submitted',
            (
                f'Payment proof for tender {registration.tender.tender_reference} '
                'was submitted and is awaiting Admin verification.'
            ),
            tender=registration.tender,
        )
        return Response({
            'detail': 'Registration payment proof submitted. It is awaiting Admin verification.',
            'payment_status': registration.payment_status,
        }, status=202)


class InvestorTenderRegistrationPaymentFileView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, registration_id):
        registration = InvestorTenderRegistration.objects.select_related('tender').filter(
            pk=registration_id,
            investor=request.user,
        ).first()
        if registration is None:
            return Response({'detail': 'Payment record not found.'}, status=404)
        field_name = str(request.query_params.get('field', 'payment_screenshot'))
        if field_name not in {'payment_screenshot', 'receipt'}:
            return Response({'detail': 'Invalid payment file.'}, status=400)
        stored_file = getattr(registration, field_name)
        if not stored_file:
            return Response({'detail': 'Payment file not uploaded.'}, status=404)
        download = request.query_params.get('download') == '1'
        try:
            if stored_file.storage.exists(str(stored_file)):
                return FileResponse(stored_file.open('rb'), as_attachment=download)
        except (FileNotFoundError, OSError):
            logger.exception('Could not read local Investor registration payment file.')
        if not all((
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY,
            settings.SUPABASE_STORAGE_BUCKET,
        )):
            return Response({
                'detail': 'Private payment file storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        try:
            signed_url = create_supabase_signed_url(
                str(stored_file),
                expires_seconds=300,
                download=download,
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an Investor registration payment file.')
            return Response({'detail': 'Payment file is temporarily unavailable.'}, status=502)
        if signed_url:
            return HttpResponseRedirect(signed_url)
        return Response({'detail': 'Payment file is temporarily unavailable.'}, status=502)

class ApplicationListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        bids = Bid.objects.filter(bidder=request.user).select_related(
            'tender', 'tender__organisation',
            'tender__boq',
        ).prefetch_related(
            'tender__attachments',
            'documents',
        ).exclude(tender__status=Tender.Status.CANCELLED).order_by('-submission_time')
        return Response([
            {
                'id': bid.id,
                'bid_reference': bid.bid_reference,
                'tender_id': bid.tender_id,
                'tender_reference': bid.tender.tender_reference,
                'tender_title': bid.tender.tender_title,
                'organisation_name': bid.tender.organisation.organisation_name,
                'registration_deadline': bid.tender.bid_submission_start,
                'deadline': bid.tender.bid_submission_deadline,
                'boq': _tender_boq_payload(bid.tender, request),
                'attachments': PublicTenderAttachmentSerializer(
                    sorted(bid.tender.attachments.all(), key=lambda item: item.pk),
                    many=True,
                    context={'request': request},
                ).data,
                'documents': [
                    {
                        'id': document.pk,
                        'title': document.title,
                        'category': document.category,
                    }
                    for document in bid.documents.order_by('-uploaded_at')
                ],
                'status': bid.status,
                'submission_time': bid.submission_time,
            }
            for bid in bids
        ])


APPLICATION_REQUIREMENT_FIELDS = (
    'minimum_experience',
    'similar_work_experience',
    'required_licences',
    'required_certifications',
    'financial_eligibility',
    'other_eligibility',
)
ADDITIONAL_DOCUMENT_CATEGORY = 'additional_document'


def _application_draft_response(draft):
    return {
        'data': draft.data if draft else {},
        'documents': [
            {
                'id': document.id,
                'title': document.title,
                'category': document.category,
                'filename': document.original_filename or document.title,
                'is_additional': document.is_additional,
            }
            for document in draft.documents.order_by('category')
        ] if draft else [],
        'updated_at': draft.updated_at if draft else None,
    }


def _open_application_tender(request, tender_id):
    tender = Tender.objects.filter(
        pk=tender_id,
        status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
    ).first()
    if tender is None:
        return None, Response({'detail': 'Tender is not open for applications.'}, status=404)
    now = timezone.now()
    if tender.bid_submission_start and now < tender.bid_submission_start:
        return None, Response({'detail': 'Applications have not opened yet.'}, status=400)
    if tender.bid_submission_deadline and now >= tender.bid_submission_deadline:
        return None, Response({'detail': 'The application deadline has passed.'}, status=400)
    registration = InvestorTenderRegistration.objects.filter(
        investor=request.user,
        tender=tender,
        payment_status=InvestorTenderRegistration.PaymentStatus.APPROVED,
    ).first()
    if registration is None:
        return None, Response({
            'detail': 'Tender registration payment must be approved before applying.',
            'payment_status': (
                InvestorTenderRegistration.objects.filter(
                    investor=request.user,
                    tender=tender,
                ).values_list('payment_status', flat=True).first()
                or 'not_registered'
            ),
        }, status=403)
    if Bid.objects.filter(tender=tender, bidder=request.user).exists():
        return None, Response({'detail': 'A bid application already exists for this tender.'}, status=409)
    return tender, None


class InvestorApplicationDraftView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, tender_id):
        tender = get_public_tender_queryset(investor=request.user).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found or not currently published.'}, status=404)
        draft = InvestorApplicationDraft.objects.filter(
            investor=request.user,
            tender=tender,
        ).first()
        return Response(_application_draft_response(draft))

    @transaction.atomic
    def patch(self, request, tender_id):
        tender, error = _open_application_tender(request, tender_id)
        if error:
            return error
        if tender is None:
            return Response({'detail': 'Tender is not open for applications.'}, status=404)
        data = request.data.get('data')
        if not isinstance(data, dict):
            return Response({'detail': 'Application draft data must be an object.'}, status=400)

        existing_draft = InvestorApplicationDraft.objects.select_for_update().filter(
            investor=request.user,
            tender=tender,
        ).first()
        existing_data = existing_draft.data if existing_draft else {}
        valid_requirement_fields = {
            field_name
            for field_name in APPLICATION_REQUIREMENT_FIELDS
            if getattr(tender, field_name)
        }
        declarations = data.get('declarations', {})
        if set(data) - {'declarations', 'terms_accepted', 'boq', 'boq_submission_method'}:
            return Response({'detail': 'Application draft contains unsupported fields.'}, status=400)
        if not isinstance(declarations, dict) or any(
            field_name not in valid_requirement_fields or type(value) is not bool
            for field_name, value in declarations.items()
        ):
            return Response({'detail': 'Application declarations are invalid.'}, status=400)
        if 'terms_accepted' in data and type(data['terms_accepted']) is not bool:
            return Response({'detail': 'Terms acceptance must be a boolean value.'}, status=400)
        template = TenderBOQ.objects.filter(tender=tender).first()
        boq_data = data.get('boq', existing_data.get('boq'))
        if 'boq' in data:
            if template is None:
                return Response({'detail': 'The published BOQ is not available for this tender.'}, status=409)
            boq_data = validate_boq_draft(template, data['boq'])
        submission_method = data.get(
            'boq_submission_method',
            existing_data.get('boq_submission_method', 'portal'),
        )
        if not isinstance(submission_method, str) or submission_method not in {'portal', 'upload'}:
            return Response({'detail': 'Choose an available BOQ submission method.'}, status=400)
        saved_data = {
            'declarations': declarations,
            'terms_accepted': data.get('terms_accepted', False),
        }
        if 'boq_submission_method' in data or boq_data is not None:
            saved_data['boq_submission_method'] = submission_method
        if boq_data is not None:
            saved_data['boq'] = boq_data
        if (
            submission_method == 'upload'
            and 'boq' in data
            and existing_data.get('boq') is not None
            and saved_data.get('boq') != existing_data['boq']
        ):
            return Response({
                'detail': 'The uploaded BOQ contents are locked to that workbook. Upload a replacement workbook to change them.'
            }, status=409)
        draft, _created = InvestorApplicationDraft.objects.update_or_create(
            investor=request.user,
            tender=tender,
            defaults={'data': saved_data},
        )
        return Response(_application_draft_response(draft))


class InvestorApplicationDraftDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, tender_id):
        tender, error = _open_application_tender(request, tender_id)
        if error:
            return error
        if tender is None:
            return Response({'detail': 'Tender is not open for applications.'}, status=404)
        required_documents = [
            str(item).strip()
            for item in (tender.required_documents or [])
            if str(item).strip()
        ]
        category = str(request.data.get('category', '')).strip()
        is_boq_upload = category == BOQ_UPLOAD_CATEGORY
        is_additional = category == ADDITIONAL_DOCUMENT_CATEGORY
        standard_bid_categories = {
            'Technical Proposal / Bid Document',
            'Eligibility & Experience Proof',
        }
        if (
            category not in required_documents
            and category not in standard_bid_categories
            and not is_boq_upload
            and not is_additional
        ):
            return Response({'detail': 'Choose a document required by this tender.'}, status=400)
        uploaded = request.FILES.get('file')
        if not uploaded:
            return Response({'detail': 'Select a document to upload.'}, status=400)
        try:
            validate_owned_file(uploaded)
        except DRFValidationError as error:
            return Response({'detail': error.detail}, status=400)
        normalized_boq = None
        if is_boq_upload:
            filename_lower = str(uploaded.name or '').lower()
            if not filename_lower.endswith(('.pdf', '.xls', '.xlsx', '.doc', '.docx', '.csv')):
                return Response({
                    'detail': 'Upload the completed BOQ as PDF, Excel (.xls/.xlsx), Word or CSV.',
                }, status=400)
            template = TenderBOQ.objects.filter(tender=tender).first()
            uploaded_tender_boq = find_uploaded_tender_attachment(tender, doc_type='boq')
            if template is None and uploaded_tender_boq is None:
                return Response({'detail': 'The published BOQ is not available for this tender.'}, status=409)
            if template is not None and template.generated_workbook and filename_lower.endswith('.xlsx'):
                if uploaded_tender_boq is None:
                    uploaded_boq = parse_tender_boq_workbook(uploaded, tender, template)
                    normalized_boq = validate_boq_draft(template, uploaded_boq)
                else:
                    try:
                        uploaded_boq = parse_tender_boq_workbook(uploaded, tender, template)
                        normalized_boq = validate_boq_draft(template, uploaded_boq)
                    except DRFValidationError:
                        normalized_boq = None
        try:
            stored = upload_supabase_private_file(
                uploaded,
                f'investor/{request.user.pk}/application-drafts/{tender.pk}'
                + ('/financial-boq' if is_boq_upload else '/additional-documents' if is_additional else ''),
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not upload an Investor application draft document to private storage.')
            return Response({'detail': 'Document storage upload failed. Please retry.'}, status=502)
        if not stored:
            return Response({
                'detail': 'Upload was not saved: private document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)

        draft, _created = InvestorApplicationDraft.objects.get_or_create(
            investor=request.user,
            tender=tender,
        )
        original_filename = str(uploaded.name or category).replace('\\', '/').rsplit('/', 1)[-1][:255]
        document_values = {
            'title': str(request.data.get('title') or category)[:200],
            'original_filename': original_filename,
            'file': stored,
            'is_additional': is_additional,
        }
        if is_additional:
            document = InvestorApplicationDraftDocument.objects.create(
                draft=draft,
                category=category,
                **document_values,
            )
            created = True
        else:
            document, created = InvestorApplicationDraftDocument.objects.get_or_create(
                draft=draft,
                category=category,
                defaults=document_values,
            )
        if not created:
            previous_path = document.file.name
            document.title = str(request.data.get('title') or category)[:200]
            document.original_filename = original_filename
            document.file = stored
            document.uploaded_at = timezone.now()
            document.save(update_fields=['title', 'original_filename', 'file', 'uploaded_at'])
            try:
                delete_supabase_private_file(previous_path)
            except (URLError, OSError, TimeoutError, RuntimeError):
                logger.exception('Could not remove the replaced Investor application draft document.')
        if is_boq_upload:
            next_data = {
                **draft.data,
                'boq_submission_method': 'upload',
            }
            if normalized_boq is not None:
                next_data['boq'] = normalized_boq
            else:
                next_data.pop('boq', None)
            draft.data = next_data
            draft.save(update_fields=['data', 'updated_at'])
        return Response({
            'id': document.id,
            'title': document.title,
            'category': document.category,
            'filename': document.original_filename or document.title,
            'is_additional': document.is_additional,
            **({'boq': normalized_boq} if normalized_boq is not None else {}),
        }, status=201)

    def delete(self, request, tender_id, document_id):
        draft = InvestorApplicationDraft.objects.filter(
            investor=request.user,
            tender_id=tender_id,
        ).first()
        if draft is None:
            return Response({'detail': 'Application draft not found.'}, status=404)
        document = draft.documents.filter(pk=document_id).first()
        if document is None:
            return Response({'detail': 'Draft document not found.'}, status=404)
        try:
            delete_supabase_private_file(document.file.name)
        except (URLError, OSError, TimeoutError, RuntimeError):
            logger.exception('Could not remove an Investor application draft document from private storage.')
            return Response({'detail': 'Document storage could not remove this file. Please retry.'}, status=502)
        document.delete()
        return Response(status=204)


class ApplyTenderView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    @transaction.atomic
    def post(self, request, tender_id):
        profile = get_investor_profile(request)
        missing_company_information = profile.missing_company_information()
        missing_documents = profile.missing_document_uploads()
        if missing_company_information or missing_documents:
            return Response({
                'detail': 'Complete the required company information and upload all required company documents before applying.',
                'missing_company_information': missing_company_information,
                'missing_documents': missing_documents,
            }, status=403)
        tender = Tender.objects.select_for_update().filter(
            pk=tender_id,
            status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
        ).first()
        if tender is None:
            return Response({'detail': 'Tender is not open for applications.'}, status=404)
        now = timezone.now()
        if tender.bid_submission_start and now < tender.bid_submission_start:
            return Response({'detail': 'Applications have not opened yet.'}, status=400)
        if tender.bid_submission_deadline and now >= tender.bid_submission_deadline:
            return Response({'detail': 'The application deadline has passed.'}, status=400)
        registration = InvestorTenderRegistration.objects.filter(
            investor=request.user,
            tender=tender,
            payment_status=InvestorTenderRegistration.PaymentStatus.APPROVED,
        ).first()
        if registration is None:
            return Response({
                'detail': 'Tender registration payment must be approved before applying.',
                'payment_status': (
                    InvestorTenderRegistration.objects.filter(
                        investor=request.user,
                        tender=tender,
                    ).values_list('payment_status', flat=True).first()
                    or 'not_registered'
                ),
            }, status=403)
        existing = Bid.objects.filter(tender=tender, bidder=request.user).first()
        if existing:
            return Response({'detail': 'A bid application already exists for this tender.', 'bid_id': existing.id}, status=409)

        draft = InvestorApplicationDraft.objects.filter(
            investor=request.user,
            tender=tender,
        ).first()
        draft_data = draft.data if draft else {}
        required_documents = [
            str(item).strip()
            for item in (tender.required_documents or [])
            if str(item).strip()
        ]
        draft_documents = list(
            draft.documents.filter(category__in=required_documents, is_additional=False)
        ) if draft else []
        additional_documents = list(
            draft.documents.filter(is_additional=True).order_by('uploaded_at', 'pk')
        ) if draft else []
        if draft:
            if draft_data.get('terms_accepted') is not True:
                return Response({'detail': 'Accept the tender terms before submitting.'}, status=400)
            declarations = draft_data.get('declarations', {})
            missing_declarations = [
                field_name
                for field_name in APPLICATION_REQUIREMENT_FIELDS
                if getattr(tender, field_name) and declarations.get(field_name) is not True
            ]
            if missing_declarations:
                return Response({
                    'detail': 'Confirm that your company meets each listed eligibility requirement.',
                    'missing_declarations': missing_declarations,
                }, status=400)
            uploaded_categories = {document.category for document in draft_documents}
            missing_documents = [
                item for item in required_documents if item not in uploaded_categories
            ]
            if missing_documents:
                return Response({
                    'detail': 'Upload every document required by this tender.',
                    'missing_documents': missing_documents,
                }, status=400)
        elif tender.required_documents:
            return Response({
                'detail': 'Complete the application form and upload the required documents before submitting.'
            }, status=400)

        boq_template = TenderBOQ.objects.select_for_update().filter(tender=tender).first()
        uploaded_tender_boq = find_uploaded_tender_attachment(tender, doc_type='boq')
        submitted_boq_data = None
        submission_method = ''
        original_workbook_path = ''
        original_workbook_name = ''
        if boq_template is not None or uploaded_tender_boq is not None:
            uploaded_boq = draft.documents.filter(category=BOQ_UPLOAD_CATEGORY).first() if draft else None
            if uploaded_boq is not None:
                submission_method = draft_data.get('boq_submission_method', 'upload')
                if not isinstance(submission_method, str) or submission_method not in {'portal', 'upload'}:
                    return Response({'detail': 'Choose an available BOQ submission method.'}, status=400)
                if submission_method == 'portal':
                    return Response({
                        'detail': 'Remove the uploaded workbook or choose the workbook upload method before submitting.'
                    }, status=400)
                original_workbook_path = uploaded_boq.file.name
                original_workbook_name = uploaded_boq.original_filename or uploaded_boq.title
                if boq_template is not None and isinstance(draft_data.get('boq'), dict):
                    normalized_boq = validate_boq_draft(boq_template, draft_data['boq'])
                    submitted_boq_data = calculate_boq_total(boq_template, normalized_boq)
                else:
                    submitted_boq_data = {
                        'contract_number': boq_template.contract_number if boq_template else '',
                        'pricing_fields': [],
                        'items': [],
                        'remarks': '',
                        'submission_method': 'uploaded_file',
                        'filename': original_workbook_name,
                        'total': '0.00',
                    }
            else:
                if draft is None or boq_template is None or not isinstance(draft_data.get('boq'), dict):
                    return Response({'detail': 'Complete and upload the tender BOQ before submitting the application.'}, status=400)
                submission_method = draft_data.get('boq_submission_method', 'portal')
                if submission_method == 'upload':
                    return Response({'detail': 'Upload the completed BOQ workbook before submitting.'}, status=400)
                if not isinstance(submission_method, str) or submission_method not in {'portal', 'upload'}:
                    return Response({'detail': 'Choose an available BOQ submission method.'}, status=400)
                normalized_boq = validate_boq_draft(boq_template, draft_data['boq'])
                submitted_boq_data = calculate_boq_total(boq_template, normalized_boq)

        bid_reference = generate_unique_bid_reference(Bid)
        bid = Bid.objects.create(
            tender=tender,
            bidder=request.user,
            bid_reference=bid_reference,
            status='submitted',
        )
        if submitted_boq_data is not None:
            quoted_amount = Decimal(submitted_boq_data['total'])
            FinancialBid.objects.create(
                bid=bid,
                quoted_amount=quoted_amount,
                boq_data=submitted_boq_data,
                original_workbook_path=original_workbook_path,
                original_workbook_name=original_workbook_name,
                remarks=submitted_boq_data['remarks'],
            )
            BidSubmissionVersion.objects.create(
                bid=bid,
                cover='financial',
                snapshot={
                    'quoted_amount': str(quoted_amount),
                    'boq_data': submitted_boq_data,
                    'final_submit': True,
                    'submitted_by': request.user.pk,
                    'submission_method': submission_method,
                    'original_workbook': {
                        'path': original_workbook_path,
                        'filename': original_workbook_name,
                    } if original_workbook_path else None,
                },
            )
        if draft:
            for document in [*draft_documents, *additional_documents]:
                BidDocument.objects.create(
                    bid=bid,
                    title=document.original_filename or document.title,
                    category='Additional Document' if document.is_additional else document.category,
                    file=document.file.name,
                )
            BidSubmissionVersion.objects.create(
                bid=bid,
                cover='application',
                snapshot={
                    'declarations': draft_data.get('declarations', {}),
                    'terms_accepted': True,
                },
            )
            draft.delete()
        create_acknowledgement(
            bid,
            financial_submitted=submitted_boq_data is not None,
        )
        create_investor_notification(
            tender.organisation,
            request.user,
            'Application created',
            f'Application {bid.bid_reference} was created for tender {tender.tender_reference}.',
            tender=tender,
        )
        return Response({
            'id': bid.id,
            'bid_reference': bid.bid_reference,
            'status': bid.status,
            'tender_reference': tender.tender_reference,
            'financial_submitted': submitted_boq_data is not None,
        }, status=201)


class ApplicationDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, bid_id):
        bid = Bid.objects.select_related('tender', 'tender__organisation').filter(
            pk=bid_id,
            bidder=request.user,
        ).exclude(tender__status=Tender.Status.CANCELLED).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        financial = getattr(bid, 'financial_bid', None)
        application_version = bid.submission_versions.filter(
            cover='application',
        ).order_by('-version_number', '-submitted_at').first()
        technical_evaluations = TechnicalEvaluation.objects.filter(bid=bid).order_by('-created_at')
        clarifications = BidClarification.objects.filter(bid=bid).order_by('-created_at')
        return Response({
            'application': {
                'id': bid.id,
                'bid_reference': bid.bid_reference,
                'status': bid.status,
                'submission_time': bid.submission_time,
                'application_data': application_version.snapshot if application_version else {},
                'tender': {
                    'id': bid.tender.id,
                    'tender_reference': bid.tender.tender_reference,
                    'tender_title': bid.tender.tender_title,
                    'organisation_name': bid.tender.organisation.organisation_name,
                    'registration_deadline': bid.tender.bid_submission_start,
                    'bid_submission_deadline': bid.tender.bid_submission_deadline,
                },
            },
            'documents': BidDocumentSerializer(
                bid.documents.order_by('-uploaded_at'),
                many=True,
                context={'request': request},
            ).data,
            'financial_bid': (
                {
                    'quoted_amount': financial.quoted_amount,
                    'boq_data': financial.boq_data,
                    'opened': financial.opened,
                    'opened_at': financial.opened_at,
                    'remarks': financial.remarks,
                } if financial else None
            ),
            'technical_evaluations': [
                {
                    'overall_status': item.overall_status,
                    'remarks': item.remarks,
                    'created_at': item.created_at,
                }
                for item in technical_evaluations
            ],
            'clarifications': BidClarificationSerializer(clarifications, many=True).data,
            'corrigenda': OrganisationCorrigendumSerializer(
                bid.tender.corrigenda.filter(
                    status=Corrigendum.Status.PUBLISHED,
                ).select_related(
                    'tender',
                    'created_by',
                    'replaces_attachment',
                ).prefetch_related('supporting_documents').order_by('-amendment_number'),
                many=True,
                context={'request': request},
            ).data,
            'acknowledgement': (
                {
                    'acknowledgement_number': bid.investor_acknowledgement.acknowledgement_number,
                    'technical_submitted_at': bid.investor_acknowledgement.technical_submitted_at,
                    'financial_submitted_at': bid.investor_acknowledgement.financial_submitted_at,
                    'final_submitted_at': bid.investor_acknowledgement.final_submitted_at,
                } if hasattr(bid, 'investor_acknowledgement') else None
            ),
        })


class TechnicalBidView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]
    parser_classes = [MultiPartParser]

    def post(self, request, bid_id):
        bid = Bid.objects.select_related('tender').filter(pk=bid_id, bidder=request.user).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if bid.tender.bid_submission_deadline and timezone.now() >= bid.tender.bid_submission_deadline:
            return Response({'detail': 'Technical bid submission deadline has passed.'}, status=400)
        final_submit = request.data.get('final_submit') in {'true', '1', 'yes'}
        uploaded = request.FILES.get('file')
        if uploaded:
            validate_owned_file(uploaded)
        if uploaded:
            stored_file = _store_investor_optional_file(
                uploaded,
                f'organisation/{bid.tender.organisation_id}/bids/{bid.pk}/documents',
            )
            document = BidDocument.objects.create(
                bid=bid,
                title=request.data.get('title') or uploaded.name,
                category=request.data.get('category') or 'Technical Bid',
                file=stored_file,
            )
        else:
            document = None
        if not document and not final_submit:
            return Response({'detail': 'Upload a document or explicitly select final submission.'}, status=400)
        required_documents = bid.tender.required_documents or []
        if final_submit and required_documents:
            uploaded_categories = set(
                bid.documents.values_list('category', flat=True)
            )
            missing = [item for item in required_documents if item not in uploaded_categories]
            if missing:
                return Response({'detail': 'Required technical documents are missing.', 'missing': missing}, status=400)
        BidSubmissionVersion.objects.create(
            bid=bid,
            cover='technical',
            snapshot={
                'document_id': document.id if document else None,
                'final_submit': final_submit,
                'submitted_by': request.user.pk,
            },
        )
        if final_submit:
            ack = create_acknowledgement(bid, technical_submitted=True)
            bid.status = 'technical_pending'
            bid.save(update_fields=['status'])
        return Response({
            'document_id': document.id if document else None,
            'status': bid.status,
            'final_submitted': final_submit,
        }, status=201)


class FinancialBidView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, bid_id):
        bid = Bid.objects.select_related('tender').filter(pk=bid_id, bidder=request.user).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        template = TenderBOQ.objects.filter(tender=bid.tender).first()
        financial = FinancialBid.objects.filter(bid=bid).first()
        if financial:
            return Response({
                'boq': None,
                'draft': None,
                'financial_bid': {
                    'quoted_amount': financial.quoted_amount,
                    'boq_data': financial.boq_data,
                    'opened': financial.opened,
                    'opened_at': financial.opened_at,
                    'original_workbook_name': financial.original_workbook_name,
                    'original_workbook_url': reverse(
                        'investor-submitted-boq-workbook',
                        kwargs={'bid_id': bid.pk},
                        request=request,
                    ) if financial.original_workbook_path else '',
                },
                'final_submitted': True,
            })
        draft = InvestorFinancialBidDraft.objects.filter(bid=bid).first()
        return Response({
            'boq': TenderBOQSerializer(template).data if template else None,
            'draft': draft.data if draft else {'items': [], 'remarks': ''},
            'financial_bid': None,
            'final_submitted': False,
        })

    @transaction.atomic
    def patch(self, request, bid_id):
        bid = Bid.objects.select_for_update().select_related('tender').filter(
            pk=bid_id,
            bidder=request.user,
        ).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if bid.tender.bid_submission_deadline and timezone.now() >= bid.tender.bid_submission_deadline:
            return Response({'detail': 'Financial bid deadline has passed.'}, status=400)
        if FinancialBid.objects.filter(bid=bid).exists():
            return Response({'detail': 'A financial bid has already been submitted and is locked.'}, status=409)
        template = TenderBOQ.objects.filter(tender=bid.tender).first()
        if template is None:
            return Response({'detail': 'The organisation has not published a BOQ for this tender.'}, status=409)
        draft_data = validate_boq_draft(template, request.data)
        draft, _created = InvestorFinancialBidDraft.objects.update_or_create(
            bid=bid,
            defaults={'data': draft_data},
        )
        return Response({'draft': draft.data, 'final_submitted': False})

    @transaction.atomic
    def post(self, request, bid_id):
        bid = Bid.objects.select_for_update().select_related('tender').filter(
            pk=bid_id,
            bidder=request.user,
        ).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if bid.tender.bid_submission_deadline and timezone.now() >= bid.tender.bid_submission_deadline:
            return Response({'detail': 'Financial bid deadline has passed.'}, status=400)
        if request.data:
            return Response({'detail': 'Submit the saved BOQ draft without additional fields.'}, status=400)
        if FinancialBid.objects.filter(bid=bid).exists():
            return Response({'detail': 'A financial bid has already been submitted.'}, status=409)
        template = TenderBOQ.objects.filter(tender=bid.tender).first()
        if template is None:
            return Response({'detail': 'The organisation has not published a BOQ for this tender.'}, status=409)
        draft = InvestorFinancialBidDraft.objects.select_for_update().filter(bid=bid).first()
        if draft is None:
            return Response({'detail': 'Save your BOQ responses before final submission.'}, status=400)
        normalized_draft = validate_boq_draft(template, draft.data)
        boq_data = calculate_boq_total(template, normalized_draft)
        quoted_amount = Decimal(boq_data['total'])
        financial = FinancialBid.objects.create(
            bid=bid,
            quoted_amount=quoted_amount,
            boq_data=boq_data,
            remarks=boq_data['remarks'],
        )
        BidSubmissionVersion.objects.create(
            bid=bid,
            cover='financial',
            snapshot={
                'quoted_amount': str(quoted_amount),
                'boq_data': boq_data,
                'final_submit': True,
                'submitted_by': request.user.pk,
            },
        )
        ack = create_acknowledgement(bid, financial_submitted=True)
        draft.delete()
        return Response({
            'financial_bid': {
                'quoted_amount': financial.quoted_amount,
                'boq_data': financial.boq_data,
                'opened': financial.opened,
            },
            'acknowledgement_number': ack.acknowledgement_number,
        }, status=201)


class InvestorSubmittedBOQWorkbookView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, bid_id):
        financial = FinancialBid.objects.select_related('bid').filter(
            bid_id=bid_id,
            bid__bidder=request.user,
        ).first()
        if financial is None:
            return Response({'detail': 'Submitted BOQ workbook not found.'}, status=404)
        if not financial.original_workbook_path:
            return Response({'detail': 'This application was completed in the in-app BOQ editor.'}, status=404)
        from django.core.files.storage import default_storage
        from django.http import FileResponse
        try:
            if default_storage.exists(financial.original_workbook_path):
                return FileResponse(
                    default_storage.open(financial.original_workbook_path, 'rb'),
                    as_attachment=True,
                    filename=financial.original_workbook_name or f'submitted-boq-{bid_id}',
                )
        except (FileNotFoundError, OSError):
            logger.exception('Could not read local submitted BOQ workbook.')
        try:
            signed_url = create_supabase_signed_url(
                financial.original_workbook_path,
                download=True,
            )
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for a submitted Investor BOQ workbook.')
            return Response({'detail': 'Submitted BOQ workbook is temporarily unavailable.'}, status=502)
        if not signed_url:
            return Response({
                'detail': 'Submitted BOQ workbook storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        return HttpResponseRedirect(signed_url)


class InvestorClarificationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        clarifications = BidClarification.objects.filter(
            bid__bidder=request.user,
        ).exclude(
            bid__tender__status=Tender.Status.CANCELLED,
        ).select_related('bid', 'bid__tender').order_by('-created_at')
        return Response(BidClarificationSerializer(clarifications, many=True).data)

    @transaction.atomic
    def post(self, request, bid_id=None):
        if not bid_id:
            return Response({'detail': 'Application ID is required.'}, status=400)
        bid = Bid.objects.select_related('tender').filter(pk=bid_id, bidder=request.user).first()
        if bid is None:
            return Response({'detail': 'Application not found.'}, status=404)
        if bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        query = request.data.get('query', '').strip()
        if not query:
            return Response({'detail': 'Clarification question is required.'}, status=400)
        clarification = BidClarification.objects.create(
            bid=bid,
            submitted_by=request.user,
            query=query,
            deadline=bid.tender.clarification_deadline,
        )
        create_investor_notification(
            bid.tender.organisation,
            bid.tender.created_by,
            'Clarification received',
            f'Investor clarification received for tender {bid.tender.tender_reference}.',
            tender=bid.tender,
        )
        return Response(BidClarificationSerializer(clarification).data, status=201)


class InvestorClarificationResponseView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    @transaction.atomic
    def post(self, request, clarification_id):
        clarification = BidClarification.objects.select_for_update().select_related('bid', 'bid__tender').filter(
            pk=clarification_id,
            bid__bidder=request.user,
        ).first()
        if clarification is None:
            return Response({'detail': 'Clarification not found.'}, status=404)
        if clarification.bid.tender.status == Tender.Status.CANCELLED:
            return cancelled_tender_response()
        if clarification.submitted_by.role != 'organisation' or clarification.status not in {
            BidClarification.Status.OPEN,
            BidClarification.Status.FURTHER_REVIEW,
        }:
            return Response({'detail': 'This clarification is not awaiting an Investor response.'}, status=409)
        if clarification.deadline and timezone.now() > clarification.deadline:
            return Response({'detail': 'Clarification deadline has passed.'}, status=400)
        response_text = request.data.get('response', '')
        if not isinstance(response_text, str):
            return Response({'detail': 'Response must be text.'}, status=400)
        response_text = response_text.strip()
        if not response_text:
            return Response({'detail': 'Response is required.'}, status=400)
        if len(response_text) > 4000:
            return Response({'detail': 'Response cannot exceed 4,000 characters.'}, status=400)
        response_attachment = request.FILES.get('response_attachment')
        validate_owned_file(response_attachment)
        clarification.response = response_text
        clarification.responded_by = request.user
        clarification.responded_at = timezone.now()
        clarification.status = BidClarification.Status.RESPONDED
        if response_attachment:
            clarification.response_attachment = _store_investor_optional_file(
                response_attachment,
                f'organisation/{clarification.bid.tender.organisation_id}/bids/{clarification.bid_id}/clarifications/responses',
            )
        clarification.save(update_fields=['response', 'responded_by', 'responded_at', 'status'])
        if response_attachment:
            clarification.save(update_fields=['response_attachment'])
        BidClarificationHistory.objects.create(
            clarification=clarification,
            changed_by=request.user,
            event_type=BidClarificationHistory.EventType.RESPONSE,
            status=clarification.status,
            remarks=response_text,
        )
        create_investor_notification(
            clarification.bid.tender.organisation,
            clarification.bid.tender.created_by,
            'Bidder clarification response received',
            f'A bidder responded to a clarification for tender {clarification.bid.tender.tender_reference}.',
            tender=clarification.bid.tender,
        )
        return Response(BidClarificationSerializer(clarification).data)


class InvestorCorrigendumView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        bid_tender_ids = Bid.objects.filter(bidder=request.user).values_list('tender_id', flat=True)
        corrigenda = Corrigendum.objects.filter(
            status=Corrigendum.Status.PUBLISHED,
            tender__status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
        ).filter(
            Q(tender_id__in=bid_tender_ids)
            | Q(tender__saved_by_investors__investor=request.user)
        ).select_related(
            'tender',
            'created_by',
            'replaces_attachment',
        ).prefetch_related(
            'supporting_documents',
        ).distinct().order_by('-issue_date', '-amendment_number')
        return Response(OrganisationCorrigendumSerializer(
            corrigenda,
            many=True,
            context={'request': request},
        ).data)


class InvestorBidHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        bids = Bid.objects.filter(
            bidder=request.user,
        ).exclude(
            tender__status=Tender.Status.CANCELLED,
        ).select_related(
            'tender',
            'tender__organisation',
            'tender__award',
        ).prefetch_related(
            'tender__attachments',
        ).annotate(
            has_boq=Exists(TenderBOQ.objects.filter(tender_id=OuterRef('tender_id'))),
            has_financial_bid=Exists(FinancialBid.objects.filter(bid_id=OuterRef('pk'))),
        ).only(
            'id',
            'bid_reference',
            'status',
            'submission_time',
            'tender_id',
            'tender__tender_reference',
            'tender__tender_title',
            'tender__bid_submission_start',
            'tender__financial_evaluation_finalised',
            'tender__organisation__organisation_name',
            'tender__award__id',
            'tender__award__status',
            'tender__award__selected_bid_id',
        ).order_by('-submission_time')
        rows = []
        for bid in bids:
            evaluations = TechnicalEvaluation.objects.filter(bid=bid).order_by('-created_at')
            award = getattr(bid.tender, 'award', None)
            award_published = bool(
                award and award.status == TenderAward.Status.AWARD_APPROVED
            )
            if award_published:
                is_selected = award.selected_bid_id == bid.pk
                tracking = {
                    'stage': 'result',
                    'label': 'Award published — selected' if is_selected else 'Result published',
                    'message': (
                        'Your application was selected for award.'
                        if is_selected
                        else 'The final result has been published; your application was not selected.'
                    ),
                }
            elif bid.status == Bid.Status.DISQUALIFIED:
                tracking = {
                    'stage': 'result',
                    'label': 'Not qualified',
                    'message': 'Your application did not pass the technical review.',
                }
            elif bid.tender.financial_evaluation_finalised:
                tracking = {
                    'stage': 'result_coming_soon',
                    'label': 'Result coming soon',
                    'message': 'Financial evaluation is complete. The final result has not been published yet.',
                }
            elif bid.status == Bid.Status.QUALIFIED or bid.has_financial_bid:
                tracking = {
                    'stage': 'financial',
                    'label': 'Financial review',
                    'message': 'Technical review is complete. Your application is at the financial review stage.',
                }
            else:
                tracking = {
                    'stage': 'technical',
                    'label': 'Technical review',
                    'message': 'Your application has been received and is awaiting technical review.',
                }
            rows.append({
                'id': bid.pk,
                'bid_reference': bid.bid_reference,
                'tender_id': bid.tender_id,
                'tender_reference': bid.tender.tender_reference,
                'tender_title': bid.tender.tender_title,
                'organisation_name': bid.tender.organisation.organisation_name,
                'registration_deadline': bid.tender.bid_submission_start,
                'has_boq': bid.has_boq,
                'attachments': PublicTenderAttachmentSerializer(
                    sorted(bid.tender.attachments.all(), key=lambda item: item.pk),
                    many=True,
                    context={'request': request},
                ).data,
                'status': bid.status,
                'submission_time': bid.submission_time,
                'tracking': tracking,
                'evaluations': [
                    {
                        'status': item.overall_status,
                        'remarks': item.remarks,
                        'created_at': item.created_at,
                    }
                    for item in evaluations
                ],
            })
        return Response(rows)


class InvestorAwardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        awards = TenderAward.objects.filter(
            selected_bid__bidder=request.user,
        ).exclude(
            tender__status=Tender.Status.CANCELLED,
        ).exclude(
            status=TenderAward.Status.AWARD_CANCELLED,
        ).select_related('tender', 'tender__organisation', 'selected_bid').order_by('-created_at')
        return Response([
            {
                'id': award.pk,
                'tender_id': award.tender_id,
                'tender_reference': award.tender.tender_reference,
                'tender_title': award.tender.tender_title,
                'organisation_name': award.tender.organisation.organisation_name,
                'bid_reference': award.selected_bid.bid_reference,
                'award_status': award.status,
                'award_amount': award.award_amount,
                'award_date': award.award_date,
                'remarks': award.remarks,
                'letter_of_award': {
                    'name': award.letter_of_award.name.rsplit('/', 1)[-1],
                    'url': reverse(
                        'investor-award-document',
                        kwargs={'award_id': award.pk, 'document_type': 'letter-of-award'},
                        request=request,
                    ),
                } if award.letter_of_award else None,
                'work_order': {
                    'name': award.work_order.name.rsplit('/', 1)[-1],
                    'url': reverse(
                        'investor-award-document',
                        kwargs={'award_id': award.pk, 'document_type': 'work-order'},
                        request=request,
                    ),
                } if award.work_order else None,
            }
            for award in awards
        ])


class InvestorAwardDocumentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request, award_id, document_type):
        award = TenderAward.objects.filter(
            pk=award_id,
            selected_bid__bidder=request.user,
        ).exclude(
            tender__status=Tender.Status.CANCELLED,
        ).exclude(
            status=TenderAward.Status.AWARD_CANCELLED,
        ).first()
        if award is None:
            return Response({'detail': 'Award document not found.'}, status=404)
        file_field = {
            'letter-of-award': award.letter_of_award,
            'work-order': award.work_order,
        }.get(document_type)
        if file_field is None or not file_field:
            return Response({'detail': 'Award document not found.'}, status=404)
        try:
            if file_field.storage.exists(file_field.name):
                return FileResponse(
                    file_field.open('rb'),
                    as_attachment=True,
                    filename=file_field.name.rsplit('/', 1)[-1],
                )
        except (FileNotFoundError, OSError):
            logger.exception('Could not read the local Investor award document.')
        try:
            signed_url = create_supabase_signed_url(str(file_field), download=True)
        except (URLError, OSError, TimeoutError, ValueError):
            logger.exception('Could not create a signed URL for an Investor award document.')
            return Response({'detail': 'Award document is temporarily unavailable.'}, status=502)
        if not signed_url:
            return Response({
                'detail': 'Award document storage is not configured.',
                'code': 'document_storage_unavailable',
            }, status=503)
        return HttpResponseRedirect(signed_url)


class InvestorContractView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        contracts = Contract.objects.filter(
            award__selected_bid__bidder=request.user,
        ).exclude(
            tender__status=Tender.Status.CANCELLED,
        ).select_related('tender', 'award').order_by('-created_at')
        return Response([
            {
                'tender_reference': contract.tender.tender_reference,
                'contract_number': contract.contract_number,
                'start_date': contract.start_date,
                'end_date': contract.end_date,
                'contract_amount': contract.contract_amount,
                'completion_status': contract.completion_status,
                'agreement_document': contract.agreement_document.name if contract.agreement_document else '',
                'work_order': contract.work_order.name if contract.work_order else '',
            }
            for contract in contracts
        ])


class InvestorNotificationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        return Response(_investor_notifications(request.user))

    def post(self, request, notification_id=None):
        if notification_id is None:
            updated = OrganisationNotification.objects.filter(
                recipient=request.user,
                is_read=False,
            ).update(is_read=True, read_at=timezone.now())
            return Response({'updated': updated})
        notification = OrganisationNotification.objects.filter(
            pk=notification_id,
            recipient=request.user,
        ).first()
        if notification is None:
            return Response({'detail': 'Notification not found.'}, status=404)
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=['is_read', 'read_at'])
        return Response({'id': notification.id, 'is_read': True})


class InvestorNotificationUnreadCountView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]

    def get(self, request):
        unread_count = OrganisationNotification.objects.filter(
            recipient=request.user,
            is_read=False,
        ).filter(
            Q(tender__isnull=True) | ~Q(tender__status=Tender.Status.CANCELLED),
        ).count()
        return Response({'unread_count': unread_count})


class InvestorSupportView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsInvestorUser]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def get(self, request):
        from .models import InvestorSupportTicket
        tickets = InvestorSupportTicket.objects.filter(investor=request.user).order_by('-created_at')
        return Response([
            {
                'id': ticket.id,
                'category': ticket.category,
                'subject': ticket.subject,
                'description': ticket.description,
                'status': ticket.status,
                'created_at': ticket.created_at,
            }
            for ticket in tickets
        ])

    def post(self, request):
        from .models import InvestorSupportTicket
        category = request.data.get('category', '').strip()
        subject = request.data.get('subject', '').strip()
        description = request.data.get('description', '').strip()
        if not category or not subject or not description:
            return Response({'detail': 'Category, subject and description are required.'}, status=400)
        uploaded = request.FILES.get('attachment')
        if uploaded:
            validate_owned_file(uploaded)
        stored_attachment = _store_investor_optional_file(
            uploaded,
            f'investor/{request.user.pk}/support',
        )
        ticket = InvestorSupportTicket.objects.create(
            investor=request.user,
            category=category,
            subject=subject,
            description=description,
            attachment=stored_attachment,
        )
        return Response({
            'id': ticket.id,
            'category': ticket.category,
            'subject': ticket.subject,
            'status': ticket.status,
            'created_at': ticket.created_at,
        }, status=201)
