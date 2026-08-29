from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import generics, permissions, status
from authentication.custom_auth import *
from utils.helper import Helper
from .serializers import *
from .models import *
from user_manager.models import *
from utils.choices import Choice
from django.db.models import Count, Q

class QRCodeAPIView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    queryset = QRCode.objects.all()
    lookup_field='id'
    functionality_type = FunctionalityType.QRCODE
    serializer_class =  QRCodeSerializer
    
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if request.data.get('raw_material') and instance.raw_material:
            return Response({'detail': 'QRcode already mapped with a raw material'}, status=status.HTTP_400_BAD_REQUEST)
            
        request.data['scanned_by'] = self.request.user.id
        request.data['condition'] = Helper.get_condition_no(request.data.get('condition'))
        if request.data.get('stage', None)!=None and instance.condition != ConditionType.EXPIRED:
            stocks = QRCode.objects.filter(
                        raw_material=instance.raw_material, 
                        available_percent__gt=0,
                        stage=instance.stage
                    ).exclude(condition=ConditionType.EXPIRED).order_by('expiry_at', 'last_scanned_at')
            if stocks.exists() and stocks[0] != instance:
                return Response({'detail': 'Select an older stock first'}, status=status.HTTP_400_BAD_REQUEST)
        serializer = QRCodeUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        qrcode = serializer.save()
        return Response(self.get_serializer(qrcode).data)
    

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.clear_qrcode()
        instance.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

class RawMaterialAPIView(generics.ListCreateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.RAW_MATERIAL
    serializer_class = RawMaterialSerializer
    lookup_field = 'id'

    def get_object(self):
        return RawMaterial.objects.get(id=self.kwargs.get('id'))

    def get(self, request, *args, **kwags):
        queryset = RawMaterial.objects.filter(plant=Helper.get_plant_id(self.request)).order_by('name')
        serializer = self.get_serializer(queryset, many=True)
        response = serializer.data
        for resp in response:
            resp['stock_details'] = []
            for stage in Stage.objects.filter(plant=Helper.get_plant_id(self.request)):
                count = QRCode.objects.filter(raw_material=resp['id'], stage=stage).count()
                resp['stock_details'].append({
                    'stage': stage.stage,
                    'count': count
                })
        return Response(response, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        request.data['plant'] = Helper.get_plant_id(request)
        request.data['branch'] = request.data['plant'] # Compatibility alias
        request.data['quantity_metric'] = Helper.get_quantity_metric_no(request.data.get('quantity_metric'))
        request.data['usage_metric'] = Helper.get_usage_metric_no(request.data.get('usage_metric'))
        return super().create(request, *args, **kwargs)


class AdditionalAPIView(APIView):
    authentication_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            plant = Helper.get_plant_id(request)
            stage_queryset = Stage.objects.filter(plant=plant)
            quantity_metric_queryset = [choice[1] for choice in Choice.quantity_metric_choices]
            usage_metric_queryset = [choice[1] for choice in Choice.usage_metric_choices]
            condition_queryset = [cond[1] for cond in Choice.condition_choices]
            employee_type_queryset = [employee[1] for employee in Choice.employee_type_choices]
            machine_condition_metric_queryset = [metric[1] for metric in Choice.machine_condition_measuring_metric_choices]
            response_data = {
                "stages" :  StageSerializer(stage_queryset, many=True).data,
                "quantity_metrics" : quantity_metric_queryset,
                "usage_metrics" : usage_metric_queryset,
                "conditions" : condition_queryset,
                "employee_types": employee_type_queryset,
                "machine_condition_metrics": machine_condition_metric_queryset
            }
            return Response(response_data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'detail' : str(e)}, status=status.HTTP_400_BAD_REQUEST)


class StockListAPIView(generics.ListAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.STOCK
    serializer_class = QRCodeSerializer

    def get_queryset(self):
        return QRCode.objects.filter(
                raw_material__plant=Helper.get_plant_id(self.request), 
                raw_material__isnull=False
            ).order_by('raw_material__name', 'stage')
    
    
class StockStatsAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.STOCK

    def get_queryset(self):
        return QRCode.objects.filter(raw_material__plant=Helper.get_plant_id(self.request), raw_material__isnull=False)


    def get(self, request, *args, **kwargs):
        try:
            condition_choices = Choice.condition_choices
            valid_conditions = {cond[0]: cond[1] for cond in condition_choices}

            stages = Stage.objects.filter(plant=Helper.get_plant_id(request))

            raw_material_statistics = self.get_queryset().values('raw_material__id').annotate(total_count=Count('id'))

            for condition_key, condition_value in valid_conditions.items():
                raw_material_statistics = raw_material_statistics.annotate(
                    **{condition_value: Count('id', filter=Q(condition=condition_key))}
                )

            for stage in stages:
                raw_material_statistics = raw_material_statistics.annotate(
                    **{stage.stage: Count('id', filter=Q(stage=stage))}
                )

            raw_material_statistics = raw_material_statistics.annotate(
                partially_used=Count('id', filter=Q(available_percent__lt=100))
            )
        
            result = list(raw_material_statistics)
            final_result = []

            for stat in result:
                raw_material = stat.get('raw_material__id')
                raw_material_data = RawMaterial.objects.get(id=raw_material)
                raw_material_serializer = RawMaterialSerializer(raw_material_data)

                condition_map = {condition_value: stat.get(condition_value) for condition_value in valid_conditions.values()}
                stage_map = {stage.stage: stat.get(stage.stage) for stage in stages}
                partially_used = stat.get('partially_used')

                final_result.append({
                    'raw_material': raw_material_serializer.data,
                    'total': stat['total_count'],
                    'partially_used': partially_used,
                    'condition_wise': condition_map,
                    'stage_wise' : stage_map
                })

            return Response(final_result, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'detail' : str(e)}, status=status.HTTP_400_BAD_REQUEST)
