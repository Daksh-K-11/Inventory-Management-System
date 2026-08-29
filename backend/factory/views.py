from rest_framework.response import Response
from rest_framework.views import APIView
from datetime import date, datetime, timedelta
from django.utils.timezone import now
from rest_framework import generics, status
from authentication.custom_auth import *
from utils.helper import Helper
from django.db.models import Q, F
from .serializers import *
from .models import *
import google.generativeai as genai
from inventory.models import RawMaterial, QRCode

model = genai.GenerativeModel('gemini-2.5-flash')

class ChatBotAPIView(APIView):
    authentication_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            # Get the user's query from request parameters
            query = request.query_params.get('query')
            
            # Fetch the latest RawMaterial data from the database
            rawmaterial = list(RawMaterial.objects.all().values())
            product = list(QRCode.objects.all().values())
            
            # Convert the database data to a string format. You may customize this formatting as needed.
            raw_materials_text = f"Latest RawMaterial Data: {rawmaterial}"
            product_text = f"Latest Product Data: {product}"

            context_data = f"{raw_materials_text}\n\n{product_text}"
            
            # Combine the user's query and the database context, and add an instruction for plain text response.
            full_query = f"{query}\n\n{context_data}\n\nrespond without bold or italic or extra text formatting"
            
            # Generate the response using the Gemini model
            response_text = model.generate_content(full_query).text
            
            # Return the response as JSON
            return Response({'Response': response_text}, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PlantAPIView(generics.ListCreateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = PlantOnlySerializer
    functionality_type = FunctionalityType.BRANCH

    def get_queryset(self):
        user = self.request.user
        if user.is_owner:
            return Plant.objects.filter(factory=user.factory)
        return Plant.objects.filter(id=user.plant.id)
    
    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        factory = queryset[0].factory
        factory_serializer = FactoryWithOwnerSerializer(factory)
        plant_serializer = self.get_serializer(queryset, many=True)
        response_data = {
            "factory" : factory_serializer.data,
            "plants" : plant_serializer.data,
            # Compatibility aliases
            "restaurant": factory_serializer.data,
            "branches": plant_serializer.data,
        }
        return Response(response_data, status=status.HTTP_200_OK)
    
    def create(self, request, *args, **kwargs):
        try:
            Plant.objects.create(
                factory = request.user.factory,
                photo = request.FILES.get('photo'),
                location = request.data.get('location'),
                address = request.data.get('address'),
                contact_number = request.data.get('contact_number')
            )
            return Response({'detail': 'Success'}, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    

class ShiftAPIView(generics.ListCreateAPIView, generics.UpdateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = ShiftSerializer
    functionality_type = FunctionalityType.SHIFT
    lookup_field = 'id'

    def get_queryset(self):
        return Shift.objects.filter(plant=Helper.get_plant_id(self.request)).order_by('day', 'start_time')
    
    def create(self, request, *args, **kwargs):
        request.data['plant']=Helper.get_plant_id(request)
        request.data['day']=Helper.get_day_no(request.data['day'])
        return super().create(request, *args, **kwargs)
        
    def update(self, request, *args, **kwargs):
        day = request.data.get('day')
        if day:
            request.data['day'] = Helper.get_day_no(day)
        return super().update(request, *args, **kwargs)


class EmployeeRequirementAPIView(generics.ListAPIView, generics.UpdateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = EmployeeRequirementSerializer
    functionality_type = FunctionalityType.EMP_REQUIREMENT
    lookup_field = 'id'

    def get_queryset(self):
        if self.request.method == 'GET':
            return EmployeeRequirement.objects.filter(shift__id=self.kwargs.get('id'))
        return EmployeeRequirement.objects.all()


class EmployeePayAPIView(generics.ListAPIView, generics.UpdateAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = EmployeePaySerializer
    functionality_type = FunctionalityType.EMPLOYEE_PAY
    lookup_field = 'id'

    def get_queryset(self):
        if self.request.method == 'GET':
            return EmployeePay.objects.filter(plant__id=Helper.get_plant_id(self.request))
        return EmployeePay.objects.all()
    
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if not request.user.is_owner and request.user.role.employee_type == EmployeeType.MANAGER and instance.employee_type == EmployeeType.MANAGER:
            return Response(
                {"detail": "Managers are not allowed to edit other managers' details."},
                status=status.HTTP_403_FORBIDDEN
            )
        return super().update(request, *args, **kwargs)
    

class MachineAPIView(generics.ListCreateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    serializer_class = MachineSerializer
    functionality_type = FunctionalityType.MACHINE
    lookup_field = 'id'

    def get_queryset(self):
        if self.request.method == 'GET':
            return Machine.objects.filter(plant__id=Helper.get_plant_id(self.request))
        return Machine.objects.all()
    
    def create(self, request, *args, **kwargs):
        request.data['plant'] = Helper.get_plant_id(request)
        request.data['metric'] = Helper.get_machine_metric_no(request.data.get('metric'))
        return super().create(request, *args, **kwargs)


class MachineConditionRecordAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.MACHINE_CONDITION

    def get(self, request, *args, **kwargs):
        try:
            if kwargs.get('action')=='chart':
                fifteen_days_ago = now().date() - timedelta(days=10)
                machine_instance = Machine.objects.get(id=kwargs.get('id'))
                queryset = MachineConditionRecord.objects.filter(
                                recorded_on__gte=fifteen_days_ago, 
                                machine=machine_instance,
                            ).order_by('recorded_on')
                response_data = {}
                response_data['machine'] = MachineSerializer(machine_instance).data 
                response_data['records'] = MachineConditionRecordSerializer(queryset, many=True, context={'no_machine': True}).data
                return Response(response_data, status=status.HTTP_200_OK)
            elif kwargs.get('action')=='overall':
                if kwargs.get('id')=='abnormal':
                    queryset = MachineConditionRecord.objects.filter(
                            Q(morning_value__lt=F('machine__lower_bound')) | Q(morning_value__gt=F('machine__upper_bound')) |
                            Q(afternoon_value__lt=F('machine__lower_bound')) | Q(afternoon_value__gt=F('machine__upper_bound')) |
                            Q(evening_value__lt=F('machine__lower_bound')) | Q(evening_value__gt=F('machine__upper_bound'))
                        ).order_by('-recorded_on')
                else:
                    queryset = MachineConditionRecord.objects.filter(
                                    machine__plant__id=Helper.get_plant_id(request),
                                    recorded_on=kwargs.get('id')
                                )
                serializer = MachineConditionRecordSerializer(queryset, many=True)
                return Response(serializer.data, status=status.HTTP_200_OK)                
            else:
                return Response({'detail': 'Invalid request'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        
        
    def patch(self, request, *args, **kwargs):
        try:
            record, _ = MachineConditionRecord.objects.get_or_create(
                machine_id=kwargs.get('id'),
                recorded_on=datetime.now().date()
            )
            when = request.data.get('when')
            value = request.data.get('value')
            if when == 'morning':
                if record.morning_value:
                    raise Exception('Already recorded for morning')
                record.morning_value = value 
            elif when == 'afternoon':
                if record.afternoon_value:
                    raise Exception('Already recorded for afternoon')
                record.afternoon_value = value
            elif when == 'evening':
                if record.evening_value:
                    raise Exception('Already recorded for evening')
                record.evening_value = value
            else:
                raise Exception('Invalid when')
            record.save()
            return Response({'detail': 'Success'}, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)