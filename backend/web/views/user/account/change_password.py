"""Authenticated self-service password changes; credentials are never logged."""
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as PasswordValidationError
from django.utils import translation
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework import serializers
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView


class PasswordChangeInput(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False, max_length=128, write_only=True)
    new_password = serializers.CharField(trim_whitespace=False, min_length=8, max_length=128, write_only=True)
    confirm_password = serializers.CharField(trim_whitespace=False, max_length=128, write_only=True)


class PasswordChangeThrottle(UserRateThrottle):
    scope = 'password_change'
    rate = '5/min'


@method_decorator(sensitive_post_parameters('old_password', 'new_password', 'confirm_password'), name='dispatch')
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeThrottle]

    def throttled(self, request, wait):
        with translation.override('zh-hans'):
            raise Throttled(wait=wait, detail='操作过于频繁，请稍后再试。')

    def post(self, request):
        data = PasswordChangeInput(data=request.data)
        with translation.override('zh-hans'):
            if not data.is_valid():
                return Response({'detail': '请填写当前密码、8 至 128 位新密码及确认密码。'}, status=400)
        values = data.validated_data
        user = get_user_model().objects.get(pk=request.user.pk)
        if not user.check_password(values['old_password']):
            raise ValidationError({'detail': '当前密码不正确。'})
        if values['new_password'] != values['confirm_password']:
            raise ValidationError({'detail': '两次输入的新密码不一致。'})
        if user.check_password(values['new_password']):
            raise ValidationError({'detail': '新密码不能与当前密码相同。'})
        try:
            with translation.override('zh-hans'):
                password_validation.validate_password(values['new_password'], user=user)
        except PasswordValidationError as exc:
            raise ValidationError({'detail': ' '.join(exc.messages)})
        previous = user.password
        user.set_password(values['new_password'])
        # Compare-and-set prevents a concurrent change from being overwritten,
        # including on SQLite where select_for_update is not a row lock.
        changed = get_user_model().objects.filter(pk=user.pk, password=previous).update(password=user.password)
        if not changed:
            raise ValidationError({'detail': '密码状态已更新，请重新登录后操作。'})
        password_validation.password_changed(values['new_password'], user=user)
        response = Response({'result': 'success', 'detail': '密码已修改，请使用新密码重新登录。'})
        response.delete_cookie('refresh_token', samesite='lax')
        return response
