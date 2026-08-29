from django.contrib import admin
from .models import RawMaterial, QRCode, Stage
from django.urls import path
from django.http import HttpResponseRedirect
from django.urls import reverse
from datetime import datetime
from utils.helper import Helper
from django.db.models.functions import Substr

@admin.register(RawMaterial)
class RawMaterialAdmin(admin.ModelAdmin):
    list_display = ['name', 'quantity', 'quantity_metric', 'plant']
    list_filter = ['plant__factory__name']
    search_fields = ['name', 'plant__location', 'plant__location__factory__name']


@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    list_display = ['stage', 'plant']
    list_filter = ['plant__factory__name']
    search_fields = ['plant__location', 'plant__location__factory__name']
    

@admin.register(QRCode)
class QRCodeAdmin(admin.ModelAdmin):
    change_list_template = "admin/inventory/qrcode/change_list.html"
    list_display = ['QRCode', 'request_id', 'raw_material', 'stage', 'condition', 'available_percent']
    list_filter = ['raw_material__plant', 'stage__stage']
    search_fields = ['raw_material__name', 'stage__stage', 'raw_material__plant__location', 'image']
    readonly_fields = ['last_scanned_at', 'id', 'image']

    def request_id(self, qrCode: QRCode):
        return qrCode.image.name.split("/")[1]

    def QRCode(self, qrCode: QRCode):
        return qrCode.image.name.split("/")[-1]
    
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        queryset = queryset.annotate(name_substring=Substr('image', 10, 50)) 
        return queryset.order_by('-name_substring')    

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('generate-qrcode/', self.admin_site.admin_view(self.generate_qrcode), name='generate_qrcode'),
        ]
        return custom_urls + urls
 
    def generate_qrcode(self, request):
        try:
            qr_code = QRCode.objects.last()
            if not qr_code:
                request_id = 1
            else:
                request_id = int(qr_code.image.name.split("/")[1]) + 1
            Helper.generate_qrcode(request_id)
            self.message_user(request, "QR codes generated successfully.")
        except Exception as e:
            self.message_user(request, "Error: " + str(e))
        return HttpResponseRedirect(reverse('admin:inventory_qrcode_changelist'))
