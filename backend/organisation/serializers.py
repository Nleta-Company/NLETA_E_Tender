import mimetypes
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from typing import Any

from rest_framework import serializers
from rest_framework.reverse import reverse

from .models import (
    Bid,
    BidClarification,
    BidClarificationHistory,
    Contract,
    ContractMilestone,
    Corrigendum,
    CorrigendumDocument,
    FinancialBid,
    FinancialBidEvaluationHistory,
    OrganisationNotification,
    OrganisationProfile,
    OrganisationDocument,
    ProgressRecord,
    SupportTicket,
    TechnicalEvaluation,
    Tender,
    TenderAttachment,
    TenderBOQ,
    TenderAward,
    TenderCancellation,
    TenderEquipment,
    TenderPayment,
    PaymentHistory,
    TenderCancellationHistory,
    TenderAwardHistory,
    ContractMilestone,
    ProgressRecord,
    BidDocument,
    SupportTicketHistory,
    OrganisationAuditLog,
)


class OrganisationDocumentSerializer(serializers.ModelSerializer):
    file_name = serializers.SerializerMethodField()
    file_type = serializers.SerializerMethodField()
    is_complete = serializers.SerializerMethodField()
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = OrganisationDocument
        fields = [
            'id', 'document_type', 'title', 'file_name', 'file_type', 'file_size', 'is_complete',
            'uploaded_at', 'verification_status', 'rejection_reason', 'is_exempt',
            'exemption_reason', 'preview_url', 'download_url',
        ]
        read_only_fields = fields

    def get_file_name(self, obj):
        if obj.is_exempt:
            return 'GSTIN Not Applicable declaration'
        return obj.original_filename

    def get_file_type(self, obj):
        if obj.file_type:
            return obj.file_type
        filename = obj.original_filename or (obj.file.name if obj.file else '')
        return mimetypes.guess_type(filename)[0] or ''

    def get_is_complete(self, obj):
        return any(
            item['document_type'] == obj.document_type and item['is_complete']
            for item in obj.profile.required_documents_status()
        )

    def get_preview_url(self, obj):
        if not obj.file:
            return ''
        return self._file_url(obj, inline=True)

    def get_download_url(self, obj):
        if not obj.file:
            return ''
        return self._file_url(obj, download=True)

    def _file_url(self, obj, inline=False, download=False):
        request = self.context.get('request')
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'profile-document',
                'object_id': obj.pk,
                'field_name': 'file',
            },
            request=request,
        )
        query = 'download=1' if download else 'inline=1' if inline else ''
        return f'{url}?{query}' if query else url


class OrganisationProfileSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    completion_percentage = serializers.SerializerMethodField()
    profile_details_completion = serializers.SerializerMethodField()
    supporting_documents_completion = serializers.SerializerMethodField()
    documents_complete = serializers.SerializerMethodField()
    documents_verified = serializers.SerializerMethodField()
    profile_complete = serializers.SerializerMethodField()
    gstin_exemption_allowed = serializers.SerializerMethodField()
    required_documents = serializers.SerializerMethodField()
    documents = OrganisationDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = OrganisationProfile
        fields = [
            'id', 'organisation_name', 'organisation_type', 'registration_number', 'pan', 'gstin',
            'registered_address', 'state', 'district', 'pin_code', 'authorised_representative',
            'designation', 'official_email', 'mobile_number', 'logo', 'logo_url', 'verification_status',
            'completion_percentage', 'profile_details_completion', 'supporting_documents_completion',
            'documents_complete', 'documents_verified', 'profile_complete', 'gstin_exemption_allowed',
            'required_documents', 'documents', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'logo', 'verification_status', 'created_at', 'updated_at']

    def get_completion_percentage(self, obj):
        return obj.completion_percentage()

    def get_logo_url(self, obj):
        if not obj.logo:
            return ''
        request = self.context.get('request')
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'profile',
                'object_id': obj.pk,
                'field_name': 'logo',
            },
            request=request,
        )
        return f'{url}?inline=1'

    def get_profile_details_completion(self, obj):
        return obj.profile_details_completion_percentage()

    def get_supporting_documents_completion(self, obj):
        return obj.supporting_documents_completion_percentage()

    def get_documents_complete(self, obj):
        return obj.required_documents_complete()

    def get_documents_verified(self, obj):
        return obj.required_documents_verified()

    def get_profile_complete(self, obj):
        return (
            obj.profile_details_completion_percentage() == 100
            and obj.required_documents_complete()
        )

    def get_gstin_exemption_allowed(self, obj):
        return obj.gstin_exemption_allowed()

    def get_required_documents(self, obj):
        return obj.required_documents_status()

class TenderEquipmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderEquipment
        fields = [
            'id', 'equipment_type', 'quantity', 'manufacturer', 'model', 'rated_capacity',
            'floors_stops', 'installation_year', 'machine_type', 'existing_condition', 'site_details',
        ]
        read_only_fields = ['id']


class TenderBOQItemSerializer(serializers.Serializer):
    section = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(max_length=1000)
    item_code = serializers.CharField(max_length=100, required=False, allow_blank=True)
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal('0.001'),
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(max_length=30, required=False, allow_blank=True)


class TenderBOQSerializer(serializers.ModelSerializer):
    items = TenderBOQItemSerializer(many=True, read_only=True)

    class Meta:
        model = TenderBOQ
        fields = ['id', 'contract_number', 'items', 'pricing_fields', 'finalized_at']
        read_only_fields = fields


class TenderAttachmentSerializer(serializers.ModelSerializer):
    preview_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    file_extension = serializers.SerializerMethodField()
    is_pdf = serializers.SerializerMethodField()

    class Meta:
        model = TenderAttachment
        fields = [
            'id', 'title', 'category', 'file', 'file_extension', 'is_pdf',
            'uploaded_at', 'preview_url', 'download_url',
        ]
        read_only_fields = ['id', 'file_extension', 'is_pdf', 'uploaded_at']

    def get_file_extension(self, obj):
        if not obj.file:
            return ''
        return PurePath(str(obj.file.name).replace('\\', '/')).suffix.lower()

    def get_is_pdf(self, obj):
        return self.get_file_extension(obj) == '.pdf'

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


class TenderSerializer(serializers.ModelSerializer):
    equipment = TenderEquipmentSerializer(many=True, required=False)
    attachments = serializers.SerializerMethodField()
    boq = serializers.SerializerMethodField()
    bid_count = serializers.SerializerMethodField()

    class Meta:
        model = Tender
        fields = '__all__'
        read_only_fields = [
            'id', 'organisation', 'created_by', 'tender_reference', 'status', 'created_at', 'updated_at',
        ]

    def get_attachments(self, obj):
        ordered = sorted(obj.attachments.all(), key=lambda item: item.pk)
        return TenderAttachmentSerializer(ordered, many=True, context=self.context).data

    def get_bid_count(self, obj):
        return obj.bids.count()

    def get_boq(self, obj):
        try:
            boq = obj.boq
        except TenderBOQ.DoesNotExist:
            return None
        data = dict(TenderBOQSerializer(boq).data)
        request = self.context.get('request')
        if request is not None:
            data['download_url'] = reverse(
                'organisation-tender-boq-download',
                kwargs={'tender_id': obj.pk},
                request=request,
            )
        return data

    def validate(self, attrs):
        bid_start = attrs.get('bid_submission_start')
        bid_deadline = attrs.get('bid_submission_deadline')
        technical_opening = attrs.get('technical_bid_opening')
        financial_opening = attrs.get('financial_bid_opening')
        if bid_start and bid_deadline and bid_deadline <= bid_start:
            raise serializers.ValidationError({'bid_submission_deadline': 'Bid submission deadline must be after bid submission start.'})
        if bid_deadline and technical_opening and technical_opening < bid_deadline:
            raise serializers.ValidationError({'technical_bid_opening': 'Technical bid opening cannot precede bid submission deadline.'})
        if technical_opening and financial_opening and financial_opening < technical_opening:
            raise serializers.ValidationError({'financial_bid_opening': 'Financial bid opening cannot precede technical bid opening.'})
        if 'payment_terms' in attrs:
            _validate_payment_schedule(attrs['payment_terms'])
        return attrs


def _validate_payment_schedule(value):
    lines = str(value or '').splitlines()
    if not lines or lines[0].strip() not in {'Milestone Based', 'Custom Payment Terms'}:
        return
    if len(lines) < 3 or lines[1].strip() not in {'Basis: percentage', 'Basis: amount'}:
        raise serializers.ValidationError({
            'payment_terms': 'Add at least one payment stage and choose percentage or fixed-amount basis.',
        })

    basis = lines[1].strip().split(':', 1)[1].strip()
    percentage_total = Decimal('0')
    for index, line in enumerate(lines[2:], start=1):
        prefix = f'Stage {index}: '
        if not line.startswith(prefix):
            raise serializers.ValidationError({
                'payment_terms': 'Each payment stage needs a description and a valid value.',
            })
        description, separator, raw_value = line[len(prefix):].rpartition(' | ')
        if not separator or not description.strip():
            raise serializers.ValidationError({
                'payment_terms': 'Each payment stage needs a description and a valid value.',
            })
        if basis == 'percentage':
            if not raw_value.endswith('%'):
                raise serializers.ValidationError({
                    'payment_terms': 'Percentage-based stages must use percentage values.',
                })
            numeric_value = raw_value[:-1]
        else:
            if not raw_value.startswith('INR '):
                raise serializers.ValidationError({
                    'payment_terms': 'Fixed-amount stages must use INR amounts.',
                })
            numeric_value = raw_value[4:]
        try:
            amount = Decimal(numeric_value)
        except InvalidOperation as exc:
            raise serializers.ValidationError({
                'payment_terms': 'Each payment stage must have a valid numeric value.',
            }) from exc
        if not amount.is_finite() or amount <= 0:
            raise serializers.ValidationError({
                'payment_terms': 'Each payment stage value must be greater than zero.',
            })
        if basis == 'percentage':
            percentage_total += amount

    if basis == 'percentage' and percentage_total != Decimal('100'):
        raise serializers.ValidationError({
            'payment_terms': 'Percentage-based payment stages must total exactly 100%.',
        })


class TenderPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderPayment
        fields = [
            'id', 'charge_amount', 'approved_charge_amount', 'payment_method',
            'utr_reference', 'payment_date', 'paid_amount',
            'payment_screenshot', 'receipt', 'remarks', 'status', 'submitted_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'charge_amount', 'approved_charge_amount', 'status',
            'submitted_at', 'updated_at',
        ]


class CorrigendumDocumentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = CorrigendumDocument
        fields = ['id', 'title', 'uploaded_at', 'download_url']
        read_only_fields = fields

    def get_download_url(self, obj):
        return reverse(
            'organisation-private-file',
            kwargs={
                'category': 'corrigendum-supporting-document',
                'object_id': obj.pk,
                'field_name': 'file',
            },
            request=self.context.get('request'),
        )


class CorrigendumSerializer(serializers.ModelSerializer):
    tender_reference = serializers.CharField(source='tender.tender_reference', read_only=True)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True)
    revised_document_url = serializers.SerializerMethodField()
    replaces_attachment = serializers.SerializerMethodField()
    supporting_documents = CorrigendumDocumentSerializer(many=True, read_only=True)
    notification_count = serializers.SerializerMethodField()
    reviewed_by_name = serializers.CharField(source='reviewed_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = Corrigendum
        fields = [
            'id', 'tender', 'tender_reference', 'created_by', 'created_by_name',
            'amendment_number', 'issue_date', 'amendment_type', 'reason', 'details',
            'deadline_change_explanation', 'revised_bid_submission_deadline',
            'revised_document_title', 'revised_document_url', 'replaces_attachment',
            'previous_values', 'new_values', 'status', 'published_at', 'created_at',
            'reviewed_by', 'reviewed_by_name', 'reviewed_at', 'review_remarks',
            'supporting_documents', 'notification_count',
        ]
        read_only_fields = fields

    def get_notification_count(self, obj):
        return obj.notifications.filter(recipient__role='investor').count()

    def get_revised_document_url(self, obj):
        if not obj.revised_document:
            return ''
        return reverse(
            'organisation-private-file',
            kwargs={
                'category': 'corrigendum',
                'object_id': obj.pk,
                'field_name': 'revised_document',
            },
            request=self.context.get('request'),
        )

    def get_replaces_attachment(self, obj):
        attachment = obj.replaces_attachment
        if attachment is None:
            return None
        return {
            'id': attachment.pk,
            'title': attachment.title,
            'category': attachment.category,
            'uploaded_at': attachment.uploaded_at,
            'download_url': reverse(
                'organisation-private-file',
                kwargs={
                    'category': 'tender-document',
                    'object_id': attachment.pk,
                    'field_name': 'file',
                },
                request=self.context.get('request'),
            ),
        }


class TenderCancellationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderCancellation
        fields = '__all__'
        read_only_fields = ['id', 'tender', 'requested_by', 'status', 'remarks', 'created_at', 'updated_at']


class BidSerializer(serializers.ModelSerializer):
    bidder_name = serializers.CharField(source='bidder.full_name', read_only=True)
    bidder_company_name = serializers.SerializerMethodField()
    bidder_profile_image_url = serializers.SerializerMethodField()
    company_verification_status = serializers.SerializerMethodField()
    application_data = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    technical_evaluation_status = serializers.SerializerMethodField()
    financial_bid_status = serializers.SerializerMethodField()
    registration_status = serializers.SerializerMethodField()
    required_documents_status = serializers.SerializerMethodField()
    clarification_status = serializers.SerializerMethodField()

    class Meta:
        model = Bid
        fields = [
            'id', 'bid_reference', 'bidder_name', 'bidder_company_name',
            'bidder_profile_image_url', 'company_verification_status',
            'registration_status', 'required_documents_status',
            'technical_evaluation_status', 'financial_bid_status', 'clarification_status',
            'submission_time', 'status', 'created_at', 'application_data', 'documents',
        ]

    def get_bidder_company_name(self, obj):
        profile = getattr(obj.bidder, 'investor_profile', None)
        return profile.legal_company_name if profile else ''

    def get_bidder_profile_image_url(self, obj):
        profile = getattr(obj.bidder, 'investor_profile', None)
        if not profile or not profile.profile_image:
            return ''
        request = self.context.get('request')
        url = reverse('investor-profile-image', request=request)
        return f'{url}?investor_id={obj.bidder_id}&bid_id={obj.pk}'

    def get_company_verification_status(self, obj):
        profile = getattr(obj.bidder, 'investor_profile', None)
        return profile.verification_status if profile else 'not_submitted'

    def get_application_data(self, obj):
        version = obj.submission_versions.filter(cover='application').order_by(
            '-version_number',
            '-submitted_at',
        ).first()
        return version.snapshot if version else {}

    def get_documents(self, obj):
        return BidDocumentSerializer(
            obj.documents.order_by('-uploaded_at'),
            many=True,
            context=self.context,
        ).data

    def get_technical_evaluation_status(self, obj):
        evaluations = getattr(obj, 'ordered_technical_evaluations', None)
        latest = evaluations[0] if evaluations else obj.technical_evaluations.order_by('-created_at').first()
        return latest.overall_status if latest else 'pending'

    def get_financial_bid_status(self, obj):
        try:
            financial = obj.financial_bid
        except FinancialBid.DoesNotExist:
            return 'not_submitted'
        if not financial.opened:
            return 'submitted'
        if financial.evaluation_status != FinancialBid.EvaluationStatus.PENDING:
            return financial.evaluation_status
        return 'opened'

    def get_registration_status(self, obj):
        from investor.models import InvestorTenderRegistration

        return InvestorTenderRegistration.objects.filter(
            investor_id=obj.bidder_id,
            tender_id=obj.tender_id,
        ).values_list('payment_status', flat=True).first() or 'not_registered'

    def get_required_documents_status(self, obj):
        documents = getattr(obj, 'prefetched_bid_documents', None)
        if documents is None:
            documents = list(obj.documents.all())
        submitted = {document.category for document in documents}
        required = [
            str(category).strip()
            for category in (obj.tender.required_documents or [])
            if str(category).strip()
        ]
        return [
            {
                'category': category,
                'status': 'submitted' if category in submitted else 'not_submitted',
            }
            for category in required
        ]

    def get_clarification_status(self, obj):
        clarifications = getattr(obj, 'prefetched_clarifications', None)
        if clarifications is None:
            clarifications = obj.clarifications.all()
        statuses = list(clarifications.values_list('status', flat=True)) if hasattr(clarifications, 'values_list') else [
            clarification.status for clarification in clarifications
        ]
        if any(value in {'open', 'further_review'} for value in statuses):
            return 'clarification_requested'
        if any(value == 'responded' for value in statuses):
            return 'responded'
        return 'none'


class TechnicalEvaluationSerializer(serializers.ModelSerializer):
    evaluator_name = serializers.CharField(source='evaluator.full_name', read_only=True)

    class Meta:
        model = TechnicalEvaluation
        fields = '__all__'
        read_only_fields = ['id', 'evaluator', 'created_at']


class BidClarificationHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.full_name', read_only=True)

    class Meta:
        model = BidClarificationHistory
        fields = ['id', 'event_type', 'status', 'remarks', 'changed_by_name', 'created_at']
        read_only_fields = fields


class BidClarificationSerializer(serializers.ModelSerializer):
    submitted_by_name = serializers.CharField(source='submitted_by.full_name', read_only=True)
    submitted_by_role = serializers.CharField(source='submitted_by.role', read_only=True)
    responded_by_name = serializers.CharField(source='responded_by.full_name', read_only=True, default='')
    history = BidClarificationHistorySerializer(many=True, read_only=True)
    attachment_preview_url = serializers.SerializerMethodField()
    attachment_download_url = serializers.SerializerMethodField()
    response_attachment_preview_url = serializers.SerializerMethodField()
    response_attachment_download_url = serializers.SerializerMethodField()

    class Meta:
        model = BidClarification
        fields = [
            'id', 'bid', 'submitted_by_name', 'submitted_by_role', 'query', 'status', 'deadline',
            'attachment_preview_url', 'attachment_download_url', 'response',
            'responded_by_name', 'responded_at', 'response_attachment_preview_url',
            'response_attachment_download_url', 'history', 'created_at',
        ]
        read_only_fields = fields

    def _file_url(self, obj, field_name, download=False):
        file_field = getattr(obj, field_name)
        if not file_field:
            return ''
        url = reverse(
            'organisation-private-file',
            kwargs={
                'category': 'clarification' if field_name == 'attachment' else 'clarification-response',
                'object_id': obj.pk,
                'field_name': field_name,
            },
            request=self.context.get('request'),
        )
        return f'{url}?{"download=1" if download else "inline=1"}'

    def get_attachment_preview_url(self, obj):
        return self._file_url(obj, 'attachment')

    def get_attachment_download_url(self, obj):
        return self._file_url(obj, 'attachment', download=True)

    def get_response_attachment_preview_url(self, obj):
        return self._file_url(obj, 'response_attachment')

    def get_response_attachment_download_url(self, obj):
        return self._file_url(obj, 'response_attachment', download=True)


class FinancialBidSerializer(serializers.ModelSerializer):
    bidder_name = serializers.CharField(source='bid.bidder.full_name', read_only=True)
    bidder_company_name = serializers.CharField(source='bid.bidder.investor_profile.legal_company_name', read_only=True, default='')

    class Meta:
        model = FinancialBid
        fields = [
            'id', 'bid', 'bidder_name', 'bidder_company_name', 'quoted_amount',
            'opened', 'opened_at', 'opened_by', 'evaluation_status',
            'evaluation_remarks', 'evaluated_by', 'evaluated_at',
            'remarks', 'created_at',
        ]
        read_only_fields = ['id', 'bid', 'opened', 'opened_at', 'created_at']


class FinancialBidEvaluationHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.full_name', read_only=True)

    class Meta:
        model = FinancialBidEvaluationHistory
        fields = ['id', 'status', 'remarks', 'changed_by_name', 'created_at']
        read_only_fields = fields


class TenderAwardSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderAward
        fields = '__all__'
        read_only_fields = ['id', 'tender', 'created_by', 'created_at']


class TenderAwardHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderAwardHistory
        fields = ['id', 'status', 'remarks', 'created_at']
        read_only_fields = fields


class ContractMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContractMilestone
        fields = '__all__'
        read_only_fields = ['id', 'contract', 'created_at']


class ProgressRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProgressRecord
        fields = '__all__'
        read_only_fields = ['id', 'contract', 'created_at']


class ContractSerializer(serializers.ModelSerializer):
    milestones = ContractMilestoneSerializer(many=True, read_only=True)
    progress_records = ProgressRecordSerializer(many=True, read_only=True)

    class Meta:
        model = Contract
        fields = [
            'id', 'tender', 'award', 'contract_number', 'start_date', 'end_date', 'contract_amount',
            'agreement_document', 'work_order', 'completion_status', 'completion_certificate',
            'milestones', 'progress_records', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'tender', 'award', 'created_at', 'updated_at']


class OrganisationNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganisationNotification
        fields = ['id', 'title', 'message', 'is_read', 'created_at', 'read_at']
        read_only_fields = ['id', 'title', 'message', 'created_at', 'read_at']


class SupportTicketSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportTicket
        fields = ['id', 'category', 'subject', 'description', 'attachment', 'status', 'created_at', 'updated_at']
        read_only_fields = ['id', 'status', 'created_at', 'updated_at']


class PaymentHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentHistory
        fields = ['id', 'status', 'remarks', 'created_at']
        read_only_fields = fields


class TenderCancellationHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TenderCancellationHistory
        fields = ['id', 'status', 'remarks', 'created_at']
        read_only_fields = fields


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


class SupportTicketHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportTicketHistory
        fields = ['id', 'status', 'remarks', 'created_at']
        read_only_fields = fields


class OrganisationAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganisationAuditLog
        fields = ['id', 'action', 'related_object_type', 'related_object_id', 'change_summary', 'created_at']
        read_only_fields = fields
