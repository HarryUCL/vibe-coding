from rest_framework import serializers

from apps.common.exceptions import ComfortError

from .models import User, username_validator


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(
        min_length=3, max_length=30, validators=[username_validator], trim_whitespace=True
    )
    password = serializers.CharField(
        min_length=6, max_length=64, trim_whitespace=False, write_only=True
    )

    def validate_username(self, value: str) -> str:
        if User.objects.filter(username__iexact=value).exists():
            # 冲突是最常见的报错，单独给一句贴合场景的女友口吻文案
            raise ComfortError("USERNAME_TAKEN", "username_taken", status_code=409)
        return value

    def validate_password(self, value: str) -> str:
        if value.isdigit():
            raise serializers.ValidationError("密码不能是纯数字")
        return value

    def create(self, validated_data: dict) -> User:
        return User.objects.create_user(
            username=validated_data["username"], password=validated_data["password"]
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=30, trim_whitespace=True)
    password = serializers.CharField(max_length=64, trim_whitespace=False, write_only=True)


class UserSerializer(serializers.ModelSerializer):
    has_partner = serializers.SerializerMethodField()
    partner_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "date_joined", "has_partner", "partner_id")
        read_only_fields = fields

    def get_has_partner(self, obj: User) -> bool:
        return getattr(obj, "partner", None) is not None

    def get_partner_id(self, obj: User) -> int | None:
        partner = getattr(obj, "partner", None)
        return partner.id if partner else None
