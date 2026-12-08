"""长期记忆查询接口：让用户看到「她记住了什么」，并可删除某条记忆。

强制 user 过滤 —— 用户只能看到/删除自己的记忆。
"""
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.exceptions import ComfortError
from apps.common.responses import no_content, ok

from .models import Memory
from .serializers import MemorySerializer


class MemoryListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Memory.objects.filter(user=request.user)
        try:
            limit = min(max(int(request.query_params.get("limit", 100)), 1), 300)
        except (TypeError, ValueError):
            limit = 100
        return ok(
            {
                "total": qs.count(),
                "memories": MemorySerializer(qs.order_by("-created_at")[:limit], many=True).data,
            }
        )


class MemoryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk: int):
        deleted, _ = Memory.objects.filter(pk=pk, user=request.user).delete()
        if not deleted:
            raise ComfortError("MEMORY_NOT_FOUND", "not_found", status_code=404)
        return no_content()
