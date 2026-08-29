from collections import defaultdict
from typing import Iterable
from django.http import QueryDict
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import generics, status
from authentication.custom_auth import *
from inventory.serializers import RawMaterialSerializer
from utils.helper import Helper
from .serializers import *
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA
from datetime import timedelta
from .models import *
from decimal import Decimal, ROUND_DOWN
from user_manager.models import *
from django.db import IntegrityError, transaction
import math
from datetime import timedelta, datetime
from rest_framework.parsers import MultiPartParser


class ProductAPIView(generics.ListCreateAPIView, generics.DestroyAPIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PRODUCT
    serializer_class = ProductSerializer
    lookup_field = 'id'

    def get_queryset(self):
        return Product.objects.filter(components__raw_material__plant=Helper.get_plant_id(self.request), is_deleted=False).distinct()
    
    def create(self, request, *args, **kwargs):
        try:
            product = Product.objects.create(
                    price = request.data.get('price'),
                    name = request.data.get('name')
                )
            components = []
            component_data = request.data.get('components') or request.data.get('ingredients') or []
            for comp in component_data:
                raw_material_id = comp.get('raw_material')
                usage = comp.get('usage')

                if not raw_material_id or not usage:
                    return Response({'detail': 'Invalid component data'}, status=status.HTTP_400_BAD_REQUEST)
                bom_item_instance, _ = BOMItem.objects.get_or_create(
                                            raw_material_id = raw_material_id,
                                            usage = usage
                                        )
                components.append(bom_item_instance)
            product.components.set(components)
            response = ProductSerializer(product).data
            return Response(response, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status = status.HTTP_400_BAD_REQUEST)

# Compatibility alias
MenuItemAPIView = ProductAPIView


class ProductionOrderAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PRODUCTION_ORDER

    def post(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                order_instance = ProductionOrder.objects.create(plant_id=Helper.get_plant_id(request))
                order_items = request.data
                for order_item in order_items:
                    product_id = order_item.get('id')
                    quantity = order_item.get('quantity')
                    excluded_components = order_item.get('excluded_components') or order_item.get('excluded_ingredients') or []

                    product = Product.objects.get(id=product_id, is_deleted=False)
                    filtered_components: Iterable[BOMItem] = product.components.exclude(id__in=excluded_components)

                    for component in filtered_components:
                        usage = component.usage
                        raw_material: RawMaterial = component.raw_material
                        stocks = QRCode.objects.filter(
                                    raw_material=component.raw_material, 
                                    stage__stage="Production Floor", 
                                    available_percent__gt=0
                                ).exclude(condition=ConditionType.EXPIRED)\
                                .order_by('last_scanned_at')

                        if not stocks:
                            raise IntegrityError('Stock not available')
                        
                        to_be_deducted = usage * quantity
                        usable = raw_material.quantity
                    
                        if raw_material.usage_metric == MetricType.PIECE:
                            usable = usable * raw_material.usage
                        elif raw_material.usage_metric == MetricType.GRAM:
                            if raw_material.quantity_metric == MetricType.KG:
                                usable = usable * 1000
                        elif raw_material.usage_metric == MetricType.ML:
                            if raw_material.quantity_metric == MetricType.LTR:
                                usable = usable * 1000

                        deduct_percent = Decimal(to_be_deducted / usable).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

                        deduct_percent = deduct_percent * 100

                        for stock in stocks:
                            if deduct_percent > stock.available_percent:
                                deduct_percent -= stock.available_percent
                                stock.available_percent = 0
                            else:
                                stock.available_percent -= deduct_percent
                                deduct_percent = 0
                            stock.save()
                            if deduct_percent == 0:
                                break
                        
                        if deduct_percent !=0: 
                            raise IntegrityError(f"Stock not available for {product.name}")

                    order_item_instance = ProductionOrderItem.objects.create(
                            order = order_instance,
                            product_id = product_id,
                            quantity = quantity
                        )
                    order_item_instance.excluded_components.set(excluded_components)
            return Response({'detail': 'Successfully created order'}, status=status.HTTP_201_CREATED)
        except IntegrityError as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

# Compatibility alias
CustomerOrderAPIView = ProductionOrderAPIView
        

class PredictionAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PREDICTION

    def get(self, request, *args, **kwargs):
        try:
            products = Product.objects.filter(components__raw_material__plant__id=Helper.get_plant_id(request), is_deleted=False).distinct()
            predictions = []
            for product in products:
                order_items = ProductionOrderItem.objects.filter(product=product).order_by('order__ordered_at')
                data = []
                days = request.query_params.get('days', 7)
                days=int(days)
                for order_item in order_items:
                    data.append({'date': order_item.order.ordered_at.date(), 'sales': order_item.quantity})
                if len(data) == 0:
                    continue
                df = pd.DataFrame(data)
                df = df.groupby('date').agg({'sales': 'sum'}).reset_index()
                df.set_index('date', inplace=True)
                df.index = pd.to_datetime(df.index)
                df = df.asfreq('D', fill_value=0)
                model = ARIMA(df['sales'], order=(1, 1, 1))
                model_fit = model.fit()
                forecast = model_fit.forecast(steps=days)
                forecast_index = pd.date_range(df.index[-1] + timedelta(days=1), periods=days, freq='D')
                forecast_df = pd.DataFrame({'date': forecast_index, 'forecast_sales': forecast})
                forecast_df.set_index('date', inplace=True)

                forecast_data = forecast_df.reset_index().rename(columns={'index': 'date', 'forecast_sales': 'quantity'})
                forecast_data['date'] = forecast_data['date'].dt.strftime('%Y-%m-%d')
                forecast_data['quantity'] = forecast_data['quantity'].apply(math.ceil)

                predictions.append({
                    'product': {
                        'id': product.id,
                        'name': product.name,
                    },
                    # Compatibility alias
                    'menu_item': {
                        'id': product.id,
                        'name': product.name,
                    },
                    'prediction': forecast_data.to_dict(orient='records'), 
                })
            if kwargs.get('action') == 'sales':
                return Response(predictions, status=status.HTTP_200_OK)
            elif kwargs.get('action') == 'order':
                total = defaultdict(int)
                for prediction in predictions:
                    product_id = prediction.get('product', {}).get('id') or prediction.get('menu_item', {}).get('id')
                    product = Product.objects.get(id=product_id, is_deleted=False)
                    predicted_total_count = 0
                    for predicted in prediction['prediction']:
                        predicted_total_count += predicted['quantity']
                    
                    for component in product.components.all():
                        total[component.raw_material] += (component.usage * predicted_total_count)

                order_prediction = []

                for raw_material, count in total.items():
                    one_box = Decimal(raw_material.quantity).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                    if raw_material.usage_metric == MetricType.GRAM and raw_material.quantity_metric == MetricType.KG:
                            one_box = one_box * 1000
                    elif raw_material.usage_metric == MetricType.ML and raw_material.quantity_metric == MetricType.LTR:
                        one_box = one_box * 1000
                    elif raw_material.usage_metric == MetricType.PIECE:
                        one_box = one_box * raw_material.usage

                    in_stock = 0

                    for stock in QRCode.objects.filter(raw_material=raw_material, available_percent__gt=0).exclude(condition=ConditionType.EXPIRED):
                        stock_q = Decimal(raw_material.quantity).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        if raw_material.usage_metric == MetricType.GRAM and raw_material.quantity_metric == MetricType.KG:
                            stock_q = stock_q * 1000
                        elif raw_material.usage_metric == MetricType.ML and raw_material.quantity_metric == MetricType.LTR:
                            stock_q = stock_q * 1000
                        elif raw_material.usage_metric == MetricType.PIECE:
                            stock_q = stock_q * raw_material.usage
                        stock_q = stock.available_percent/100 * stock_q
                        in_stock += stock_q

                    predicted_boxes = (count / one_box) * Decimal('1.05')
                    if raw_material.usage_metric == MetricType.PIECE:
                        predicted_boxes = math.ceil(predicted_boxes/raw_material.usage)
                    else:
                        predicted_boxes = math.ceil(predicted_boxes)
                        
                    required_boxes = 0
                    if in_stock < count:
                        count -= in_stock
                        required_boxes = (count / one_box) * Decimal('1.05')
                        if raw_material.usage_metric == MetricType.PIECE:
                            required_boxes = math.ceil(required_boxes/raw_material.usage)
                        else:
                            required_boxes = math.ceil(required_boxes)

                    order_prediction.append({
                        "raw_material": RawMaterialSerializer(raw_material).data,
                        "predicted_boxes": predicted_boxes,
                        "required_boxes": required_boxes,
                    })

                return Response(order_prediction, status=status.HTTP_200_OK)
            else:
                return Response({'detail': 'Invalid request'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(e)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class OrderHistory(APIView):
    authentication_classes = [IsAuthenticated]
    permission_classes = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.ORDER_HISTORY
    
    def get(self, request, *args, **kwargs):
        date = self.kwargs.get('date')
        date = datetime.strptime(date, '%Y-%m-%d')
        queryset = ProductionOrder.objects.filter(
                        plant=Helper.get_plant_id(request), 
                        ordered_at__date=date
                    )
        serializer = ProductionOrderSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProductExcelAPIView(APIView):
    authentication_classes = [IsAuthenticated]
    permissions_classed = [GenericRoleBasedPermission]
    functionality_type = FunctionalityType.PRODUCT_EXCEL
    parser_classes = [MultiPartParser] 

    def post(self, request, format=None):
        file = request.FILES.get('file')

        if not file:
            return Response({'error': 'No file uploaded'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            df = pd.read_excel(file)

            product_data = []
            for _, row in df.iterrows():
                product_name = row.iloc[0]
                price = row.iloc[1]
                component_data = row.iloc[2:].dropna().tolist()

                product, created = Product.objects.get_or_create(name=product_name, price=price)

                component_list = []
                for component_entry in component_data:
                    try:
                        name, usage = component_entry.split('-')
                        name = name.strip()
                        usage = usage.strip()
                    except ValueError:
                        return Response({'error': f'Invalid format for component: {component_entry}'}, status=status.HTTP_400_BAD_REQUEST)

                    try:
                        bom_item, _ = BOMItem.objects.get_or_create(raw_material_id=RawMaterial.objects.get(name=name).id, usage=usage)
                        product.components.add(bom_item)
                    except BOMItem.DoesNotExist:
                        pass

                product.save()

                product_data.append(ProductSerializer(product).data)

            return Response(product_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

# Compatibility alias
MenuItemExcelAPIView = ProductExcelAPIView