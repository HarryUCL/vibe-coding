from django.urls import path

from .views import PartnerAvatarView, PartnerView

urlpatterns = [
    path("", PartnerView.as_view(), name="partner-detail"),
    path("avatar/", PartnerAvatarView.as_view(), name="partner-avatar"),
]
