from django.contrib import admin
from django.urls import include, path
from investor.views import PublicTenderBOQDownloadView, PublicTenderDetailView, PublicTenderListView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/public/tenders/', PublicTenderListView.as_view(), name='public-tender-list'),
    path(
        'api/public/tenders/<int:tender_id>/boq/download/',
        PublicTenderBOQDownloadView.as_view(),
        name='public-tender-boq-download',
    ),
    path('api/public/tenders/<int:tender_id>/', PublicTenderDetailView.as_view(), name='public-tender-detail'),
    path('api/auth/', include('accounts.urls')),
    path('api/organisation/', include('organisation.urls')),
    path('api/admin/', include('admin_panel.urls')),
    path('api/investor/', include('investor.urls')),
]
