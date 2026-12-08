"""女友管理：创建（4 选 1 性格 + 命名 + 头像上传）、查询、换头像。

数据隔离：一切查询都以 request.user 为过滤条件，不做 id 直查。
"""
from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.exceptions import ComfortError
from apps.common.responses import created, ok
from apps.common.validators import validate_avatar

from .models import Partner
from .serializers import PartnerCreateSerializer, PartnerSerializer
from .storage import delete_avatar, save_avatar


class PartnerView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        partner = Partner.objects.filter(user=request.user).first()
        if partner is None:
            raise ComfortError("PARTNER_NOT_FOUND", "no_partner", status_code=404)
        return ok({"partner": PartnerSerializer(partner, context={"request": request}).data})

    def post(self, request):
        if Partner.objects.filter(user=request.user).exists():
            raise ComfortError("PARTNER_EXISTS", "partner_exists", status_code=409)

        serializer = PartnerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ext, data = validate_avatar(request.FILES.get("avatar"))  # 魔数 + 2MB 校验

        with transaction.atomic():
            try:
                avatar_url = save_avatar(request.user.id, ext, data)
            except OSError as exc:
                raise ComfortError("AVATAR_SAVE_FAILED", "upload_failed") from exc

            partner = Partner.objects.create(
                user=request.user,
                name=serializer.validated_data["name"],
                personality=serializer.validated_data["personality"],
                avatar_url=avatar_url,
            )

        return created({"partner": PartnerSerializer(partner, context={"request": request}).data})


class PartnerAvatarView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        partner = Partner.objects.filter(user=request.user).first()
        if partner is None:
            raise ComfortError("PARTNER_NOT_FOUND", "no_partner", status_code=404)

        ext, data = validate_avatar(request.FILES.get("avatar"))
        try:
            new_url = save_avatar(request.user.id, ext, data)
        except OSError as exc:
            raise ComfortError("AVATAR_SAVE_FAILED", "upload_failed") from exc

        old_url = partner.avatar_url
        partner.avatar_url = new_url
        partner.save(update_fields=["avatar_url", "updated_at"])
        delete_avatar(old_url)

        return ok({"partner": PartnerSerializer(partner, context={"request": request}).data})
