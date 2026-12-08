from django.urls import path

from .views import MessageListView, SendMessageView, SessionListCreateView, TaskStatusView

urlpatterns = [
    path("sessions/", SessionListCreateView.as_view(), name="chat-sessions"),
    path("sessions/<int:session_id>/messages/", MessageListView.as_view(), name="chat-messages"),
    path("messages/", SendMessageView.as_view(), name="chat-send-message"),
    path("messages/task/<str:task_id>/", TaskStatusView.as_view(), name="chat-task-status"),
]
