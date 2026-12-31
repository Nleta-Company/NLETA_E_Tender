import re
from pathlib import PurePath

from django.utils import timezone
from rest_framework import serializers
from rest_framework.reverse import reverse

from organisation.models import Tender, TenderAttachment, BidDocument, FinancialBid, TenderAward, TenderBOQ
from organisation.serializers import TenderBOQSerializer
from organisation.boq import serialize_tender_boq_sheet
from .models import (
    REQUIRED_PROFILE_FIELDS,
    InvestorCompanyProfile,
    InvestorDocument,
    InvestorSavedTender,
)


class InvestorProfileSerializer(serializers.ModelSerializer):
    has_profile_image = serializers.SerializerMethodField()
    profile_image_url = serializers.SerializerMethodField()
    completion_percentage = serializers.SerializerMethodField()
    missing_company_information = serializers.SerializerMethodField()
    required_documents = serializers.SerializerMethodField()
    missing_documents = serializers.SerializerMethodField()
    pending_documents = serializers.SerializerMethodField()
    rejected_documents = serializers.SerializerMethodField()

    class Meta:
        model = InvestorCompanyProfile
        fields = [
            'id', 'legal_company_name', 'business_type', 'registration_number',
            'registered_address', 'office_address', 'state', 'district', 'city', 'pin_code',
            'company_email', 'contact_number', 'authorised_representative', 'designation',
            'gst_number', 'pan_number', 'business_categories', 'service_locations',
            'technical_capabilities', 'previous_experience', 'relevant_certifications',
            'has_profile_image', 'profile_image_url',
            'verification_status', 'verification_remarks', 'completion_percentage',
            'missing_company_information', 'required_documents', 'missing_documents',
            'pending_documents', 'rejected_documents',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'verification_status', 'verification_remarks',
            'has_profile_image', 'profile_image_url', 'completion_percentage',
            'created_at', 'updated_at',
        ]

    def get_has_profile_image(self, obj):
        return bool(obj.profile_image)

    def get_profile_image_url(self, obj):
        if not obj.profile_image:
            return ''
        request = self.context.get('request')
        url = reverse('investor-profile-image', request=request)
        if request and (
            getattr(request.user, 'role', None) == 'admin'
            or getattr(request.user, 'is_superuser', False)
        ):
            return f'{url}?investor_id={obj.owner_id}'
        return url

    def get_completion_percentage(self, obj):
        return obj.completion_percentage()

    def get_missing_company_information(self, obj):
        return obj.missing_company_information()

    def get_required_documents(self, obj):
        return obj.required_documents_status()

    def get_missing_documents(self, obj):
        return obj.missing_documents()

    def get_pending_documents(self, obj):
        return obj.pending_documents()

    def get_rejected_documents(self, obj):
        return obj.rejected_documents()

    def to_internal_value(self, data):
        if self.partial and self.instance:
            data = data.copy()
            for field_name in self.fields:
                field = self.fields[field_name]
                if field.read_only or field_name not in data:
                    continue
                value = data[field_name]
                current_value = getattr(self.instance, field_name, None)
                if isinstance(value, str) and not value.strip() and current_value:
                    data.pop(field_name)
        return super().to_internal_value(data)

    def validate_pan_number(self, value):
        value = value.strip().upper()
        if value and not re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]', value):
            raise serializers.ValidationError('Enter a valid 10-character PAN.')
        return value

    def validate_gst_number(self, value):
        value = value.strip().upper()
        if value and not re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]', value):
            raise serializers.ValidationError('Enter a valid 15-character GSTIN.')
        return value

    def validate_pin_code(self, value):
        value = value.strip()
        if value and not re.fullmatch(r'[1-9][0-9]{5}', value):
            raise serializers.ValidationError('Enter a valid 6-digit Indian PIN code.')
        return value

    def update(self, instance, validated_data):
        changed_requirements = {
            field_name for field_name, _ in REQUIRED_PROFILE_FIELDS
        } | {'gst_number'}
        requirements_changed = any(
            getattr(instance, field_name) != validated_data.get(field_name, getattr(instance, field_name))
            for field_name in changed_requirements
        )
        profile = super().update(instance, validated_data)
        if requirements_changed and profile.verification_status in {
            InvestorCompanyProfile.VerificationStatus.VERIFIED,
            InvestorCompanyProfile.VerificationStatus.REJECTED,
            InvestorCompanyProfile.VerificationStatus.RESUBMISSION_REQUIRED,
        }:
            profile.verification_status = InvestorCompanyProfile.VerificationStatus.PENDING
            profile.verification_remarks = 'Company details changed and require Admin review.'
            profile.save(update_fields=['verification_status', 'verification_remarks', 'updated_at'])
        return profile


class InvestorDocumentSerializer(serializers.ModelSerializer):
    file_name = serializers.CharField(source='original_filename', read_only=True)
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    reviewed_by_name = serializers.CharField(source='reviewed_by.full_name', read_only=True, default='')

    class Meta:
        model = InvestorDocument
        fields = [
            'id', 'document_type', 'title', 'file_name', 'file_type', 'file_size',
            'expiry_date', 'status', 'remarks', 'reviewed_by_name', 'reviewed_at',
            'is_current', 'replaces', 'uploaded_at', 'preview_url', 'download_url',
        ]
        read_only_fields = fields

    def get_preview_url(self, obj):
        return self._file_url(obj, inline=True) if obj.file else ''

    def get_download_url(self, obj):
        return self._file_url(obj, download=True) if obj.file else ''

    def _file_url(self, obj, inline=False, download=False):
        request = self.context.get('request')
        url = reverse(
            'investor-private-file',
            kwargs={'document_id': obj.pk},
            request=request,
        )
        query = 'download=1' if download else 'inline=1' if inline else ''
        return f'{url}?{query}' if query else url


class InvestorDocumentUploadSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=InvestorDocument.DocumentType.choices)
    title = serializers.CharField(max_length=200)
    file = serializers.FileField(write_only=True)
    expiry_date = serializers.DateField(required=False, allow_null=True)


class PublicTenderSerializer(serializers.ModelSerializer):
    organisation_name = serializers.CharField(source='organisation.organisation_name', read_only=True)
    organisation_district = serializers.CharField(source='organisation.district', read_only=True)
    organisation_state = serializers.CharField(source='organisation.state', read_only=True)
    organisation_logo_url = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()
    boq = serializers.SerializerMethodField()
    bid_count = serializers.SerializerMethodField()
    phase = serializers.SerializerMethodField()
    is_registered = serializers.SerializerMethodField()
    has_applied = serializers.SerializerMethodField()
    has_application_draft = serializers.SerializerMethodField()
    is_saved = serializers.SerializerMethodField()
    registration_payment_status = serializers.SerializerMethodField()
    registration_fee_amount = serializers.SerializerMethodField()

    class Meta:
        model = Tender
        fields = [
            'id', 'tender_reference', 'tender_title', 'organisation_name', 'organisation_district', 'organisation_state', 'organisation_logo_url', 'work_category',
            'tender_type', 'description', 'project_name', 'project_location', 'site_address',
            'detailed_work_description', 'technical_specifications', 'safety_requirements',
            'performance_requirements', 'inspection_requirements', 'special_conditions',
            'minimum_experience', 'similar_work_experience', 'required_licences',
            'technical_manpower', 'required_certifications', 'financial_eligibility',
            'other_eligibility', 'estimated_value', 'tender_fee', 'emd_amount',
            'emd_exemption_conditions', 'contract_duration', 'payment_terms',
            'applicable_taxes', 'commercial_conditions', 'bid_submission_start', 'bid_submission_deadline',
            'clarification_deadline', 'general_terms', 'contract_conditions', 'warranty',
            'penalties', 'delay_conditions', 'safety_responsibilities', 'status',
            'publication_date', 'required_documents', 'attachments', 'bid_count', 'created_at', 'updated_at',
            'phase', 'is_registered', 'has_applied', 'is_saved',
            'has_application_draft', 'registration_payment_status', 'registration_fee_amount',
            'boq',
        ]

    def get_attachments(self, obj):
        ordered = sorted(obj.attachments.all(), key=lambda item: item.pk)
        return PublicTenderAttachmentSerializer(ordered, many=True, context=self.context).data

    def get_bid_count(self, obj):
        return obj.bids.count()

    def get_phase(self, obj):
        try:
            award = obj.award
        except TenderAward.DoesNotExist:
            award = None
        if award and award.status == TenderAward.Status.AWARD_APPROVED:
            return 'result'
        if obj.status in {Tender.Status.CLOSED, Tender.Status.AWARDED}:
            return 'result_pending'

        now = timezone.now()
        if obj.bid_submission_deadline and now >= obj.bid_submission_deadline:
            return 'result_pending'
        if obj.bid_submission_start and now < obj.bid_submission_start:
            return 'upcoming'
        return 'open'

    def get_is_registered(self, obj):
        return bool(getattr(obj, 'is_registered', False))

    def get_has_applied(self, obj):
        return bool(getattr(obj, 'has_applied', False))

    def get_has_application_draft(self, obj):
        return bool(getattr(obj, 'has_application_draft', False))

    def get_is_saved(self, obj):
        return bool(getattr(obj, 'is_saved', False))

    def get_registration_payment_status(self, obj):
        return getattr(obj, 'registration_payment_status', '') or ''

    def get_registration_fee_amount(self, obj):
        amount = getattr(obj, 'registration_fee_amount', None)
        return str(amount) if amount is not None else None

    def get_boq(self, obj):
        try:
            boq = obj.boq
        except TenderBOQ.DoesNotExist:
            return None
        data = dict(TenderBOQSerializer(boq).data)
        data['download_url'] = reverse(
            'public-tender-boq-download',
            kwargs={'tender_id': obj.pk},
            request=self.context.get('request'),
        )
        if self.context.get('include_boq_sheet'):
            data['sheet'] = serialize_tender_boq_sheet(obj, boq)
        return data

    def get_organisation_logo_url(self, obj):
        if not obj.organisation.logo:
            return ''
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'profile',
                'object_id': obj.organisation_id,
                'field_name': 'logo',
            },
            request=self.context.get('request'),
        )
        return f'{url}?inline=1'


class PublicTenderAttachmentSerializer(serializers.ModelSerializer):
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    file_extension = serializers.SerializerMethodField()
    is_pdf = serializers.SerializerMethodField()

    class Meta:
        model = TenderAttachment
        fields = [
            'id', 'title', 'category', 'file_extension', 'is_pdf',
            'uploaded_at', 'preview_url', 'download_url',
        ]
        read_only_fields = fields

    def get_file_extension(self, obj):
        if not obj.file:
            return ''
        return PurePath(str(obj.file.name).replace('\\', '/')).suffix.lower()

    def get_is_pdf(self, obj):
        return self.get_file_extension(obj) == '.pdf'

    def _file_url(self, obj, query):
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'tender-document',
                'object_id': obj.pk,
                'field_name': 'file',
            },
            request=self.context.get('request'),
        )
        return f'{url}?{query}'

    def get_preview_url(self, obj):
        return self._file_url(obj, 'inline=1') if obj.file else ''

    def get_download_url(self, obj):
        return self._file_url(obj, 'download=1') if obj.file else ''


class SavedTenderSerializer(serializers.ModelSerializer):
    tender = PublicTenderSerializer(read_only=True)

    class Meta:
        model = InvestorSavedTender
        fields = ['id', 'tender', 'created_at']
        read_only_fields = ['id', 'created_at']


class BidDocumentSerializer(serializers.ModelSerializer):
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = BidDocument
        fields = ['id', 'title', 'category', 'file', 'uploaded_at', 'preview_url', 'download_url']
        read_only_fields = ['id', 'uploaded_at', 'preview_url', 'download_url']
        extra_kwargs = {'file': {'write_only': True}}

    def _file_url(self, obj, query):
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'bid-document',
                'object_id': obj.pk,
                'field_name': 'file',
            },
            request=self.context.get('request'),
        )
        return f'{url}?{query}' if query else url

    def get_preview_url(self, obj):
        return self._file_url(obj, 'inline=1')

    def get_download_url(self, obj):
        return self._file_url(obj, 'download=1')


class FinancialBidSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialBid
        fields = ['id', 'quoted_amount', 'opened', 'opened_at', 'remarks', 'created_at']
        read_only_fields = ['id', 'opened', 'opened_at', 'created_at']


