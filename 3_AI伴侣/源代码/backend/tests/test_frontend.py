"""前端托管与 API 索引的连通性测试。

目的：保证「打开 http://127.0.0.1:8000/ 能看到页面」不会因为路径配置变化而静默失效。
构建产物不存在时（全新 clone 未执行 npm run build）应返回 503 友好提示而不是 404。
"""
from pathlib import Path

from django.conf import settings

from .base import BaseAPITestCase


class FrontendServingTest(BaseAPITestCase):
    def test_root_serves_spa_or_build_hint(self):
        resp = self.client.get("/")
        self.assertIn(resp.status_code, (200, 503))
        self.assertIn("text/html", resp["Content-Type"])

    def test_api_index_lists_endpoints(self):
        resp = self.client.get("/api/")
        self.assertEqual(resp.status_code, 200)
        paths = {item["path"] for item in resp.data["endpoints"]}
        self.assertIn("/api/chat/messages/", paths)
        self.assertIn("/api/partner/", paths)

    def test_asset_served_with_correct_content_type(self):
        if not (Path(settings.FRONTEND_DIST_DIR) / "js" / "app.js").is_file():
            self.skipTest("前端未构建，跳过静态资源断言")
        resp = self.client.get("/js/app.js")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("javascript", resp["Content-Type"])

    def test_asset_path_traversal_blocked(self):
        resp = self.client.get("/js/%2e%2e%2f%2e%2e%2fmanage.py")
        self.assertEqual(resp.status_code, 404)

    def test_unknown_asset_returns_404(self):
        self.assertEqual(self.client.get("/js/nope.js").status_code, 404)
