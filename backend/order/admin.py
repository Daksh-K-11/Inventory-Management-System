from django.contrib import admin
from .models import *


@admin.register(BOMItem)
class BOMItemAdmin(admin.ModelAdmin):
    list_display = ['raw_material', 'usage', 'usage_metric']
    list_filter = ['raw_material__usage_metric']

    def usage_metric(self, instance):
        return instance.raw_material.get_usage_metric_display()


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price']

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.filter(is_deleted=False)


class ProductionOrderItemInline(admin.TabularInline):
    model = ProductionOrderItem
    extra = 0
    fields = ('product', 'quantity', 'excluded_components')

# Compatibility alias
OrderItemInline = ProductionOrderItemInline

@admin.register(ProductionOrder)
class ProductionOrderAdmin(admin.ModelAdmin):
    list_display = ['order_id', 'ordered_at', 'plant', 'total_cost']
    readonly_fields = ['ordered_at', 'total_cost']    
    list_filter = ['plant']
    inlines = [ProductionOrderItemInline] 

    def order_id(self, instance):
        return f"Order #{instance.id}"

    def total_cost(self, instance):
        return instance.total_cost()

# Compatibility alias
OrderAdmin = ProductionOrderAdmin

@admin.register(ProductionOrderItem)
class ProductionOrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'product', 'quantity']
    list_filter = ['order', 'product']

# Compatibility alias
OrderItemAdmin = ProductionOrderItemAdmin
