from decimal import Decimal, InvalidOperation
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import TruncMonth
from django.http import FileResponse, HttpResponseRedirect
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from investor.models import InvestorTenderRegistration
from organisation.services import (
    create_supabase_signed_url,
    delete_supabase_private_file,
    upload_supabase_private_file,
)
from organisation.models import (
    Bid,
    Corrigendum,
    OrganisationAuditLog,
    OrganisationDocument,
    OrganisationNotification,
    OrganisationProfile,
    TenderCancellation,
    TenderCancellationHistory,
    SupportTicket,
    Tender,
    TenderDocumentVersion,
    TenderPayment,
)
from .models import (
    AccountStatusHistory,
    AdminAuditLog,
    ApprovalRequest,
    PlatformSetting,
    TenderPaymentConfiguration,
)
from .permissions import IsAdminUser
from .serializers import (
    AdminAuditLogSerializer,
    AdminCorrigendumSerializer,
    AdminInvestorSerializer,
    AdminOrganisationSerializer,
    AdminPaymentSerializer,
    AdminInvestorRegistrationPaymentSerializer,
    AdminTenderSerializer,
    AdminTenderAttachmentSerializer,
    AdminUserSerializer,
    ApprovalRequestSerializer,
    OrganisationDocumentSerializer,
    PaymentFeeUpdateSerializer,
    PlatformSettingSerializer,
    TenderFeeScheduleUpdateSerializer,
    TenderPaymentConfigurationSerializer,
)
from .services import (
    notify_recipient,
    record_admin_action,
    record_payment_history,
    record_tender_status,
    set_approval_status,
)
from organisation.services import add_audit_log, change_tender_status, restore_cancelled_tender
from organisation.services import AMENDMENT_TENDER_FIELDS, amendment_snapshot_value, validate_tender_amendment_stage
from organisation.boq import ensure_tender_boq
from organisation.tender_documents import create_tender_document_version
from investor.models import InvestorCompanyProfile, InvestorDocument, InvestorSavedTender, InvestorSupportTicket
from investor.serializers import InvestorDocumentSerializer, InvestorProfileSerializer
from .tender_fees import (
    INVESTOR_REGISTRATION_FEE_SETTING_KEY,
    get_tender_fee_amounts,
    tender_fee_amounts_json,
    tender_fee_bands_payload,
    validate_tender_fee_amounts,
)
from urllib.error import URLError


logger = logging.getLogger(__name__)


def get_tender_payment_configuration():
    configuration, _ = TenderPaymentConfiguration.objects.get_or_create(
        pk=1,
        defaults={
            'base_charge': Decimal('0.00'),
            'enabled_methods': list(TenderPayment.PaymentMethod.values),
        },
    )
    return configuration


class DashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        tenders = Tender.objects.all()
        users = User.objects.all()
        organisations = OrganisationProfile.objects.all()
        payments = TenderPayment.objects.all()
        complaints = SupportTicket.objects.all()

        status_rows = list(tenders.values('status').annotate(count=Count('id')).order_by('status'))
        month_rows = list(tenders.annotate(month=TruncMonth('created_at')).values('month').annotate(count=Count('id')).order_by('month'))
        org_month_rows = list(users.filter(role=User.Role.ORGANISATION).annotate(month=TruncMonth('date_joined')).values('month').annotate(count=Count('id')).order_by('month'))
        investor_month_rows = list(users.filter(role=User.Role.INVESTOR).annotate(month=TruncMonth('date_joined')).values('month').annotate(count=Count('id')).order_by('month'))
        bid_month_rows = list(Bid.objects.annotate(month=TruncMonth('submission_time')).values('month').annotate(count=Count('id')).order_by('month'))

        payment_status_rows = list(payments.values('status').annotate(count=Count('id')).order_by('status'))
        complaint_status_rows = list(complaints.values('status').annotate(count=Count('id')).order_by('status'))

        def month_label(row):
            value = row['month']
            return value.strftime('%Y-%m') if value else ''

        return Response({
            'statistics': {
                'total_tenders': tenders.count(),
                'active_tenders': tenders.filter(status=Tender.Status.ACTIVE).count(),
                'completed_tenders': tenders.filter(status=Tender.Status.CLOSED).count(),
                'published_tenders': tenders.filter(status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE, Tender.Status.CLOSED, Tender.Status.AWARDED]).count(),
                'cancelled_tenders': tenders.filter(status=Tender.Status.CANCELLED).count(),
                'total_organisations': users.filter(role=User.Role.ORGANISATION).count(),
                'total_investors': users.filter(role=User.Role.INVESTOR).count(),
                'verified_organisations': organisations.filter(verification_status='verified').count(),
                'verified_investors': users.filter(role=User.Role.INVESTOR, is_email_verified=True).count(),
                'pending_verifications': organisations.filter(verification_status='pending').count(),
                'pending_payment_approvals': payments.filter(status=payments.model.Status.VERIFICATION_PENDING).count(),
                'pending_publication_approvals': tenders.filter(status=Tender.Status.AWAITING_PUBLICATION_APPROVAL).count(),
                'open_complaints': complaints.exclude(status__in=['resolved', 'rejected', 'closed']).count(),
            },
            'charts': {
                'tender_trends': [{'month': month_label(row), 'count': row['count']} for row in month_rows],
                'tender_status': [{'status': row['status'], 'count': row['count']} for row in status_rows],
                'organisation_trends': [{'month': month_label(row), 'count': row['count']} for row in org_month_rows],
                'investor_trends': [{'month': month_label(row), 'count': row['count']} for row in investor_month_rows],
                'completion_trends': [
                    {'month': month_label(row), 'count': row['count']}
                    for row in tenders.filter(status=Tender.Status.CLOSED).annotate(month=TruncMonth('updated_at')).values('month').annotate(count=Count('id')).order_by('month')
                ],
                'payment_status': [{'status': row['status'], 'count': row['count']} for row in payment_status_rows],
                'bid_trends': [{'month': month_label(row), 'count': row['count']} for row in bid_month_rows],
                'complaint_status': [{'status': row['status'], 'count': row['count']} for row in complaint_status_rows],
            },
            'recent_tenders': list(tenders.select_related('organisation').order_by('-created_at').values(
                'id', 'tender_reference', 'tender_title', 'status', 'created_at',
                'organisation__organisation_name',
            )[:10]),
            'recent_organisations': list(users.filter(role=User.Role.ORGANISATION).order_by('-date_joined').values(
                'id', 'full_name', 'email', 'date_joined', 'is_active',
            )[:10]),
            'recent_investors': list(users.filter(role=User.Role.INVESTOR).order_by('-date_joined').values(
                'id', 'full_name', 'email', 'date_joined', 'is_active',
            )[:10]),
            'pending_payments': list(payments.filter(status=payments.model.Status.VERIFICATION_PENDING).select_related('tender', 'organisation').values(
                'id', 'tender__tender_reference', 'tender__tender_title', 'organisation__organisation_name',
                'paid_amount', 'utr_reference', 'submitted_at',
            )[:10]),
            'recent_complaints': list(complaints.order_by('-created_at').values(
                'id', 'subject', 'category', 'status', 'created_at',
            )[:10]),
            'recent_activity': list(AdminAuditLog.objects.select_related('admin_user').order_by('-created_at').values(
                'id', 'action', 'entity_type', 'entity_reference', 'new_status', 'remarks',
                'created_at', 'admin_user__full_name',
            )[:15]),
        })


class OrganisationListView(generics.ListAPIView):
    serializer_class = AdminOrganisationSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = OrganisationProfile.objects.select_related('owner').all()
        search = self.request.query_params.get('search')
        verification = self.request.query_params.get('verification')
        account_status = self.request.query_params.get('account_status')
        if search:
            queryset = queryset.filter(
                Q(organisation_name__icontains=search) |
                Q(owner__email__icontains=search)
            )
        if verification:
            queryset = queryset.filter(verification_status=verification)
        if account_status:
            queryset = queryset.filter(owner__is_active=(account_status == 'active'))
        return queryset.order_by('-updated_at')


class OrganisationDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request, organisation_id):
        profile = OrganisationProfile.objects.select_related('owner').filter(pk=organisation_id).first()
        if profile is None:
            return Response({'detail': 'Organisation not found.'}, status=404)
        return Response({
            'profile': AdminOrganisationSerializer(profile).data,
            'account': AdminUserSerializer(profile.owner).data,
            'tenders': list(profile.tenders.values(
                'id', 'tender_reference', 'tender_title', 'status', 'created_at', 'updated_at',
            )),
            'payments': list(profile.payments.values(
                'id', 'tender_id', 'status', 'paid_amount', 'utr_reference', 'submitted_at',
            )),
            'complaints': list(SupportTicket.objects.filter(organisation=profile).values(
                'id', 'subject', 'category', 'status', 'created_at',
            )),
        })


class OrganisationActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, organisation_id):
        profile = OrganisationProfile.objects.select_related('owner').filter(pk=organisation_id).first()
        if profile is None:
            return Response({'detail': 'Organisation not found.'}, status=404)
        action = request.data.get('action')
        reason = request.data.get('reason', '').strip()
        if action not in {'verify', 'reject', 'suspend', 'reactivate', 'resubmission'}:
            return Response({'detail': 'Invalid organisation action.'}, status=400)
        if action in {'reject', 'suspend', 'resubmission'} and not reason:
            return Response({'detail': 'A reason or remarks is required.'}, status=400)
        if action == 'verify' and not profile.required_documents_verified():
            return Response({
                'detail': 'Verify all required supporting documents before verifying this Organisation.',
                'code': 'required_documents_not_verified',
            }, status=409)
        old_verification = profile.verification_status
        old_active = profile.owner.is_active
        if action == 'verify':
            profile.verification_status = 'verified'
        elif action == 'reject':
            profile.verification_status = 'rejected'
        elif action == 'resubmission':
            profile.verification_status = 'pending'
        elif action == 'suspend':
            profile.owner.is_active = False
            profile.owner.save(update_fields=['is_active'])
            AccountStatusHistory.objects.create(
                user=profile.owner,
                changed_by=request.user,
                previous_status=old_active,
                new_status=False,
                reason=reason,
            )
        elif action == 'reactivate':
            profile.owner.is_active = True
            profile.owner.save(update_fields=['is_active'])
            AccountStatusHistory.objects.create(
                user=profile.owner,
                changed_by=request.user,
                previous_status=old_active,
                new_status=True,
                reason=reason or 'Account reactivated.',
            )
        profile.save(update_fields=['verification_status', 'updated_at'])
        record_admin_action(
            request,
            f'organisation_{action}',
            'OrganisationProfile',
            profile.pk,
            old_verification,
            profile.verification_status,
            reason,
        )
        notify_recipient(
            profile,
            profile.owner,
            'Organisation account update',
            f'Organisation status action: {action}.',
        )
        return Response(AdminOrganisationSerializer(profile).data)


class OrganisationDocumentActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, organisation_id, document_id):
        profile = OrganisationProfile.objects.select_related('owner').filter(pk=organisation_id).first()
        if profile is None:
            return Response({'detail': 'Organisation not found.'}, status=404)
        document = profile.documents.filter(pk=document_id, document_type__isnull=False).first()
        if document is None:
            return Response({'detail': 'Supporting document not found.'}, status=404)

        action = request.data.get('action')
        reason = str(request.data.get('reason', '')).strip()
        if action not in {'verify', 'reject', 'resubmission'}:
            return Response({'detail': 'Invalid document action.'}, status=400)
        if action == 'reject' and not reason:
            return Response({'detail': 'A rejection reason is required.'}, status=400)
        if action == 'verify':
            requirement = next(
                item for item in profile.required_documents_status()
                if item['document_type'] == document.document_type
            )
            if not requirement['is_complete']:
                return Response({'detail': 'This document record has no valid file or declaration.'}, status=409)

        previous_status = document.verification_status
        if action == 'verify':
            document.verification_status = OrganisationDocument.VerificationStatus.VERIFIED
            document.rejection_reason = ''
            document.verified_by = request.user
            document.verified_at = timezone.now()
        elif action == 'reject':
            document.verification_status = OrganisationDocument.VerificationStatus.REJECTED
            document.rejection_reason = reason
            document.verified_by = None
            document.verified_at = None
        else:
            document.verification_status = OrganisationDocument.VerificationStatus.VERIFICATION_PENDING
            document.rejection_reason = ''
            document.verified_by = None
            document.verified_at = None
        document.save(update_fields=[
            'verification_status', 'rejection_reason', 'verified_by', 'verified_at', 'updated_at',
        ])
        record_admin_action(
            request,
            f'organisation_document_{action}',
            'OrganisationDocument',
            document.pk,
            previous_status,
            document.verification_status,
            reason,
        )
        notify_recipient(
            profile,
            profile.owner,
            'Supporting document review update',
            f'{document.title}: {document.get_verification_status_display()}.'
            + (f' Reason: {reason}' if action == 'reject' else ''),
        )
        return Response(OrganisationDocumentSerializer(
            document,
            context={'request': request},
        ).data)


class InvestorListView(generics.ListAPIView):
    serializer_class = AdminInvestorSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = User.objects.filter(role=User.Role.INVESTOR).select_related('investor_profile')
        search = self.request.query_params.get('search')
        account_status = self.request.query_params.get('account_status')
        if search:
            queryset = queryset.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
        if account_status:
            queryset = queryset.filter(is_active=(account_status == 'active'))
        return queryset.order_by('-date_joined')


class InvestorDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request, investor_id):
        investor = User.objects.filter(pk=investor_id, role=User.Role.INVESTOR).first()
        if investor is None:
            return Response({'detail': 'Investor not found.'}, status=404)
        bids = Bid.objects.filter(bidder=investor).select_related('tender')
        profile = InvestorCompanyProfile.objects.filter(owner=investor).first()
        documents = InvestorDocument.objects.none()
        if profile:
            documents = InvestorDocument.objects.filter(profile=profile).select_related(
                'reviewed_by',
                'replaces',
            ).order_by('document_type', '-is_current', '-uploaded_at', '-pk')
        return Response({
            'account': AdminInvestorSerializer(investor).data,
            'company_profile': InvestorProfileSerializer(
                profile,
                context={'request': request},
            ).data if profile else None,
            'documents': InvestorDocumentSerializer(
                documents,
                many=True,
                context={'request': request},
            ).data,
            'participation': list(bids.values(
                'id', 'bid_reference', 'status', 'submission_time', 'tender__tender_reference',
            )),
        })


class InvestorActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, investor_id):
        investor = User.objects.filter(pk=investor_id, role=User.Role.INVESTOR).first()
        if investor is None:
            return Response({'detail': 'Investor not found.'}, status=404)
        action = request.data.get('action')
        reason = request.data.get('reason', '').strip()
        if action not in {'verify', 'reject', 'resubmission', 'suspend', 'reactivate'}:
            return Response({'detail': 'Invalid investor action.'}, status=400)
        if action in {'reject', 'suspend', 'resubmission'} and not reason:
            return Response({'detail': 'A reason or remarks is required.'}, status=400)
        previous_active = investor.is_active
        if action == 'verify':
            investor.is_email_verified = True
            investor.is_active = True
        elif action == 'reject':
            investor.is_active = False
        elif action == 'resubmission':
            investor.is_active = False
        elif action == 'suspend':
            investor.is_active = False
        elif action == 'reactivate':
            investor.is_active = True
        investor.save(update_fields=['is_email_verified', 'is_active'])
        if action in {'suspend', 'reactivate'}:
            AccountStatusHistory.objects.create(
                user=investor,
                changed_by=request.user,
                previous_status=previous_active,
                new_status=investor.is_active,
                reason=reason or 'Account status updated.',
            )
        record_admin_action(
            request,
            f'investor_{action}',
            'User',
            investor.pk,
            'verified' if investor.is_email_verified else 'unverified',
            'verified' if action == 'verify' else investor.role,
            reason,
        )
        return Response(AdminUserSerializer(investor).data)


class InvestorProfileActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, investor_id):
        profile = InvestorCompanyProfile.objects.select_for_update().filter(
            owner_id=investor_id,
            owner__role=User.Role.INVESTOR,
        ).first()
        if profile is None:
            return Response({'detail': 'Investor company profile not found.'}, status=404)

        action = request.data.get('action')
        reason = str(request.data.get('reason', '')).strip()
        if action not in {'verify', 'reject', 'resubmission'}:
            return Response({'detail': 'Invalid company profile review action.'}, status=400)
        if action in {'reject', 'resubmission'} and not reason:
            return Response({'detail': 'A reason is required for this profile action.'}, status=400)
        if action == 'verify':
            missing_information = profile.missing_company_information()
            missing_documents = profile.missing_documents()
            pending_documents = profile.pending_documents()
            if missing_information or missing_documents or pending_documents or not profile.required_documents_verified():
                return Response({
                    'detail': 'Complete all company information and verify every required document before verifying the profile.',
                    'missing_company_information': missing_information,
                    'missing_documents': missing_documents,
                    'pending_documents': pending_documents,
                    'rejected_documents': profile.rejected_documents(),
                }, status=409)

        previous_status = profile.verification_status
        if action == 'verify':
            profile.verification_status = InvestorCompanyProfile.VerificationStatus.VERIFIED
            profile.verification_remarks = ''
        elif action == 'reject':
            profile.verification_status = InvestorCompanyProfile.VerificationStatus.REJECTED
            profile.verification_remarks = reason
        else:
            profile.verification_status = InvestorCompanyProfile.VerificationStatus.RESUBMISSION_REQUIRED
            profile.verification_remarks = reason
        profile.save(update_fields=['verification_status', 'verification_remarks', 'updated_at'])
        record_admin_action(
            request,
            f'investor_profile_{action}',
            'InvestorCompanyProfile',
            profile.pk,
            previous_status,
            profile.verification_status,
            reason,
        )
        return Response(InvestorProfileSerializer(
            profile,
            context={'request': request},
        ).data)


class InvestorDocumentActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, investor_id, document_id):
        profile = InvestorCompanyProfile.objects.select_for_update().filter(
            owner_id=investor_id,
            owner__role=User.Role.INVESTOR,
        ).first()
        if profile is None:
            return Response({'detail': 'Investor company profile not found.'}, status=404)
        document = InvestorDocument.objects.select_for_update().filter(
            profile=profile,
            pk=document_id,
        ).first()
        if document is None:
            return Response({'detail': 'Investor document not found.'}, status=404)
        if not document.is_current:
            return Response({'detail': 'Previous document versions are read-only.'}, status=409)

        action = request.data.get('action')
        reason = str(request.data.get('reason', '')).strip()
        if action not in {'verify', 'reject', 'resubmission'}:
            return Response({'detail': 'Invalid Investor document action.'}, status=400)
        if action == 'reject' and not reason:
            return Response({'detail': 'A rejection reason is required.'}, status=400)
        if action == 'verify' and not document.file:
            return Response({'detail': 'A document file is required for verification.'}, status=409)

        previous_status = document.status
        if action == 'verify':
            document.status = InvestorDocument.Status.VERIFIED
            document.remarks = ''
        elif action == 'reject':
            document.status = InvestorDocument.Status.REJECTED
            document.remarks = reason
        else:
            document.status = InvestorDocument.Status.RESUBMISSION_REQUIRED
            document.remarks = reason
        document.reviewed_by = request.user
        document.reviewed_at = timezone.now()
        document.save(update_fields=[
            'status', 'remarks', 'reviewed_by', 'reviewed_at',
        ])
        record_admin_action(
            request,
            f'investor_document_{action}',
            'InvestorDocument',
            document.pk,
            previous_status,
            document.status,
            reason,
        )
        return Response(InvestorDocumentSerializer(
            document,
            context={'request': request},
        ).data)


class TenderListView(generics.ListAPIView):
    serializer_class = AdminTenderSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = Tender.objects.select_related('organisation', 'created_by').prefetch_related(
            Prefetch(
                'cancellation_requests',
                queryset=TenderCancellation.objects.select_related('requested_by').order_by('-created_at', '-pk'),
            ),
        ).annotate(bid_count=Count('bids'))
        search = self.request.query_params.get('search')
        status_filter = self.request.query_params.get('status')
        category = self.request.query_params.get('category')
        cancellation_request_id = self.request.query_params.get('cancellation_request')
        if cancellation_request_id:
            try:
                cancellation_request_id = int(cancellation_request_id)
            except (TypeError, ValueError):
                return queryset.none()
            queryset = queryset.filter(cancellation_requests__pk=cancellation_request_id)
        if search:
            queryset = queryset.filter(
                Q(tender_reference__icontains=search) |
                Q(tender_title__icontains=search) |
                Q(organisation__organisation_name__icontains=search)
            )
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if category:
            queryset = queryset.filter(work_category=category)
        return queryset.order_by('-updated_at')


class TenderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request, tender_id):
        tender = Tender.objects.select_related(
            'organisation',
            'organisation__owner',
            'created_by',
        ).prefetch_related(
            Prefetch(
                'cancellation_requests',
                queryset=TenderCancellation.objects.select_related('requested_by').order_by('-created_at', '-pk'),
            ),
        ).filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        return Response({
            'tender': AdminTenderSerializer(tender).data,
            'organisation': AdminOrganisationSerializer(tender.organisation).data,
            'equipment': list(tender.equipment.values()),
            'attachments': AdminTenderAttachmentSerializer(
                tender.attachments.all(),
                many=True,
                context={'request': request},
            ).data,
            'corrigenda': AdminCorrigendumSerializer(
                tender.corrigenda.select_related(
                    'tender',
                    'tender__organisation',
                    'created_by',
                    'replaces_attachment',
                ).prefetch_related(
                    'supporting_documents',
                    'notifications__recipient',
                ).order_by('-amendment_number'),
                many=True,
                context={'request': request},
            ).data,
            'status_history': list(tender.status_history.select_related('changed_by').values(
                'id', 'from_status', 'to_status', 'remarks', 'created_at', 'changed_by__full_name',
            )),
            'payment': AdminPaymentSerializer(
                tender.payment,
                context={'request': request},
            ).data if hasattr(tender, 'payment') else None,
            'bids': list(tender.bids.select_related('bidder').values(
                'id', 'bid_reference', 'status', 'submission_time', 'bidder__full_name',
            )),
        })


class TenderCancellationActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, cancellation_id):
        cancellation = TenderCancellation.objects.select_for_update().filter(
            pk=cancellation_id,
        ).first()
        if cancellation is None:
            return Response({'detail': 'Cancellation request not found.'}, status=404)

        action = request.data.get('action')
        remarks = str(request.data.get('remarks', '')).strip()
        if action not in {'approve', 'reject', 'restart'}:
            return Response({'detail': 'Choose approve, reject or restart.'}, status=400)

        tender = Tender.objects.select_for_update().select_related(
            'organisation',
            'organisation__owner',
        ).filter(pk=cancellation.tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)

        if action == 'restart':
            if cancellation.status != TenderCancellation.Status.APPROVED:
                return Response({'detail': 'Only an approved cancellation can be restarted.'}, status=409)
            latest_approved_cancellation = tender.cancellation_requests.filter(
                status=TenderCancellation.Status.APPROVED,
            ).order_by('-created_at', '-pk').first()
            if latest_approved_cancellation is None or latest_approved_cancellation.pk != cancellation.pk:
                return Response({'detail': 'Restart the latest approved cancellation request.'}, status=409)
            restored_status = tender.status_history.filter(
                to_status=Tender.Status.CANCELLED,
            ).order_by('-created_at', '-pk').values_list('from_status', flat=True).first()
            if not restore_cancelled_tender(
                tender,
                request.user,
                'Tender restarted by Admin after approved cancellation.',
            ):
                return Response({'detail': 'This tender is not in a state that can be restarted.'}, status=409)

            decision_remarks = f'Tender restarted; previous status restored to {restored_status}.'
            add_audit_log(
                tender.organisation,
                request.user,
                'cancellation_restarted',
                cancellation,
                decision_remarks,
            )
            record_admin_action(
                request,
                'tender_cancellation_restarted',
                'TenderCancellation',
                cancellation.pk,
                Tender.Status.CANCELLED,
                tender.status,
                decision_remarks,
                related_object=cancellation,
            )
            OrganisationNotification.objects.create(
                recipient=tender.organisation.owner,
                organisation=tender.organisation,
                tender=tender,
                title='Tender restarted',
                message=f'{tender.tender_reference}: {decision_remarks}',
            )
            return Response({
                'cancellation_id': cancellation.pk,
                'cancellation_status': cancellation.status,
                'tender_status': tender.status,
                'remarks': decision_remarks,
            })

        if cancellation.status != TenderCancellation.Status.REQUESTED:
            return Response({'detail': 'This cancellation request has already been reviewed.'}, status=409)
        if action == 'reject' and not remarks:
            return Response({'detail': 'A rejection reason is required.'}, status=400)

        previous_status = cancellation.status
        if action == 'approve':
            decision_remarks = remarks or 'Cancellation approved by Admin.'
            if not change_tender_status(
                tender,
                Tender.Status.CANCELLED,
                request.user,
                f'Cancellation request approved: {cancellation.reason}',
            ):
                return Response(
                    {'detail': 'This tender is in a state that cannot be cancelled.'},
                    status=409,
                )
            cancellation.status = TenderCancellation.Status.APPROVED
        else:
            decision_remarks = remarks
            cancellation.status = TenderCancellation.Status.REJECTED

        cancellation.remarks = decision_remarks
        cancellation.save(update_fields=['status', 'remarks', 'updated_at'])
        TenderCancellationHistory.objects.create(
            cancellation=cancellation,
            changed_by=request.user,
            status=cancellation.status,
            remarks=decision_remarks,
        )
        add_audit_log(
            tender.organisation,
            request.user,
            f'cancellation_{cancellation.status}',
            cancellation,
            decision_remarks,
        )
        record_admin_action(
            request,
            f'tender_cancellation_{action}',
            'TenderCancellation',
            cancellation.pk,
            previous_status,
            cancellation.status,
            decision_remarks,
            related_object=cancellation,
        )
        OrganisationNotification.objects.create(
            recipient=tender.organisation.owner,
            organisation=tender.organisation,
            tender=tender,
            cancellation=cancellation,
            title=(
                'Tender cancellation approved'
                if action == 'approve'
                else 'Tender cancellation rejected'
            ),
            message=(
                f'{tender.tender_reference}: {decision_remarks}'
            ),
        )
        OrganisationNotification.objects.filter(
            cancellation=cancellation,
            recipient__role=User.Role.ADMIN,
        ).update(is_read=True, read_at=timezone.now())

        return Response({
            'cancellation_id': cancellation.pk,
            'cancellation_status': cancellation.status,
            'tender_status': tender.status,
            'remarks': decision_remarks,
        })


class AdminNotificationListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        notifications = OrganisationNotification.objects.filter(
            recipient=request.user,
        ).filter(
            Q(cancellation__isnull=False) | Q(corrigendum__isnull=False),
        ).select_related('cancellation', 'corrigendum', 'tender').order_by('-created_at')[:20]
        return Response({
            'unread_count': OrganisationNotification.objects.filter(
                recipient=request.user,
                is_read=False,
            ).filter(
                Q(cancellation__isnull=False) | Q(corrigendum__isnull=False),
            ).count(),
            'results': [
                {
                    'id': notification.pk,
                    'title': notification.title,
                    'message': notification.message,
                    'is_read': notification.is_read,
                    'created_at': notification.created_at,
                    'cancellation_id': notification.cancellation_id,
                    'corrigendum_id': notification.corrigendum_id,
                    'url': (
                        f'/admin/tenders/?cancellation_request={notification.cancellation_id}'
                        if notification.cancellation_id
                        else f'/admin/amendments/?corrigendum_id={notification.corrigendum_id}'
                    ),
                }
                for notification in notifications
            ],
        })

    def post(self, request, notification_id):
        notification = OrganisationNotification.objects.filter(
            pk=notification_id,
            recipient=request.user,
        ).filter(
            Q(cancellation__isnull=False) | Q(corrigendum__isnull=False),
        ).first()
        if notification is None:
            return Response({'detail': 'Notification not found.'}, status=404)
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=['is_read', 'read_at'])
        return Response({'id': notification.pk, 'is_read': notification.is_read})


class AdminCorrigendumListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        corrigenda = Corrigendum.objects.select_related(
            'tender',
            'tender__organisation',
            'created_by',
            'replaces_attachment',
        ).prefetch_related(
            'supporting_documents',
            'notifications__recipient',
        )
        search = request.query_params.get('search', '').strip()
        if search:
            corrigenda = corrigenda.filter(
                Q(tender__tender_reference__icontains=search)
                | Q(tender__tender_title__icontains=search)
                | Q(tender__organisation__organisation_name__icontains=search)
            )
        corrigendum_id = request.query_params.get('corrigendum_id')
        if corrigendum_id:
            try:
                corrigenda = corrigenda.filter(pk=int(corrigendum_id))
            except (TypeError, ValueError):
                corrigenda = corrigenda.none()
        status_filter = request.query_params.get('status')
        if status_filter:
            corrigenda = corrigenda.filter(status=status_filter)
        return Response(AdminCorrigendumSerializer(
            corrigenda.order_by('-issue_date', '-amendment_number'),
            many=True,
            context={'request': request},
        ).data)


class AdminCorrigendumActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, corrigendum_id):
        corrigendum = Corrigendum.objects.select_for_update().filter(
            pk=corrigendum_id,
        ).first()
        if corrigendum is None:
            return Response({'detail': 'Amendment request not found.'}, status=404)
        if corrigendum.status != Corrigendum.Status.REQUESTED:
            return Response({'detail': 'This amendment request has already been reviewed.'}, status=409)

        action = request.data.get('action')
        remarks = str(request.data.get('remarks', '')).strip()
        if action not in {'approve', 'reject'}:
            return Response({'detail': 'Choose approve or reject.'}, status=400)
        if action == 'reject' and not remarks:
            return Response({'detail': 'A rejection reason is required.'}, status=400)

        tender = Tender.objects.select_for_update().select_related(
            'organisation',
            'organisation__owner',
        ).filter(pk=corrigendum.tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)

        previous_status = corrigendum.status
        decision_remarks = remarks
        if action == 'approve':
            decision_remarks = remarks or 'Approved and published by Admin.'
            changes = {}
            for field_name, raw_value in corrigendum.new_values.items():
                if field_name == 'bid_submission_deadline':
                    if corrigendum.revised_bid_submission_deadline is None:
                        return Response(
                            {'detail': 'The stored deadline change is missing its submitted deadline.'},
                            status=409,
                        )
                    continue
                if field_name not in AMENDMENT_TENDER_FIELDS:
                    return Response(
                        {'detail': f'The stored field {field_name} cannot be changed through an amendment.'},
                        status=409,
                    )
                model_field = Tender._meta.get_field(field_name)
                try:
                    changes[field_name] = model_field.to_python(raw_value)
                except (DjangoValidationError, InvalidOperation, TypeError, ValueError):
                    return Response(
                        {'detail': f'The stored value for {field_name.replace("_", " ")} is invalid.'},
                        status=409,
                    )

            fields_to_check = list(changes)
            if corrigendum.revised_bid_submission_deadline:
                fields_to_check.append('bid_submission_deadline')
            for field_name in fields_to_check:
                current_value = amendment_snapshot_value(getattr(tender, field_name))
                previous_value = corrigendum.previous_values.get(field_name)
                if current_value != previous_value:
                    return Response(
                        {'detail': f'{field_name.replace("_", " ").capitalize()} changed after this request. Review or resubmit it.'},
                        status=409,
                    )

            try:
                validate_tender_amendment_stage(
                    tender,
                    corrigendum.revised_bid_submission_deadline,
                    corrigendum.deadline_change_explanation,
                    changes,
                    corrigendum.revised_document,
                    corrigendum.replaces_attachment,
                )
            except ValidationError as error:
                detail = error.detail
                if isinstance(detail, dict):
                    detail = next(iter(detail.values()), 'The amendment can no longer be published.')
                if isinstance(detail, (list, tuple)):
                    detail = detail[0] if detail else 'The amendment can no longer be published.'
                return Response({'detail': str(detail)}, status=409)

            changed_fields = []
            for field_name, value in changes.items():
                setattr(tender, field_name, value)
                changed_fields.append(field_name)
            if corrigendum.revised_bid_submission_deadline:
                tender.bid_submission_deadline = corrigendum.revised_bid_submission_deadline
                changed_fields.append('bid_submission_deadline')
            if changed_fields:
                tender.save(update_fields=sorted(set(changed_fields + ['updated_at'])))

            now = timezone.now()
            corrigendum.status = Corrigendum.Status.PUBLISHED
            corrigendum.published_at = now
            corrigendum.reviewed_by = request.user
            corrigendum.reviewed_at = now
            corrigendum.review_remarks = decision_remarks
            corrigendum.save(update_fields=[
                'status', 'published_at', 'reviewed_by', 'reviewed_at',
                'review_remarks',
            ])

            add_audit_log(
                tender.organisation,
                request.user,
                'corrigendum_published',
                corrigendum,
                f'Amendment No. {corrigendum.amendment_number} approved and published for {tender.tender_reference}.',
            )
            if corrigendum.revised_bid_submission_deadline:
                add_audit_log(
                    tender.organisation,
                    request.user,
                    'corrigendum_deadline_changed',
                    corrigendum,
                    f'Bid deadline changed from {corrigendum.previous_values.get("bid_submission_deadline")} '
                    f'to {corrigendum.new_values.get("bid_submission_deadline")}.',
                )

            recipient_ids = set(Bid.objects.filter(tender=tender).values_list('bidder_id', flat=True))
            recipient_ids.update(
                InvestorSavedTender.objects.filter(tender=tender).values_list('investor_id', flat=True),
            )
            recipients = User.objects.filter(
                pk__in=recipient_ids,
                role=User.Role.INVESTOR,
                is_active=True,
            )
            notification_count = 0
            for recipient in recipients:
                _notification, created = OrganisationNotification.objects.get_or_create(
                    recipient=recipient,
                    corrigendum=corrigendum,
                    defaults={
                        'organisation': tender.organisation,
                        'tender': tender,
                        'title': f'Amendment No. {corrigendum.amendment_number} published',
                        'message': (
                            f'{tender.tender_reference}: {corrigendum.reason} '
                            'Open the tender to review the amendment and any revised deadline or documents.'
                        ),
                    },
                )
                notification_count += int(created)
            add_audit_log(
                tender.organisation,
                request.user,
                'corrigendum_notifications_generated',
                corrigendum,
                f'Generated {notification_count} linked Investor notification(s).',
            )
        else:
            corrigendum.status = Corrigendum.Status.REJECTED
            corrigendum.reviewed_by = request.user
            corrigendum.reviewed_at = timezone.now()
            corrigendum.review_remarks = decision_remarks
            corrigendum.save(update_fields=[
                'status', 'reviewed_by', 'reviewed_at', 'review_remarks',
            ])
            add_audit_log(
                tender.organisation,
                request.user,
                'corrigendum_rejected',
                corrigendum,
                decision_remarks,
            )

        OrganisationNotification.objects.get_or_create(
            recipient=tender.organisation.owner,
            corrigendum=corrigendum,
            defaults={
                'organisation': tender.organisation,
                'tender': tender,
                'title': (
                    'Amendment approved and published'
                    if action == 'approve'
                    else 'Amendment request rejected'
                ),
                'message': (
                    f'Amendment No. {corrigendum.amendment_number} for {tender.tender_reference}: '
                    f'{decision_remarks}'
                ),
            },
        )
        OrganisationNotification.objects.filter(
            corrigendum=corrigendum,
            recipient__role=User.Role.ADMIN,
        ).update(is_read=True, read_at=timezone.now())
        record_admin_action(
            request,
            f'corrigendum_{action}',
            'Corrigendum',
            corrigendum.pk,
            previous_status,
            corrigendum.status,
            decision_remarks,
            related_object=corrigendum,
        )
        if action == 'approve':
            create_tender_document_version(
                tender,
                TenderDocumentVersion.Source.CORRIGENDUM,
                actor=request.user,
                source_corrigendum=corrigendum,
            )
        return Response(AdminCorrigendumSerializer(
            corrigendum,
            context={'request': request},
        ).data)


class TenderPublicationActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, tender_id):
        tender = Tender.objects.select_related('organisation', 'organisation__owner').filter(pk=tender_id).first()
        if tender is None:
            return Response({'detail': 'Tender not found.'}, status=404)
        action = request.data.get('action')
        remarks = request.data.get('remarks', '').strip()
        if action not in {'approve_for_publication', 'publish', 'hold', 'reject'}:
            return Response({'detail': 'Invalid publication action.'}, status=400)
        if action in {'hold', 'reject'} and not remarks:
            return Response({'detail': 'Remarks are required for hold or rejection.'}, status=400)
        old_status = tender.status

        if action == 'approve_for_publication':
            payment = TenderPayment.objects.filter(tender=tender).first()
            if payment is None or payment.status != 'approved':
                return Response({'detail': 'Payment approval is required before publication approval.'}, status=409)
            if tender.status != Tender.Status.PAYMENT_APPROVED:
                return Response({'detail': 'Tender is not in an approvable payment state.'}, status=409)
            new_status = Tender.Status.AWAITING_PUBLICATION_APPROVAL
        elif action == 'publish':
            payment = TenderPayment.objects.filter(tender=tender).first()
            if payment is None or payment.status != 'approved':
                return Response({'detail': 'Payment approval is required before publication.'}, status=409)
            if tender.status != Tender.Status.AWAITING_PUBLICATION_APPROVAL:
                return Response({'detail': 'Tender is not awaiting publication approval.'}, status=409)
            new_status = Tender.Status.PUBLISHED
            tender.publication_date = timezone.now()
        elif action == 'hold':
            new_status = Tender.Status.PAYMENT_APPROVED
        else:
            new_status = Tender.Status.CANCELLED

        tender.status = new_status
        tender.save(update_fields=['status', 'publication_date', 'updated_at'])
        record_tender_status(tender, request.user, old_status, new_status, remarks)
        record_admin_action(
            request,
            f'tender_{action}',
            'Tender',
            tender.tender_reference,
            old_status,
            new_status,
            remarks,
        )
        notify_recipient(
            tender.organisation,
            tender.created_by,
            'Tender publication update',
            f'Tender {tender.tender_reference} status changed to {new_status}.',
        )
        if action == 'publish':
            ensure_tender_boq(tender, actor=request.user)
            create_tender_document_version(
                tender,
                TenderDocumentVersion.Source.PUBLICATION,
                actor=request.user,
            )
        return Response({
            'status': tender.status,
            'publication_date': tender.publication_date,
        })


class BidMonitoringView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        tender_id = request.query_params.get('tender')
        bids = Bid.objects.select_related('tender', 'bidder')
        if tender_id:
            bids = bids.filter(tender_id=tender_id)
        return Response({
            'summary': {
                'total_bids': bids.count(),
                'technical_submitted': bids.filter(status__in=['submitted', 'technical_pending', 'qualified', 'disqualified']).count(),
                'qualified_bids': bids.filter(status='qualified').count(),
                'awarded_bids': bids.filter(status='awarded').count(),
            },
            'bids': list(bids.values(
                'id', 'bid_reference', 'status', 'submission_time',
                'tender__tender_reference', 'tender__tender_title', 'bidder__full_name',
            ).order_by('-submission_time')),
        })


class VerificationListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        tab = request.query_params.get('tab', 'pending')
        organisation_profiles = OrganisationProfile.objects.select_related('owner').all()
        if tab == 'verified':
            organisation_profiles = organisation_profiles.filter(verification_status='verified')
        elif tab == 'rejected':
            organisation_profiles = organisation_profiles.filter(verification_status='rejected')
        else:
            organisation_profiles = organisation_profiles.filter(verification_status='pending')
        investors = User.objects.filter(role=User.Role.INVESTOR)
        if tab == 'verified':
            investors = investors.filter(is_email_verified=True)
        elif tab == 'rejected':
            investors = investors.filter(is_active=False)
        else:
            investors = investors.filter(is_email_verified=False)
        return Response({
            'organisations': AdminOrganisationSerializer(organisation_profiles, many=True).data,
            'investors': AdminUserSerializer(investors, many=True).data,
        })


class PaymentListView(generics.ListAPIView):
    serializer_class = AdminPaymentSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = TenderPayment.objects.select_related(
            'tender', 'organisation', 'organisation__owner',
        )
        payment_status = self.request.query_params.get('status')
        search = self.request.query_params.get('search')
        if payment_status and payment_status != 'all':
            queryset = queryset.filter(status=payment_status)
        if search:
            queryset = queryset.filter(
                Q(utr_reference__icontains=search) |
                Q(tender__tender_reference__icontains=search) |
                Q(tender__tender_title__icontains=search) |
                Q(organisation__organisation_name__icontains=search)
            )
        return queryset.order_by('-submitted_at')


class InvestorRegistrationPaymentListView(generics.ListAPIView):
    serializer_class = AdminInvestorRegistrationPaymentSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = InvestorTenderRegistration.objects.select_related(
            'investor',
            'tender',
        ).order_by('-payment_submitted_at', '-registered_at')
        payment_status = self.request.query_params.get('status')
        if payment_status and payment_status != 'all':
            queryset = queryset.filter(payment_status=payment_status)
        search = (self.request.query_params.get('search') or '').strip()
        if search:
            queryset = queryset.filter(
                Q(investor__full_name__icontains=search)
                | Q(investor__email__icontains=search)
                | Q(tender__tender_reference__icontains=search)
                | Q(tender__tender_title__icontains=search)
            )
        return queryset


class InvestorRegistrationPaymentFeeView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def patch(self, request, registration_id):
        if not InvestorTenderRegistration.objects.filter(pk=registration_id).exists():
            return Response({'detail': 'Investor registration request not found.'}, status=404)
        return Response({
            'detail': 'Investor registration fees are calculated automatically from the saved fee schedule.',
        }, status=409)


class InvestorRegistrationPaymentActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, registration_id):
        registration = InvestorTenderRegistration.objects.select_for_update().select_related(
            'investor',
            'tender',
        ).filter(pk=registration_id).first()
        if registration is None:
            return Response({'detail': 'Investor registration payment not found.'}, status=404)

        action = request.data.get('action')
        remarks = str(request.data.get('remarks', '')).strip()
        if action not in {'approve', 'reject', 'resubmission'}:
            return Response({'detail': 'Choose approve, reject or request correction.'}, status=400)
        if action in {'reject', 'resubmission'} and not remarks:
            return Response({'detail': 'Enter a reason before rejecting or requesting correction.'}, status=400)
        if registration.payment_status != InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING:
            return Response({'detail': 'Only submitted registration payments can be reviewed.'}, status=409)

        if action == 'approve':
            if (
                not registration.utr_reference
                or not registration.payment_date
                or not registration.payment_screenshot
                or registration.fee_amount is None
                or registration.paid_amount != registration.fee_amount
            ):
                return Response({
                    'detail': 'A matching amount, transaction reference, payment date and screenshot are required.',
                }, status=400)
            duplicate = InvestorTenderRegistration.objects.filter(
                utr_reference=registration.utr_reference,
                payment_status=InvestorTenderRegistration.PaymentStatus.APPROVED,
            ).exclude(pk=registration.pk).exists()
            if duplicate:
                return Response({'detail': 'This transaction reference was already approved.'}, status=409)
            registration.payment_status = InvestorTenderRegistration.PaymentStatus.APPROVED
            title = 'Tender registration approved'
            message = (
                f'Your registration for tender {registration.tender.tender_reference} is confirmed. '
                'You can now see Registered on the tender card.'
            )
        elif action == 'reject':
            registration.payment_status = InvestorTenderRegistration.PaymentStatus.REJECTED
            title = 'Tender registration payment rejected'
            message = f'Payment proof for tender {registration.tender.tender_reference} was rejected. Reason: {remarks}'
        else:
            registration.payment_status = InvestorTenderRegistration.PaymentStatus.RESUBMISSION_REQUIRED
            title = 'Tender registration payment correction required'
            message = (
                f'Please correct and resubmit payment proof for tender '
                f'{registration.tender.tender_reference}. Reason: {remarks}'
            )

        registration.payment_remarks = remarks
        registration.payment_updated_at = timezone.now()
        registration.save(update_fields=[
            'payment_status',
            'payment_remarks',
            'payment_updated_at',
        ])
        notify_recipient(
            registration.tender.organisation,
            registration.investor,
            title,
            message,
        )
        record_admin_action(
            request,
            f'investor_registration_payment_{action}',
            'InvestorTenderRegistration',
            registration.tender.tender_reference,
            InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING,
            registration.payment_status,
            remarks,
        )
        return Response(AdminInvestorRegistrationPaymentSerializer(
            registration,
            context={'request': request},
        ).data)


class InvestorRegistrationPaymentFileView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request, registration_id, field_name):
        if field_name not in {'payment_screenshot', 'receipt'}:
            return Response({'detail': 'Invalid payment file.'}, status=400)
        registration = InvestorTenderRegistration.objects.filter(pk=registration_id).first()
        if registration is None:
            return Response({'detail': 'Investor registration payment not found.'}, status=404)
        stored_file = getattr(registration, field_name)
        if not stored_file:
            return Response({'detail': 'Payment file not uploaded.'}, status=404)
        download = request.query_params.get('download') == '1'
        try:
            if stored_file.storage.exists(str(stored_file)):
                return FileResponse(stored_file.open('rb'), as_attachment=download)
        except (FileNotFoundError, OSError):
            logger.exception('Could not read local registration payment file for Admin.')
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
            logger.exception('Could not create a signed URL for Admin registration payment file.')
            return Response({'detail': 'Payment file is temporarily unavailable.'}, status=502)
        if signed_url:
            return HttpResponseRedirect(signed_url)
        return Response({'detail': 'Payment file is temporarily unavailable.'}, status=502)


class PaymentFeeView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def patch(self, request, payment_id):
        payment = TenderPayment.objects.select_for_update().select_related(
            'tender',
            'organisation',
            'organisation__owner',
        ).filter(pk=payment_id).first()
        if payment is None:
            return Response({'detail': 'Tender payment record not found.'}, status=404)
        if payment.has_payment_evidence() or payment.status != TenderPayment.Status.NOT_SUBMITTED:
            return Response({
                'detail': 'The publication fee is locked after the Organisation submits payment proof.',
            }, status=409)
        if payment.tender.status not in {
            Tender.Status.AWAITING_PAYMENT,
            Tender.Status.PAYMENT_REJECTED,
            Tender.Status.RESUBMISSION_REQUIRED,
        }:
            return Response({
                'detail': 'A publication fee can only be assigned while the tender is awaiting payment.',
            }, status=409)

        serializer = PaymentFeeUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amount = serializer.validated_data['amount']
        if payment.charge_amount == amount and payment.fee_override_amount == amount:
            return Response(AdminPaymentSerializer(
                payment,
                context={'request': request},
            ).data)
        previous_amount = payment.charge_amount if payment.has_assigned_fee() else ''
        if payment.charge_amount != amount or payment.fee_override_amount != amount:
            payment.charge_amount = amount
            payment.fee_override_amount = amount
            payment.save(update_fields=['charge_amount', 'fee_override_amount', 'updated_at'])

        message = (
            f'Admin assigned a publication fee of ₹{amount} for tender '
            f'{payment.tender.tender_reference}. Open Payment & Verification to continue.'
        )
        notify_recipient(
            payment.organisation,
            payment.organisation.owner,
            'Tender publication fee assigned',
            message,
        )
        record_admin_action(
            request,
            'organisation_tender_publication_fee_updated',
            'TenderPayment',
            payment.tender.tender_reference,
            str(previous_amount),
            str(amount),
            message,
        )
        return Response(AdminPaymentSerializer(payment, context={'request': request}).data)


class PaymentActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, payment_id):
        payment = TenderPayment.objects.select_for_update().select_related(
            'tender', 'organisation', 'organisation__owner',
        ).filter(pk=payment_id).first()
        if payment is None:
            return Response({'detail': 'Payment record not found.'}, status=404)
        action = request.data.get('action')
        remarks = request.data.get('remarks', '').strip()
        if action not in {'approve', 'reject', 'resubmission', 'hold'}:
            return Response({'detail': 'Invalid payment action.'}, status=400)
        if action == 'approve' and payment.status == TenderPayment.Status.APPROVED:
            return Response(AdminPaymentSerializer(
                payment,
                context={'request': request},
            ).data)
        if action in {'reject', 'resubmission', 'hold'} and not remarks:
            return Response({'detail': 'Remarks or rejection reason is required.'}, status=400)
        if payment.status in {'approved', 'rejected'}:
            return Response({'detail': 'This payment has already been completed.'}, status=409)

        previous_status = payment.status
        if action == 'approve':
            if not payment.utr_reference or not payment.payment_date or not payment.payment_screenshot:
                return Response({
                    'detail': 'A transaction reference, payment date and screenshot are required before approval.',
                }, status=400)
            try:
                submitted_amount = Decimal(str(payment.paid_amount or 0))
            except (InvalidOperation, ValueError):
                submitted_amount = Decimal('0')
            if submitted_amount <= 0:
                return Response({'detail': 'Submitted payment amount is missing or invalid.'}, status=400)
            if submitted_amount != payment.charge_amount:
                return Response({'detail': 'Submitted amount does not match the calculated publication fee.'}, status=409)
            if payment.utr_reference:
                duplicate = TenderPayment.objects.filter(
                    utr_reference=payment.utr_reference,
                    status='approved',
                ).exclude(pk=payment.pk).exists()
                if duplicate:
                    return Response({'detail': 'This UTR/reference was already approved for another payment.'}, status=409)
            new_status = 'approved'
            tender_status = Tender.Status.PUBLISHED
        elif action == 'reject':
            new_status = 'rejected'
            tender_status = Tender.Status.PAYMENT_REJECTED
        elif action == 'resubmission':
            new_status = 'resubmission_required'
            tender_status = Tender.Status.RESUBMISSION_REQUIRED
        else:
            new_status = 'verification_pending'
            tender_status = Tender.Status.PAYMENT_VERIFICATION_PENDING

        payment.status = new_status
        payment.remarks = remarks
        payment_fields = ['status', 'remarks', 'updated_at']
        if action == 'approve':
            payment.approved_charge_amount = payment.charge_amount
            payment_fields.append('approved_charge_amount')
        payment.save(update_fields=payment_fields)
        old_tender_status = payment.tender.status
        payment.tender.status = tender_status
        tender_update_fields = ['status', 'updated_at']
        if action == 'approve':
            payment.tender.publication_date = timezone.now()
            tender_update_fields.append('publication_date')
        payment.tender.save(update_fields=tender_update_fields)
        record_payment_history(payment, request.user, new_status, remarks)
        record_tender_status(payment.tender, request.user, old_tender_status, tender_status, remarks)
        record_admin_action(
            request,
            f'payment_{action}',
            'TenderPayment',
            payment.tender.tender_reference,
            previous_status,
            new_status,
            remarks,
        )
        if action == 'approve':
            ensure_tender_boq(payment.tender, actor=request.user)
            payment_approval = ApprovalRequest.objects.filter(
                request_type=ApprovalRequest.RequestType.TENDER_PAYMENT,
                reference_id=payment.tender.tender_reference,
            ).first()
            if payment_approval:
                set_approval_status(
                    request,
                    payment_approval,
                    ApprovalRequest.Status.APPROVED,
                    remarks,
                )
        notify_recipient(
            payment.organisation,
            payment.tender.created_by,
            'Payment verification update',
            f'Tender {payment.tender.tender_reference} payment status: {new_status}.'
            + (' The tender is now published and publicly visible.' if action == 'approve' else ''),
        )
        if action == 'approve':
            create_tender_document_version(
                payment.tender,
                TenderDocumentVersion.Source.PUBLICATION,
                actor=request.user,
            )
        return Response(AdminPaymentSerializer(payment).data)


class PublicationListView(generics.ListAPIView):
    serializer_class = AdminTenderSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = Tender.objects.select_related('organisation').filter(
            status__in=[
                Tender.Status.PAYMENT_APPROVED,
                Tender.Status.AWAITING_PUBLICATION_APPROVAL,
                Tender.Status.PUBLISHED,
            ]
        ).annotate(bid_count=Count('bids'))
        search = self.request.query_params.get('search')
        status_filter = self.request.query_params.get('status')
        if search:
            queryset = queryset.filter(
                Q(tender_reference__icontains=search) |
                Q(tender_title__icontains=search) |
                Q(organisation__organisation_name__icontains=search)
            )
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        return queryset.order_by('-updated_at')


class ApprovalListView(generics.ListAPIView):
    serializer_class = ApprovalRequestSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        return ApprovalRequest.objects.select_related(
            'submitted_by', 'subject_user', 'reviewed_by',
        ).exclude(
            request_type=ApprovalRequest.RequestType.TENDER_PAYMENT,
        ).order_by('-created_at')


class ApprovalActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, approval_id):
        approval = ApprovalRequest.objects.select_related(
            'submitted_by', 'subject_user',
        ).filter(pk=approval_id).first()
        if approval is None:
            return Response({'detail': 'Approval request not found.'}, status=404)
        if approval.request_type == ApprovalRequest.RequestType.TENDER_PAYMENT:
            return Response({'detail': 'Review payment submissions in Payment Verification.'}, status=409)
        new_status = request.data.get('status')
        remarks = request.data.get('remarks', '').strip()
        if new_status not in {'approved', 'rejected', 'resubmission_required', 'held', 'under_review'}:
            return Response({'detail': 'Invalid approval status.'}, status=400)
        if new_status in {'rejected', 'resubmission_required', 'held'} and not remarks:
            return Response({'detail': 'Remarks are required for this action.'}, status=400)
        if not set_approval_status(request, approval, new_status, remarks):
            return Response({'detail': 'This approval request is already completed.'}, status=409)
        record_admin_action(
            request,
            f'approval_{new_status}',
            'ApprovalRequest',
            approval.reference_id,
            approval.status,
            new_status,
            remarks,
        )
        return Response(ApprovalRequestSerializer(approval).data)


class ComplaintListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]
    from organisation.serializers import SupportTicketSerializer
    serializer_class = SupportTicketSerializer

    def get_queryset(self):
        queryset = SupportTicket.objects.select_related('organisation', 'organisation__owner', 'created_by')
        status_filter = self.request.query_params.get('status')
        category = self.request.query_params.get('category')
        search = self.request.query_params.get('search')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if category:
            queryset = queryset.filter(category=category)
        if search:
            queryset = queryset.filter(
                Q(subject__icontains=search) |
                Q(description__icontains=search)
            )
        return queryset.order_by('-created_at')


class ComplaintActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, complaint_id):
        complaint = SupportTicket.objects.select_related(
            'organisation', 'organisation__owner', 'created_by',
        ).filter(pk=complaint_id).first()
        if complaint is None:
            return Response({'detail': 'Complaint not found.'}, status=404)
        new_status = request.data.get('status')
        remarks = request.data.get('remarks', '').strip()
        allowed = {'open', 'in_progress', 'resolved', 'closed'}
        if new_status not in allowed:
            return Response({'detail': 'Invalid complaint status.'}, status=400)
        if new_status in {'resolved', 'closed'} and not remarks:
            return Response({'detail': 'Resolution remarks are required.'}, status=400)
        previous = complaint.status
        complaint.status = 'in_progress' if new_status == 'in_progress' else new_status
        complaint.save(update_fields=['status', 'updated_at'])
        record_admin_action(
            request,
            f'complaint_{complaint.status}',
            'SupportTicket',
            complaint.pk,
            previous,
            complaint.status,
            remarks,
        )
        notify_recipient(
            complaint.organisation,
            complaint.created_by,
            'Complaint status update',
            f'Complaint {complaint.pk} status changed to {complaint.status}.',
        )
        from organisation.serializers import SupportTicketSerializer
        return Response(SupportTicketSerializer(complaint).data)


class ReportView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        start = parse_date(request.query_params.get('start_date', '') or '')
        end = parse_date(request.query_params.get('end_date', '') or '')
        tenders = Tender.objects.all()
        payments = TenderPayment.objects.all()
        users = User.objects.all()
        complaints = SupportTicket.objects.all()
        if start:
            tenders = tenders.filter(created_at__date__gte=start)
            payments = payments.filter(submitted_at__date__gte=start)
            users = users.filter(date_joined__date__gte=start)
            complaints = complaints.filter(created_at__date__gte=start)
        if end:
            tenders = tenders.filter(created_at__date__lte=end)
            payments = payments.filter(submitted_at__date__lte=end)
            users = users.filter(date_joined__date__lte=end)
            complaints = complaints.filter(created_at__date__lte=end)
        return Response({
            'tender_report': list(tenders.values(
                'tender_reference', 'tender_title', 'status', 'work_category', 'estimated_value',
                'created_at', 'organisation__organisation_name',
            )),
            'organisation_report': list(users.filter(role=User.Role.ORGANISATION).values(
                'full_name', 'email', 'is_active', 'is_email_verified', 'date_joined',
            )),
            'investor_report': list(users.filter(role=User.Role.INVESTOR).values(
                'full_name', 'email', 'is_active', 'is_email_verified', 'date_joined',
            )),
            'payment_report': list(payments.values(
                'tender__tender_reference', 'organisation__organisation_name', 'charge_amount',
                'paid_amount', 'utr_reference', 'status', 'submitted_at',
            )),
            'complaint_report': list(complaints.values(
                'id', 'subject', 'category', 'status', 'created_at',
            )),
        })


class PlatformSettingListView(generics.ListCreateAPIView):
    serializer_class = PlatformSettingSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        return PlatformSetting.objects.order_by('key')

    def perform_create(self, serializer):
        setting = serializer.save(updated_by=self.request.user)
        record_admin_action(
            self.request,
            'platform_setting_updated',
            'PlatformSetting',
            setting.key,
            '',
            setting.value,
            setting.description,
        )


class PlatformSettingDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def patch(self, request, setting_id):
        setting = PlatformSetting.objects.filter(pk=setting_id).first()
        if setting is None:
            return Response({'detail': 'Setting not found.'}, status=404)
        serializer = PlatformSettingSerializer(setting, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        old_value = setting.value
        setting = serializer.save(updated_by=request.user)
        record_admin_action(
            request,
            'platform_setting_updated',
            'PlatformSetting',
            setting.key,
            old_value,
            setting.value,
            setting.description,
        )
        return Response(PlatformSettingSerializer(setting).data)


class InvestorRegistrationFeeScheduleView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        return Response({'bands': tender_fee_bands_payload()})

    @transaction.atomic
    def patch(self, request):
        serializer = TenderFeeScheduleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amounts = validate_tender_fee_amounts(serializer.validated_data['fees'])
        old_value = tender_fee_amounts_json(get_tender_fee_amounts())
        new_value = tender_fee_amounts_json(amounts)
        setting, _ = PlatformSetting.objects.get_or_create(
            key=INVESTOR_REGISTRATION_FEE_SETTING_KEY,
            defaults={
                'value': old_value,
                'description': 'Investor tender registration fee amounts by estimated-value band.',
            },
        )
        setting.value = new_value
        setting.description = 'Investor tender registration fee amounts by estimated-value band.'
        setting.updated_by = request.user
        setting.save(update_fields=['value', 'description', 'updated_by', 'updated_at'])
        record_admin_action(
            request,
            'investor_registration_fee_schedule_updated',
            'PlatformSetting',
            INVESTOR_REGISTRATION_FEE_SETTING_KEY,
            old_value,
            new_value,
            'Updated the estimated-value-based Investor registration fee schedule.',
        )
        return Response({'bands': tender_fee_bands_payload(amounts)})


class TenderPaymentConfigurationView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        configuration = get_tender_payment_configuration()
        return Response(TenderPaymentConfigurationSerializer(configuration).data)

    @transaction.atomic
    def patch(self, request):
        configuration = TenderPaymentConfiguration.objects.select_for_update().filter(pk=1).first()
        if configuration is None:
            configuration = get_tender_payment_configuration()
            configuration = TenderPaymentConfiguration.objects.select_for_update().get(pk=configuration.pk)

        serializer = TenderPaymentConfigurationSerializer(
            configuration,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        configuration = serializer.save(updated_by=request.user)

        record_admin_action(
            request,
            'tender_payment_configuration_updated',
            'TenderPaymentConfiguration',
            'all_tenders',
            '',
            '',
            'Updated enabled payment methods and shared payment instructions. Tender fees are assigned individually.',
        )
        return Response(TenderPaymentConfigurationSerializer(configuration).data)


class TenderPaymentQrView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]
    parser_classes = [MultiPartParser, FormParser]
    maximum_file_size = 5 * 1024 * 1024
    allowed_extensions = {'.png', '.jpg', '.jpeg', '.webp'}
    allowed_content_types = {'image/png', 'image/jpeg', 'image/webp'}

    def post(self, request):
        qr_file = request.FILES.get('qr')
        if qr_file is None:
            return Response({'detail': 'Select a QR image to upload.'}, status=400)
        extension = '.' + qr_file.name.rsplit('.', 1)[-1].lower() if '.' in qr_file.name else ''
        signature = qr_file.read(12)
        qr_file.seek(0)
        valid_signature = (
            (extension == '.png' and signature.startswith(b'\x89PNG\r\n\x1a\n'))
            or (extension in {'.jpg', '.jpeg'} and signature.startswith(b'\xff\xd8\xff'))
            or (
                extension == '.webp'
                and signature.startswith(b'RIFF')
                and signature[8:12] == b'WEBP'
            )
        )
        if (
            qr_file.size > self.maximum_file_size
            or extension not in self.allowed_extensions
            or qr_file.content_type not in self.allowed_content_types
            or not valid_signature
        ):
            return Response({
                'detail': 'Upload a PNG, JPG or WebP QR image up to 5 MB.',
            }, status=400)

        configuration = get_tender_payment_configuration()
        new_path = upload_supabase_private_file(qr_file, 'admin/tender-payment/upi-qr')
        if not new_path:
            return Response({
                'detail': 'Supabase Storage is not configured; the QR image was not saved.',
            }, status=503)

        old_path = configuration.upi_qr_storage_path
        configuration.upi_qr_storage_path = new_path
        configuration.updated_by = request.user
        configuration.save(update_fields=['upi_qr_storage_path', 'updated_by', 'updated_at'])
        record_admin_action(
            request,
            'tender_payment_qr_updated',
            'TenderPaymentConfiguration',
            'all_tenders',
            'configured' if old_path else '',
            'configured',
            'Updated the UPI QR image in private Supabase Storage.',
        )
        if old_path:
            transaction.on_commit(lambda: delete_supabase_file_after_commit(old_path))
        return Response(TenderPaymentConfigurationSerializer(configuration).data)

    def delete(self, request):
        configuration = get_tender_payment_configuration()
        old_path = configuration.upi_qr_storage_path
        if not old_path:
            return Response(TenderPaymentConfigurationSerializer(configuration).data)

        configuration.upi_qr_storage_path = ''
        configuration.updated_by = request.user
        configuration.save(update_fields=['upi_qr_storage_path', 'updated_by', 'updated_at'])
        record_admin_action(
            request,
            'tender_payment_qr_removed',
            'TenderPaymentConfiguration',
            'all_tenders',
            'configured',
            '',
            'Removed the UPI QR image from payment configuration.',
        )
        transaction.on_commit(lambda: delete_supabase_file_after_commit(old_path))
        return Response(TenderPaymentConfigurationSerializer(configuration).data)


def delete_supabase_file_after_commit(object_path):
    try:
        delete_supabase_private_file(object_path)
    except (OSError, RuntimeError, URLError) as error:
        logger.error('Failed to remove old Supabase payment QR object %s: %s', object_path, error)


class InvestorSupportListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get(self, request):
        support = InvestorSupportTicket.objects.select_related('investor').order_by('-created_at')
        status_filter = request.query_params.get('status')
        category = request.query_params.get('category')
        if status_filter:
            support = support.filter(status=status_filter)
        if category:
            support = support.filter(category=category)
        return Response([
            {
                'id': ticket.id,
                'investor_id': ticket.investor_id,
                'investor_name': ticket.investor.full_name,
                'investor_email': ticket.investor.email,
                'category': ticket.category,
                'subject': ticket.subject,
                'description': ticket.description,
                'status': ticket.status,
                'created_at': ticket.created_at,
            }
            for ticket in support
        ])


class InvestorSupportActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    @transaction.atomic
    def post(self, request, ticket_id):
        ticket = InvestorSupportTicket.objects.select_related('investor').filter(pk=ticket_id).first()
        if ticket is None:
            return Response({'detail': 'Support ticket not found.'}, status=404)
        new_status = str(request.data.get('status') or '').strip()
        remarks = str(request.data.get('remarks') or '').strip()
        if new_status == 'in_progress':
            new_status = InvestorSupportTicket.Status.UNDER_REVIEW
        allowed = {
            InvestorSupportTicket.Status.OPEN,
            InvestorSupportTicket.Status.ASSIGNED,
            InvestorSupportTicket.Status.UNDER_REVIEW,
            InvestorSupportTicket.Status.RESOLVED,
            InvestorSupportTicket.Status.CLOSED,
        }
        if new_status not in allowed:
            return Response({'detail': 'Invalid complaint status.'}, status=400)
        if new_status in {InvestorSupportTicket.Status.RESOLVED, InvestorSupportTicket.Status.CLOSED} and not remarks:
            return Response({'detail': 'Resolution remarks are required.'}, status=400)
        previous = ticket.status
        ticket.status = new_status
        ticket.save(update_fields=['status', 'updated_at'])
        record_admin_action(
            request,
            f'investor_complaint_{ticket.status}',
            'InvestorSupportTicket',
            ticket.pk,
            previous,
            ticket.status,
            remarks,
        )
        default_org = OrganisationProfile.objects.order_by('pk').first()
        if default_org is not None:
            notify_recipient(
                default_org,
                ticket.investor,
                'Support ticket update',
                f'Support ticket #{ticket.pk} status changed to {ticket.status.replace("_", " ")}.'
                + (f' Remarks: {remarks}' if remarks else ''),
            )
        return Response({
            'id': ticket.id,
            'investor_id': ticket.investor_id,
            'investor_name': ticket.investor.full_name,
            'investor_email': ticket.investor.email,
            'category': ticket.category,
            'subject': ticket.subject,
            'description': ticket.description,
            'status': ticket.status,
            'created_at': ticket.created_at,
        })


class AuditLogListView(generics.ListAPIView):
    serializer_class = AdminAuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = AdminAuditLog.objects.select_related('admin_user').all()
        action = self.request.query_params.get('action')
        entity_type = self.request.query_params.get('entity_type')
        search = self.request.query_params.get('search')
        if action:
            queryset = queryset.filter(action__icontains=action)
        if entity_type:
            queryset = queryset.filter(entity_type=entity_type)
        if search:
            queryset = queryset.filter(
                Q(entity_reference__icontains=search) |
                Q(admin_user__full_name__icontains=search) |
                Q(remarks__icontains=search)
            )
        return queryset.order_by('-created_at')
