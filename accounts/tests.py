from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase


User = get_user_model()


class LoginResponseTests(APITestCase):
	def setUp(self):
		self.client = APIClient()
		self.user = User.objects.create_user(
			email="premium@example.com",
			full_name="Premium User",
			password="strong-password",
			is_active=True,
			is_premium=True,
		)

	def test_login_response_includes_is_premium(self):
		response = self.client.post(
			reverse("accounts:login"),
			{"email": self.user.email, "password": "strong-password"},
			format="json",
		)

		self.assertEqual(response.status_code, 200)
		self.assertIn("user", response.data)
		self.assertTrue(response.data["user"]["is_premium"])
		self.assertIn("token", response.data)
