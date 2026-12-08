from django.urls import path

from . import views

urlpatterns = [
    # 聊天页面
    path('', views.index, name='index'),
    # API
    path('api/conversations/', views.conversation_list, name='conversation_list'),
    path('api/conversations/<int:conversation_id>/', views.conversation_detail, name='conversation_detail'),
    path('api/chat/', views.chat, name='chat'),
]
