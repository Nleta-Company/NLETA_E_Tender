from django.contrib import admin

from .models import (
    OrganisationProfile,
    Tender,
    TenderPayment,
    Bid,
    TechnicalEvaluation,
    TenderAward,
    Contract,
)

admin.site.register(OrganisationProfile)
admin.site.register(Tender)
admin.site.register(TenderPayment)
admin.site.register(Bid)
admin.site.register(TechnicalEvaluation)
admin.site.register(TenderAward)
admin.site.register(Contract)
