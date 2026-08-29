from django.urls import path
from .views import *

urlpatterns = [
    path("product/", ProductAPIView.as_view()),
    path("product/<int:id>/", ProductAPIView.as_view()),
    path("production-order/", ProductionOrderAPIView.as_view()),
    path("product-excel/", ProductExcelAPIView.as_view()),

    # Compatibility aliases
    path("menu-item/", ProductAPIView.as_view()),
    path("menu-item/<int:id>/", ProductAPIView.as_view()),
    path("customer-order/", ProductionOrderAPIView.as_view()),
    path("prediction/<str:action>/", PredictionAPIView.as_view()),
    path("history/<str:date>/", OrderHistory.as_view()),
    path("menu-item-excel/", ProductExcelAPIView.as_view())
]