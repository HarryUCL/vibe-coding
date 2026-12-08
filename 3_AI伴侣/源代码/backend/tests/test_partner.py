from django.core.files.uploadedfile import SimpleUploadedFile

from apps.common.error_copy import comfort
from apps.partners.models import Partner

from .base import BaseAPITestCase, png_upload


class PartnerTest(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.register()

    def test_create_partner_success(self):
        resp = self.create_partner(name="小雅", personality="gentle")
        self.assertEqual(resp.status_code, 201, resp.data)
        partner = resp.data["partner"]
        self.assertEqual(partner["name"], "小雅")
        self.assertEqual(partner["personality_label"], "温柔体贴")
        self.assertTrue(partner["avatar_url"].startswith("http"))
        self.assertTrue(Partner.objects.filter(user__username="alice").exists())

    def test_all_four_personalities_accepted(self):
        for idx, personality in enumerate(["gentle", "fiery", "sassy", "shy"]):
            with self.subTest(personality=personality):
                self.client.post("/api/auth/logout/")
                self.register(username=f"user{idx}")
                resp = self.create_partner(personality=personality)
                self.assertEqual(resp.status_code, 201, resp.data)

    def test_invalid_personality_rejected(self):
        resp = self.client.post(
            "/api/partner/",
            {"name": "小雅", "personality": "unknown", "avatar": png_upload()},
            format="multipart",
        )
        self.assertEqual(resp.status_code, 400)

    def test_name_too_long_rejected(self):
        resp = self.create_partner(name="名" * 21)
        self.assertEqual(resp.status_code, 400)

    def test_name_blank_rejected(self):
        resp = self.create_partner(name="   ")
        self.assertEqual(resp.status_code, 400)

    def test_second_partner_rejected(self):
        self.assertEqual(self.create_partner().status_code, 201)
        resp = self.create_partner(name="小甜")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "PARTNER_EXISTS")
        self.assertEqual(resp.data["message"], comfort("gentle", "partner_exists"))

    def test_avatar_over_2mb_rejected(self):
        big = SimpleUploadedFile("big.jpg", b"\xff\xd8\xff" + b"0" * (2 * 1024 * 1024), "image/jpeg")
        resp = self.client.post(
            "/api/partner/",
            {"name": "小雅", "personality": "gentle", "avatar": big},
            format="multipart",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "AVATAR_TOO_LARGE")

    def test_avatar_fake_extension_rejected(self):
        fake = SimpleUploadedFile("evil.png", b"GIF89a" + b"0" * 100, "image/png")
        resp = self.client.post(
            "/api/partner/",
            {"name": "小雅", "personality": "gentle", "avatar": fake},
            format="multipart",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "AVATAR_BAD_FORMAT")

    def test_get_partner_before_create_returns_no_partner(self):
        resp = self.client.get("/api/partner/")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["message"], comfort("gentle", "no_partner"))

    def test_avatar_reupload(self):
        self.create_partner()
        resp = self.client.post(
            "/api/partner/avatar/", {"avatar": png_upload("new.png")}, format="multipart"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["partner"]["avatar_url"].endswith(".png"))

    def test_me_exposes_partner_flag(self):
        self.create_partner()
        me = self.client.get("/api/auth/me/")
        self.assertTrue(me.data["user"]["has_partner"])
        self.assertIsNotNone(me.data["user"]["partner_id"])
