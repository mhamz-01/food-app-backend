# urls.py
from django.urls import path
from . import views

app_name = 'scanner'
urlpatterns = [
    path("product/from-barcode/", views.fetch_and_format_product, name="product-detail"),
    path("product/from-image/", views.format_product_from_image, name="product-image"),
    path('product/details/', views.get_product_details, name='get_product_details'),
]
