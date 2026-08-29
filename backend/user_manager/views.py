from rest_framework.response import Response
from rest_framework import generics, permissions, status
from authentication.custom_auth import *
from .serializers import *
from .models import *
from utils.helper import Helper

class ProfileAPIView(generics.RetrieveUpdateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PROFILE

    def get_serializer_class(self):
        return BaseUserSerializer if self.request.user.is_owner else EmployeeProfileSerializer

    def get_object(self):
        return self.request.user


class AvailabilityAPIView(generics.ListCreateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.AVAILABILITY
    serializer_class = EmployeeAvailabilitySerializer
    lookup_field = 'id'

    def get_queryset(self):
        if not self.request.user.is_owner:
            return EmployeeAvailability.objects.filter(employee=self.request.user).order_by('day', 'start_time')
        else:
            return EmployeeAvailability.objects.filter(
                    employee__plant__id=Helper.get_plant_id(self.request)
                ).order_by('day', 'start_time')
            
    
    def post(self, request, *args, **kwargs):
        try:
            data = self.request.data
            availability = EmployeeAvailability.objects.create(
                employee = self.request.user,
                day = Helper.get_day_no(data.get('day')),
                start_time = data.get('start_time'),
                end_time = data.get('end_time')
            )
            serializer = self.serializer_class(availability, context={'request': self.request})
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        

class EmployeeAPIView(generics.ListCreateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.EMPLOYEE
    serializer_class = EmployeeProfileSerializer

    def get_queryset(self):
        return Employee.objects.filter(plant=Helper.get_plant_id(self.request))

    def create(self, request, *args, **kwargs):
        try:
            employee_type = Helper.get_employee_type_no(request.data.get('employee_type'))
            request.data['role'] = Role.objects.get(employee_type=employee_type).id
            request.data['plant'] = Helper.get_plant_id(request)
            # Compatibility alias
            request.data['branch'] = request.data['plant']
            return super().create(request, *args, **kwargs)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)