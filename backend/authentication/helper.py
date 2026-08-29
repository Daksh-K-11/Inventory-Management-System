from django.utils import timezone
from datetime import datetime
import jwt
from django.conf import settings
from user_manager.models import *
from utils.types import *

class AuthHelper:
    
    @staticmethod
    def generate_token(user, user_type):
        payload = {
            'id': user.id,
            'user_type': user_type,
            'exp': datetime.now() + timezone.timedelta(days=365),
            'iat': timezone.now()
        }
        token = jwt.encode(payload, settings.JWT_ACCESS_SECRET, algorithm='HS256')
        return token
    
    @staticmethod
    def get_user(mobile_no):
        try:
            user = Owner.objects.get(mobile_number=mobile_no)
            user_type = UserType.OWNER
        except Owner.DoesNotExist:
            user = Employee.objects.get(mobile_number=mobile_no)
            user_type = UserType.EMPLOYEE
        except Exception:
            raise Exception("User not Found")
        return (user, user_type)
    
    @staticmethod
    def request_method_to_permission_type(request_method):
        if request_method == 'GET':
            return PermissionType.READ
        elif request_method == 'POST':
            return PermissionType.CREATE
        elif request_method == 'DELETE':
            return PermissionType.DELETE
        else:
            return PermissionType.UPDATE