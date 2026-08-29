import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

from utils.helper import Helper
from .helper import AuthHelper
from user_manager.models import *
from utils.types import *
from rest_framework import permissions


class IsAuthenticated(authentication.BaseAuthentication):
    
    def authenticate_header(self, request):
        return "Invalid Token"
    
    def authenticate(self, request):
        try:
            token = request.META.get('HTTP_AUTHORIZATION')
            if not token:
                raise exceptions.AuthenticationFailed()
            token = token.split()[-1]
            try:
                payload = jwt.decode(token, settings.JWT_ACCESS_SECRET, 'HS256')
            except jwt.ExpiredSignatureError:
                raise exceptions.AuthenticationFailed()
            id = payload.get('id')
            user_type = payload.get('user_type')
            try:
                if user_type==UserType.EMPLOYEE:
                    user = Employee.objects.get(id=id)
                    user.is_owner = False
                elif user_type==UserType.OWNER:
                    user = Owner.objects.get(id=id)
                    user.is_owner = True
            except:
                raise exceptions.AuthenticationFailed()
            return (user, token)
        except:
            raise exceptions.AuthenticationFailed()


class GenericRoleBasedPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        request_type = AuthHelper.request_method_to_permission_type(request.method)
        if request.user.is_owner:
            permissions = request.user.get_permissions()
            functionality_type = Helper.get_functionality_type_verbose(view.functionality_type)
            permission_type = Helper.get_permission_type_verbose(request_type)
            return permissions.get(functionality_type, {}).get(f"can_{permission_type}", False)
        return request.user.role.permissions.filter(
                    functionality = view.functionality_type,
                    type=request_type
                ).exists()