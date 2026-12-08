from rest_framework import serializers

from apps.common.personalities import Personality, label_of

from .models import Partner


class PartnerCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=20, trim_whitespace=True)
    personality = serializers.ChoiceField(choices=Personality.choices)

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("名字不能为空")
        if len(value) > 20:
            raise serializers.ValidationError("名字最多 20 个字符")
        return value


class PartnerSerializer(serializers.ModelSerializer):
    personality_label = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Partner
        fields = (
            "id",
            "name",
            "personality",
            "personality_label",
            "avatar_url",
            "created_at",
        )
        read_only_fields = fields

    def get_personality_label(self, obj: Partner) -> str:
        return label_of(obj.personality)

    def get_avatar_url(self, obj: Partner) -> str:
        if not obj.avatar_url:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(obj.avatar_url) if request else obj.avatar_url
