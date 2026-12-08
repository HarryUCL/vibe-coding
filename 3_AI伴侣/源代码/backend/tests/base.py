import base64

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

# 1x1 PNG（合法魔数，用于走通头像上传链路）
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def png_upload(name: str = "avatar.png") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, PNG_BYTES, content_type="image/png")


class ApiHelpers:
    """共用请求封装，避免每个用例重复拼 payload。"""

    client: APIClient

    def register(self, username="alice", password="Passw0rd!"):
        return self.client.post(
            "/api/auth/register/", {"username": username, "password": password}, format="json"
        )

    def login(self, username="alice", password="Passw0rd!"):
        return self.client.post(
            "/api/auth/login/", {"username": username, "password": password}, format="json"
        )

    def create_partner(self, name="小雅", personality="gentle"):
        return self.client.post(
            "/api/partner/",
            {"name": name, "personality": personality, "avatar": png_upload()},
            format="multipart",
        )

    def send_message(self, content="今天好累啊", session_id=None):
        payload = {"content": content}
        if session_id is not None:
            payload["session_id"] = session_id
        return self.client.post("/api/chat/messages/", payload, format="json")

    def poll(self, task_id):
        return self.client.get(f"/api/chat/messages/task/{task_id}/")

    def boot_user_with_partner(self, username="alice", personality="gentle"):
        self.register(username=username)
        self.create_partner(personality=personality)
        return self

    def reauth(self, username="alice"):
        self.client.post("/api/auth/logout/")
        return self.login(username=username)


class BaseAPITestCase(ApiHelpers, APITestCase):
    def setUp(self):
        self.client = APIClient()


class BaseTransactionAPITestCase(ApiHelpers, TransactionTestCase):
    """需要 on_commit 回调真实执行的场景（发消息→投递 Celery）用它。"""

    def setUp(self):
        self.client = APIClient()
