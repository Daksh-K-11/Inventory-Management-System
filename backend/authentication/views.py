from rest_framework import generics, status, exceptions
from rest_framework.views import APIView
from django.contrib.auth.hashers import check_password
from rest_framework.response import Response
from .helper import AuthHelper
from utils.types import *
from .custom_auth import IsAuthenticated

class LoginAPIView(APIView):
    
    def post(self, request):
        try:
            mobile_no = request.data.get('mobile_no')
            password = request.data.get('password')

            if mobile_no and password:
                try:
                    user, user_type = AuthHelper.get_user(mobile_no)
                except:
                    return Response({'detail':"User Not Found"}, status=status.HTTP_404_NOT_FOUND)
                if user and check_password(password, user.password):
                    token = AuthHelper.generate_token(user, user_type)
                    response_data = {
                        "token" : token,
                        "user_type" : "owner" if user_type == UserType.OWNER else user.role.get_employee_type_display()
                    }
                    return Response(response_data, status=status.HTTP_200_OK)
            else:
                return Response({'detail':"Invalid Credentials"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(e)
            raise exceptions.ValidationError()


class ChangePasswordAPIView(APIView):
    authentication_classes=[IsAuthenticated]

    def patch(self, request):
        try:
            user = request.user
            current_password = request.data.get('current_password')
            if not check_password(current_password, user.password):
                return Response({"detail": "Wrong Password"}, status=status.HTTP_400_BAD_REQUEST)
            new_password = request.data.get('new_password')
            user.password=new_password
            user.save()
            return Response({'detail' : 'Successfully changed'}, status=status.HTTP_200_OK)
        except Exception as e:
            raise exceptions.ValidationError()


class PermissionsAPIView(APIView):
    authentication_classes = [IsAuthenticated]

    def get(self, request):
        return Response(request.user.get_permissions(), status=status.HTTP_200_OK)
        