"""注册 / 登录 / 登出 / 当前用户。

安全要点：
- 密码只经 User.set_password（Django PBKDF2）落库，任何接口不回传密码字段
- 登录失败统一提示（不区分「用户不存在」与「密码错误」），避免账号枚举
"""
from django.contrib.auth import authenticate, login, logout
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.exceptions import ComfortError
from apps.common.responses import created, no_content, ok

from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


def _do_login(request, user) -> None:
    login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        _do_login(request, user)  # 注册即登录，直接进创建女友流程
        return created({"user": UserSerializer(user).data})


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request=request._request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            raise ComfortError("AUTH_FAILED", "auth_failed", status_code=401)
        _do_login(request, user)
        return ok({"user": UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request._request)
        return no_content()


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ok({"user": UserSerializer(request.user).data})


class SessionView(APIView):
    """登录态探测（匿名可访问）。

    前端启动时调用它决定进哪个页面。之所以不用 /me/：未登录时 /me/ 会返回 401，
    浏览器控制台会把 401 记成红色错误，干扰「无控制台报错」的验收。
    """

    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user if request.user.is_authenticated else None
        return ok(
            {
                "authenticated": user is not None,
                "user": UserSerializer(user).data if user else None,
            }
        )
