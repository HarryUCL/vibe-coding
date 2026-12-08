from functools import partial

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from apps.common.frontend import serve_asset, serve_index
from apps.common.views import ApiIndexView, HealthView

urlpatterns = [
    # API 索引（原根路径索引页，挪到 /api/，把 / 让给前端页面）
    path("api/", ApiIndexView.as_view(), name="api-index"),
    path("api/health/", HealthView.as_view(), name="health"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/partner/", include("apps.partners.urls")),
    path("api/chat/", include("apps.chat.urls")),
    path("api/memories/", include("apps.memories.urls")),
    # 前端 SPA（构建产物），放在最后避免抢占上面的 API 路由
    path("", serve_index, name="frontend"),
    path("js/<path:resource>", partial(serve_asset, prefix="js"), name="frontend-js"),
    path("css/<path:resource>", partial(serve_asset, prefix="css"), name="frontend-css"),
]

if settings.DEBUG:  # 生产由 Nginx 直接托管 /media/
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# 统一 JSON 化的兜底错误页（DRF 之外的路径），避免前端拿到 HTML 错误页
handler404 = "apps.common.views.json_404"
handler500 = "apps.common.views.json_500"
