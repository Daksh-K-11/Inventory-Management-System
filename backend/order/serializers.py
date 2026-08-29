from rest_framework import serializers

from utils.types import ConditionType, MetricType
from .models import *
from inventory.models import QRCode

class BOMItemSerializer(serializers.ModelSerializer):
    name  = serializers.SerializerMethodField()
    usage_metric = serializers.SerializerMethodField()

    def get_name(self, instance):
        return instance.raw_material.name 
    
    def get_usage_metric(self, instance):
        return instance.raw_material.get_usage_metric_display()
    
    class Meta:
        model = BOMItem
        exclude = ('raw_material',)

# Compatibility alias
IngredientSerializer = BOMItemSerializer

class ProductSerializer(serializers.ModelSerializer):
    components = BOMItemSerializer(many=True)
    ingredients = BOMItemSerializer(many=True, source='components')
    is_available = serializers.SerializerMethodField()

    def get_is_available(self, instance: Product):
        for component in instance.components.all():
            usage = component.usage
            stocks = QRCode.objects.filter(raw_material=component.raw_material, stage__stage="Production Floor").exclude(condition=ConditionType.EXPIRED)

            if not stocks:
                return False
            
            total_usable = 0
            
            for stock in stocks:
                raw_material = stock.raw_material
                usable = raw_material.quantity * stock.available_percent
                if raw_material.usage_metric == MetricType.PIECE:
                    usable = usable * raw_material.usage
                elif raw_material.usage_metric == MetricType.GRAM:
                    if raw_material.quantity_metric == MetricType.KG:
                        usable = usable * 1000
                elif raw_material.usage_metric == MetricType.ML:
                    if raw_material.quantity_metric == MetricType.LTR:
                        usable = usable * 1000

                total_usable += usable

                if total_usable >= usage:
                    break
            if total_usable < usage:
                return False

        return True

    class Meta:
        model = Product
        exclude = ['is_deleted']

# Compatibility alias
MenuItemSerializer = ProductSerializer
    
class ProductionOrderItemSerializer(serializers.ModelSerializer):
    product = serializers.CharField(source="product.name", read_only=True)
    menu_item = serializers.CharField(source="product.name", read_only=True) # Compatibility alias
    total_price = serializers.SerializerMethodField()

    class Meta:
        model = ProductionOrderItem
        fields = ["id", "product", "menu_item", "quantity", "total_price"]

    def get_total_price(self, obj):
        return obj.quantity * obj.product.price if obj.product else 0

# Compatibility alias
OrderItemSerializer = ProductionOrderItemSerializer

class ProductionOrderSerializer(serializers.ModelSerializer):
    order_items = ProductionOrderItemSerializer(many=True, read_only=True)
    total_cost = serializers.SerializerMethodField()

    class Meta:
        model = ProductionOrder
        fields = ["id", "ordered_at", "order_items", "total_cost"]

    def get_total_cost(self, obj):
        return obj.total_cost()

# Compatibility alias
OrderSerializer = ProductionOrderSerializer