from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from products.models import ProductInfo
from django.contrib.auth import get_user_model

User = get_user_model()

class FetchAndFormatProductTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="testusergmail.com",
            password="pass1234"
        )
        self.client.force_authenticate(user=self.user)
        self.url = reverse("scanner:product-detail")

        self.product = ProductInfo.objects.create(
            barcode="6111099003897",
            product_name="Test Product",
            image_url="https://images.openfoodfacts.org/images/products/611/109/900/3897/front_en.42.400.jpg"
        )

    def test_product_exists_in_db(self):
        response = self.client.post(self.url, {"barcode": "6111099003897"})
        
        self.assertEqual(response.status_code, 200)
        self.assertIn("response", response.data)
        self.assertEqual(response.data["response"]["product_name"], "Test Product")
