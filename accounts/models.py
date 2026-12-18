from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from products.models import ProductInfo

class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        extra_fields.setdefault('profile_picture', 'profile_pics/Profile.png')
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password=password, **extra_fields)


class CustomUser(AbstractUser):
    username = None
    first_name = None
    last_name = None

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=255)
    profile_picture = models.ImageField(upload_to='profile_pics/', default='profile_pics/Profile.png')
    is_premium = models.BooleanField(default=False)
    gplay_purchase_token = models.TextField(blank=True, null=True, help_text="Google Play purchase token for subscription verification")
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    objects = CustomUserManager()  # ← attach custom manager here

    def __str__(self):
        return self.email


class SearchHistory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(ProductInfo, on_delete=models.CASCADE)
    searched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-searched_at"]  # newest first

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        # Delete any entries older than 30 days
        thirty_days_ago = timezone.now() - timedelta(days=30)
        SearchHistory.objects.filter(user=self.user, searched_at__lt=thirty_days_ago).delete()


class ScanStatistics(models.Model):
    """
    Tracks scan statistics independently from SearchHistory.
    Records each scan with timestamp for accurate statistics.
    This model is not deleted after 30 days, allowing long-term statistics.
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    scanned_at = models.DateTimeField(auto_now_add=True)
    scan_date = models.DateField(auto_now_add=True)  # Date for easier querying
    
    class Meta:
        ordering = ["-scanned_at"]
        indexes = [
            models.Index(fields=['user', 'scan_date']),
            models.Index(fields=['user', 'scanned_at']),
        ]
    
    def save(self, *args, **kwargs):
        # Set scan_date to today if not provided
        if not self.scan_date:
            self.scan_date = timezone.now().date()
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.user.email} - {self.scanned_at}"
