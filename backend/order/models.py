from django.db import models
from inventory.models import RawMaterial
from django.utils.timezone import localtime
from factory.models import Plant


class BOMItem(models.Model):
    raw_material = models.ForeignKey(RawMaterial, on_delete=models.CASCADE)
    usage = models.PositiveBigIntegerField()

    def __str__(self):
        return f"{self.raw_material.name} - {self.usage} {self.raw_material.get_usage_metric_display()}"

# Backward compatibility alias
Ingredient = BOMItem

class Product(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    components = models.ManyToManyField(BOMItem, related_name="products")
    is_deleted = models.BooleanField(default=False)

    @property
    def ingredients(self):
        return self.components

    def __str__(self):
        return self.name
    
    def delete(self, *args, **kwargs):
        self.is_deleted = True
        self.save()

# Backward compatibility alias
MenuItem = Product

class ProductionOrder(models.Model):
    ordered_at = models.DateTimeField(auto_now_add=True)
    plant = models.ForeignKey(Plant, on_delete=models.CASCADE)

    @property
    def branch(self):
        return self.plant
        
    @branch.setter
    def branch(self, value):
        self.plant = value

    def __str__(self):
        return f"Order #{self.id} - {localtime(self.ordered_at).strftime('%Y-%m-%d %H:%M:%S')}"
    
    def total_cost(self):
        return sum(order_item.quantity * order_item.product.price for order_item in self.order_items.all())

# Backward compatibility alias
Order = ProductionOrder

class ProductionOrderItem(models.Model):
    order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="order_items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    excluded_components = models.ManyToManyField(BOMItem, blank=True, related_name="excluded_products")
    
    @property
    def menu_item(self):
        return self.product
        
    @menu_item.setter
    def menu_item(self, value):
        self.product = value

    def __str__(self):
        return f"Order #{self.order.id} - {self.quantity} x {self.product.name} "

# Backward compatibility alias
OrderItem = ProductionOrderItem