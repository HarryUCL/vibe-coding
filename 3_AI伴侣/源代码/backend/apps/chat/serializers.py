from rest_framework import serializers

from .models import Message, Session


class MessageSerializer(serializers.ModelSerializer):
    session_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Message
        fields = ("id", "session_id", "role", "content", "created_at")
        read_only_fields = fields


class SessionSerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ("id", "started_at", "last_active_at", "message_count")
        read_only_fields = fields

    def get_message_count(self, obj: Session) -> int:
        annotated = getattr(obj, "message_count", None)
        return annotated if annotated is not None else obj.messages.count()
