from rest_framework import serializers
from decimal import Decimal
from rest_framework.reverse import reverse

from accounts.models import User
from investor.models import InvestorCompanyProfile, InvestorTenderRegistration
from organisation.models import (
    Corrigendum,
    OrganisationAuditLog,
    OrganisationProfile,
    TenderCancellation,
    Tender,
    TenderAttachment,
    TenderPayment,
)
from organisation.services import create_supabase_signed_url
from organisation.serializers import (
    CorrigendumSerializer as OrganisationCorrigendumSerializer,
    OrganisationDocumentSerializer,
    OrganisationProfileSerializer,
)
from .models import AdminAuditLog, ApprovalRequest, PlatformSetting, TenderPaymentConfiguration


class AdminUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'full_name', 'email', 'role', 'role_label', 'is_active',
            'is_email_verified', 'is_staff', 'date_joined',
        ]
        read_only_fields = ['id', 'role', 'role_label', 'is_email_verified', 'is_staff', 'date_joined']


class AdminInvestorSerializer(AdminUserSerializer):
    company_profile_status = serializers.SerializerMethodField()
    company_profile_completion = serializers.SerializerMethodField()

    class Meta(AdminUserSerializer.Meta):
        fields = AdminUserSerializer.Meta.fields + [
            'company_profile_status',
            'company_profile_completion',
        ]

    def get_company_profile_status(self, obj):
        profile = self._get_profile(obj)
        return profile.verification_status if profile else 'not_submitted'

    def get_company_profile_completion(self, obj):
        profile = self._get_profile(obj)
        return profile.completion_percentage() if profile else 0

    @staticmethod
    def _get_profile(obj):
        try:
            return obj.investor_profile
        except InvestorCompanyProfile.DoesNotExist:
            return None


class AdminOrganisationSerializer(serializers.ModelSerializer):
    owner = AdminUserSerializer(read_only=True)
    completion_percentage = serializers.SerializerMethodField()
    profile_details_completion = serializers.SerializerMethodField()
    supporting_documents_completion = serializers.SerializerMethodField()
    documents_complete = serializers.SerializerMethodField()
    documents_verified = serializers.SerializerMethodField()
    required_documents = serializers.SerializerMethodField()
    documents = OrganisationDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = OrganisationProfile
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'verification_status', 'created_at', 'updated_at']

    def get_completion_percentage(self, obj):
        return obj.completion_percentage()

    def get_profile_details_completion(self, obj):
        return obj.profile_details_completion_percentage()

    def get_supporting_documents_completion(self, obj):
        return obj.supporting_documents_completion_percentage()

    def get_documents_complete(self, obj):
        return obj.required_documents_complete()

    def get_documents_verified(self, obj):
        return obj.required_documents_verified()

    def get_required_documents(self, obj):
        return obj.required_documents_status()


class TenderFeeScheduleUpdateSerializer(serializers.Serializer):
    fees = serializers.ListField(
        child=serializers.DecimalField(
            max_digits=18,
            decimal_places=2,
            min_value=Decimal('0.01'),
        ),
        min_length=7,
        max_length=7,
    )


class AdminTenderSerializer(serializers.ModelSerializer):
    organisation_name = serializers.CharField(source='organisation.organisation_name', read_only=True)
    bid_count = serializers.IntegerField(source='bids.count', read_only=True)
    cancellation_requests = serializers.SerializerMethodField()

    class Meta:
        model = Tender
        fields = '__all__'
        read_only_fields = [
            'id', 'organisation', 'created_by', 'tender_reference', 'status',
            'created_at', 'updated_at', 'organisation_name', 'bid_count',
            'cancellation_requests',
        ]

    def get_cancellation_requests(self, obj):
        requests = obj.cancellation_requests.all()
        return AdminTenderCancellationSerializer(
            requests,
            many=True,
            context=self.context,
        ).data


class AdminTenderCancellationSerializer(serializers.ModelSerializer):
    requested_by_name = serializers.CharField(source='requested_by.full_name', read_only=True)
    supporting_document_url = serializers.SerializerMethodField()

    class Meta:
        model = TenderCancellation
        fields = [
            'id', 'status', 'reason', 'remarks', 'created_at', 'updated_at',
            'requested_by_name', 'supporting_document_url',
        ]
        read_only_fields = fields

    def get_supporting_document_url(self, obj):
        if not obj.supporting_document:
            return ''
        return reverse(
            'organisation-private-file',
            kwargs={
                'category': 'cancellation',
                'object_id': obj.pk,
                'field_name': 'supporting_document',
            },
            request=self.context.get('request'),
        )


class AdminCorrigendumSerializer(serializers.ModelSerializer):
    tender_reference = serializers.CharField(source='tender.tender_reference', read_only=True)
    tender_title = serializers.CharField(source='tender.tender_title', read_only=True)
    organisation_name = serializers.CharField(source='tender.organisation.organisation_name', read_only=True)
    creator_name = serializers.CharField(source='created_by.full_name', read_only=True)
    reviewed_by_name = serializers.CharField(source='reviewed_by.full_name', read_only=True, allow_null=True)
    amendment = serializers.SerializerMethodField()
    audit_trail = serializers.SerializerMethodField()
    notifications = serializers.SerializerMethodField()

    class Meta:
        model = Corrigendum
        fields = [
            'id', 'tender_reference', 'tender_title', 'organisation_name',
            'creator_name', 'amendment_number', 'issue_date', 'amendment_type',
            'reason', 'details', 'status', 'published_at', 'created_at',
            'reviewed_by_name', 'reviewed_at', 'review_remarks',
            'revised_bid_submission_deadline', 'amendment', 'audit_trail', 'notifications',
        ]
        read_only_fields = fields

    def get_amendment(self, obj):
        return OrganisationCorrigendumSerializer(
            obj,
            context=self.context,
        ).data

    def get_audit_trail(self, obj):
        logs = OrganisationAuditLog.objects.filter(
            related_object_type='Corrigendum',
            related_object_id=obj.pk,
        ).select_related('user').order_by('created_at')
        return [
            {
                'id': log.pk,
                'action': log.action,
                'actor': log.user.full_name,
                'summary': log.change_summary,
                'created_at': log.created_at,
            }
            for log in logs
        ]

    def get_notifications(self, obj):
        notifications = obj.notifications.filter(
            recipient__role=User.Role.INVESTOR,
        ).select_related('recipient').order_by('created_at')
        return {
            'generated_count': notifications.count(),
            'recipients': [
                {
                    'name': notification.recipient.full_name,
                    'created_at': notification.created_at,
                    'is_read': notification.is_read,
                }
                for notification in notifications
            ],
        }


class AdminTenderAttachmentSerializer(serializers.ModelSerializer):
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = TenderAttachment
        fields = ['id', 'title', 'category', 'uploaded_at', 'preview_url', 'download_url']
        read_only_fields = fields

    def get_preview_url(self, obj):
        return self._file_url(obj, inline=True)

    def get_download_url(self, obj):
        return self._file_url(obj, download=True)

    def _file_url(self, obj, inline=False, download=False):
        request = self.context.get('request')
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'tender-document',
                'object_id': obj.pk,
                'field_name': 'file',
            },
            request=request,
        )
        query = 'download=1' if download else 'inline=1' if inline else ''
        return f'{url}?{query}' if query else url


class AdminPaymentSerializer(serializers.ModelSerializer):
    tender_title = serializers.CharField(source='tender.tender_title', read_only=True)
    tender_reference = serializers.CharField(source='tender.tender_reference', read_only=True)
    organisation_name = serializers.CharField(source='organisation.organisation_name', read_only=True)
    organisation_email = serializers.EmailField(source='organisation.owner.email', read_only=True)
    charge_amount = serializers.SerializerMethodField()
    fee_assigned = serializers.SerializerMethodField()
    payment_screenshot_url = serializers.SerializerMethodField()
    payment_screenshot_download_url = serializers.SerializerMethodField()
    receipt_url = serializers.SerializerMethodField()
    receipt_download_url = serializers.SerializerMethodField()
    fee_locked = serializers.SerializerMethodField()

    class Meta:
        model = TenderPayment
        fields = [
            'id', 'tender', 'organisation', 'tender_title', 'tender_reference',
            'organisation_name', 'organisation_email', 'charge_amount',
            'fee_override_amount', 'fee_assigned', 'fee_locked',
            'approved_charge_amount', 'payment_method',
            'utr_reference', 'payment_date',
            'paid_amount', 'payment_screenshot_url', 'payment_screenshot_download_url',
            'receipt_url', 'receipt_download_url', 'remarks', 'status',
            'submitted_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'tender', 'organisation', 'tender_title', 'tender_reference',
            'organisation_name', 'organisation_email', 'charge_amount',
            'fee_override_amount', 'fee_assigned', 'fee_locked',
            'approved_charge_amount', 'payment_method',
            'payment_screenshot_url', 'payment_screenshot_download_url',
            'receipt_url', 'receipt_download_url',
            'submitted_at', 'updated_at',
        ]

    def get_fee_locked(self, obj):
        return obj.has_payment_evidence() or obj.status != TenderPayment.Status.NOT_SUBMITTED

    def get_fee_assigned(self, obj):
        return obj.has_assigned_fee()

    def get_charge_amount(self, obj):
        return obj.charge_amount if obj.has_assigned_fee() else None

    def get_payment_screenshot_url(self, obj):
        return self._private_file_url(obj, 'payment_screenshot')

    def get_payment_screenshot_download_url(self, obj):
        return self._private_file_url(obj, 'payment_screenshot', download=True)

    def get_receipt_url(self, obj):
        return self._private_file_url(obj, 'receipt')

    def get_receipt_download_url(self, obj):
        return self._private_file_url(obj, 'receipt', download=True)

    def _private_file_url(self, obj, field_name, download=False):
        if not getattr(obj, field_name):
            return ''
        request = self.context.get('request')
        category = 'payment-screenshot' if field_name == 'payment_screenshot' else 'payment-receipt'
        url = reverse(
            'organisation-private-file',
            kwargs={'category': category, 'object_id': obj.pk, 'field_name': field_name},
            request=request,
        )
        return f'{url}?{"download=1" if download else "inline=1"}'


class AdminInvestorRegistrationPaymentSerializer(serializers.ModelSerializer):
    tender = serializers.IntegerField(source='tender_id', read_only=True)
    tender_title = serializers.CharField(source='tender.tender_title', read_only=True)
    tender_reference = serializers.CharField(source='tender.tender_reference', read_only=True)
    opening_time = serializers.DateTimeField(source='tender.bid_submission_start', read_only=True)
    investor_name = serializers.CharField(source='investor.full_name', read_only=True)
    investor_email = serializers.EmailField(source='investor.email', read_only=True)
    fee_assigned = serializers.SerializerMethodField()
    fee_locked = serializers.SerializerMethodField()
    payment_screenshot_url = serializers.SerializerMethodField()
    payment_screenshot_download_url = serializers.SerializerMethodField()
    receipt_url = serializers.SerializerMethodField()
    receipt_download_url = serializers.SerializerMethodField()

    class Meta:
        model = InvestorTenderRegistration
        fields = [
            'id', 'tender', 'tender_title', 'tender_reference',
            'investor', 'investor_name', 'investor_email',
            'fee_amount', 'fee_assigned', 'fee_locked',
            'payment_status', 'payment_method', 'utr_reference',
            'payment_date', 'paid_amount',
            'payment_screenshot_url', 'payment_screenshot_download_url',
            'receipt_url', 'receipt_download_url',
            'payment_remarks', 'payment_submitted_at', 'payment_updated_at',
            'registered_at', 'opening_time',
        ]
        read_only_fields = fields

    def get_fee_assigned(self, obj):
        return obj.fee_amount is not None

    def get_fee_locked(self, obj):
        return bool(obj.payment_submitted_at or obj.payment_status in {
            InvestorTenderRegistration.PaymentStatus.SUBMITTED,
            InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING,
            InvestorTenderRegistration.PaymentStatus.APPROVED,
        })

    def get_payment_screenshot_url(self, obj):
        return self._file_url(obj, 'payment_screenshot')

    def get_payment_screenshot_download_url(self, obj):
        return self._file_url(obj, 'payment_screenshot', download=True)

    def get_receipt_url(self, obj):
        return self._file_url(obj, 'receipt')

    def get_receipt_download_url(self, obj):
        return self._file_url(obj, 'receipt', download=True)

    def _file_url(self, obj, field_name, download=False):
        if not getattr(obj, field_name):
            return ''
        request = self.context.get('request')
        url = reverse(
            'admin-investor-registration-payment-file',
            kwargs={'registration_id': obj.pk, 'field_name': field_name},
            request=request,
        )
        return f'{url}?{"download=1" if download else "inline=1"}'


class PaymentFeeUpdateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal('0.01'),
    )


class ApprovalRequestSerializer(serializers.ModelSerializer):
    submitted_name = serializers.CharField(source='submitted_by.full_name', read_only=True)
    subject_name = serializers.CharField(source='subject_user.full_name', read_only=True)

    class Meta:
        model = ApprovalRequest
        fields = '__all__'
        read_only_fields = [
            'id', 'submitted_by', 'subject_user', 'reference_id', 'reviewed_by',
            'reviewed_at', 'created_at', 'updated_at', 'submitted_name', 'subject_name',
        ]


class PlatformSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSetting
        fields = ['id', 'key', 'value', 'description', 'updated_at']
        read_only_fields = ['id', 'key', 'updated_at']


class TenderPaymentConfigurationSerializer(serializers.ModelSerializer):
    upi_qr_url = serializers.SerializerMethodField()
    upi_qr_error = serializers.SerializerMethodField()
    enabled_methods = serializers.ListField(
        child=serializers.ChoiceField(choices=TenderPayment.PaymentMethod.choices),
    )

    class Meta:
        model = TenderPaymentConfiguration
        fields = [
            'id', 'enabled_methods', 'upi_id', 'upi_qr_url', 'upi_qr_error',
            'bank_name', 'bank_branch', 'bank_account_number', 'bank_ifsc',
            'bank_micr', 'updated_at',
        ]
        read_only_fields = ['id', 'upi_qr_url', 'updated_at']

    def validate_enabled_methods(self, value):
        if not value:
            raise serializers.ValidationError('Enable at least one payment method.')
        if len(value) != len(set(value)):
            raise serializers.ValidationError('Payment methods cannot be duplicated.')
        return value

    def validate(self, attrs):
        instance = self.instance
        enabled_methods = attrs.get(
            'enabled_methods',
            instance.enabled_methods if instance else [],
        )
        errors = {}

        bank_methods = {
            TenderPayment.PaymentMethod.NEFT,
            TenderPayment.PaymentMethod.BANK_TRANSFER,
        }
        if bank_methods.intersection(enabled_methods):
            for field, label in (
                ('bank_name', 'Bank name'),
                ('bank_account_number', 'Account number'),
                ('bank_ifsc', 'IFSC'),
            ):
                value = attrs.get(field, getattr(instance, field, '') if instance else '')
                if not str(value or '').strip():
                    errors[field] = f'{label} is required for NEFT or bank transfer.'

        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def get_upi_qr_url(self, obj):
        if not obj.upi_qr_storage_path:
            return ''
        try:
            signed_url = create_supabase_signed_url(obj.upi_qr_storage_path, expires_seconds=900)
        except (OSError, RuntimeError) as error:
            self._upi_qr_error = str(error)
            return ''
        if not signed_url:
            self._upi_qr_error = 'Supabase Storage is not configured for the saved UPI QR code.'
            return ''
        self._upi_qr_error = ''
        return signed_url

    def get_upi_qr_error(self, obj):
        return getattr(self, '_upi_qr_error', '')


class AdminAuditLogSerializer(serializers.ModelSerializer):
    admin_name = serializers.CharField(source='admin_user.full_name', read_only=True)

    class Meta:
        model = AdminAuditLog
        fields = '__all__'
        read_only_fields = fields
