from datetime import timedelta
import json
from django.http import HttpResponse
from django.shortcuts import render
from rest_framework.permissions import IsAuthenticated
import os
from .serializers import SetPasswordSerializer
from django.shortcuts import get_object_or_404, redirect
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from django.core.mail import EmailMessage, get_connection, send_mail
from django.urls import reverse
from rest_framework.views import APIView
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.sites.models import Site
from django.contrib.auth.tokens import default_token_generator
from django.conf import settings
from django.contrib.auth import login
from .models import CustomUser
from django.utils.http import urlsafe_base64_decode
import threading
from django.contrib.auth import get_user_model
from .serializers import GoogleAuthSerializer
from .serializers import (
    UserRegistrationSerializer, 
    UserLoginSerializer, 
    UserSerializer, 
    UserProfileUpdateSerializer,
    ChangePasswordSerializer
)
from django.utils import timezone
from dateutil.relativedelta import relativedelta
from .models import SearchHistory, ScanStatistics


User = get_user_model()


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """
    Register a new user with email verification
    """
    serializer = UserRegistrationSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        
        send_verification_email(user)
        
        user_serializer = UserSerializer(user)
        return Response({
            'message': 'User registered successfully. Check your email to activate your account.',
            'user': user_serializer.data
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([AllowAny])
def login_user(request):
    """
    Login user and return token
    """
    serializer = UserLoginSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.validated_data['user']

        # Check if user is active (email verified)
        if not user.is_active:
            return Response(
                {'message': 'Account not activated. Please verify your email first.'},
                status=400
            )

        # Generate or get token
        token, _ = Token.objects.get_or_create(user=user)

        user_serializer = UserSerializer(user)
        return Response({
            'message': 'Login successful',
            'user': user_serializer.data,
            'token': token.key
        }, status=200)

    return Response(serializer.errors, status=400)


@api_view(['POST'])
def logout_user(request):
    """
    Logout user by deleting token
    """
    try:
        request.user.auth_token.delete()
        return Response({
            'message': 'Logout successful'
        }, status=status.HTTP_200_OK)
    except Token.DoesNotExist:
        # User is already logged out or never had a token
        return Response({'error': 'Token does not exist'}, status=status.HTTP_400_BAD_REQUEST)

    except AttributeError:
        # request.user doesn't have auth_token attribute
        return Response({'error': 'No token associated with this user'}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
def user_profile(request):
    """
    Get current user profile
    """
    serializer = UserSerializer(request.user)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['PUT', 'PATCH'])
def update_profile(request):
    """
    Update current user profile
    """
    serializer = UserProfileUpdateSerializer(
        request.user, 
        data=request.data, 
        partial=request.method == 'PATCH'
    )
    if serializer.is_valid():
        serializer.save()
        return Response({
            'message': 'Profile updated successfully',
            'user': UserSerializer(request.user).data
        }, status=status.HTTP_200_OK)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['DELETE'])
def delete_profile(request):
    """
    Delete current user profile
    """
    try:
        # Delete the user's token first
        if hasattr(request.user, 'auth_token'):
            request.user.auth_token.delete()
        
        # Delete the user
        user_email = request.user.email
        request.user.delete()
        
        return Response({
            'message': f'User profile for {user_email} has been deleted successfully'
        }, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({
            'error': f'An error occurred while deleting the profile: {str(e)}'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



@api_view(['POST'])
def change_password(request):
    """
    Change user password
    """
    serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        # Set the new password
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save()
        
        # Delete current token to force re-login
        if hasattr(request.user, 'auth_token'):
            request.user.auth_token.delete()
        
        return Response({
            'message': 'Password changed successfully. Please login again with your new password.'
        }, status=status.HTTP_200_OK)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([AllowAny])
def activate(request, uidb64, token):
    """
    Activate a user account via email link
    """
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = CustomUser.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save()
        return render(request, "accounts/verification_email.html")
    else:
        return Response({'message': 'Activation link is invalid!'}, status=status.HTTP_400_BAD_REQUEST)

def send_verification_email(user):
    """
    Send account activation email using SMTP (configured in settings.py)
    """

    # 1. Build the activation link
    mail_subject = 'Activate your account'
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verification_link = reverse('accounts:activate', kwargs={'uidb64': uid, 'token': token})
    activation_link = f"{os.environ.get('FRONTEND_DOMAIN')}{verification_link}"
    message_body = f"Hi {user.full_name},\n\nPlease confirm your email by clicking on the link below:\n{activation_link}"

    # 2. Send using Django's send_mail
    send_mail(
        subject=mail_subject,
        message=message_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    

@api_view(['POST'])
@permission_classes([AllowAny])
def google_login(request):
    serializer = GoogleAuthSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    user, _, password_set = serializer.create_or_get_user()
    token, _ = Token.objects.get_or_create(user=user)

    return Response({
        "token": token.key,
        "password_set": password_set,
        "user": {
            "email": user.email,
            "full_name": user.full_name,
            "is_premium": user.is_premium,
        }
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def set_password(request):
    serializer = SetPasswordSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save(user=request.user)
    return Response({"detail": "Password set successfully"}, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([AllowAny])
def forgot_password(request):
    email = request.data.get("email")

    if not email:
        return Response({"error": "Email is required"}, status=400)

    try:
        user = CustomUser.objects.get(email=email)
    except CustomUser.DoesNotExist:
        # For security, don't reveal whether user exists
        return Response({"message": "User with this email doesn't exist"}, status=400)

    # Check if account is active
    if not user.is_active:
        return Response(
            {"message": "Your account is not activated yet. Please activate your account first."},
            status=400
        )

    # Send the reset email
    send_password_reset_email(user)

    return Response({"message": "Reset link has been sent to your email"})


def send_password_reset_email(user):
    """
    Send password reset email using SMTP (configured in settings.py)
    """

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    reset_url = reverse('accounts:reset-password', kwargs={'uidb64': uid, 'token': token})
    link = f"{os.environ.get('FRONTEND_DOMAIN')}{reset_url}"

    subject = "Reset your password"
    body = f"Hi {user.full_name},\n\nClick the link to reset your password:\n{link}"

    # Send using Django's send_mail
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )

@api_view(['GET'])
@permission_classes([AllowAny])
def reset_password(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = CustomUser.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
        user = None

    if user is None or not default_token_generator.check_token(user, token):
        return Response({"message": "Invalid or expired reset link"}, status=400)

    # Token is valid → Show reset form (HTML)
    html = f"""
        <html>
        <body>
        <h2>Reset Password</h2>
        <form method="POST" action="/api/auth/reset-password-submit/{uidb64}/{token}/">
        <input type="password" name="password" placeholder="New Password" required /><br>
        <input type="password" name="password_confirm" placeholder="Confirm Password" required /><br>
        <button type="submit">Reset</button>
        </form>
        </body>
        </html>
    """
    return HttpResponse(html)

@api_view(['POST'])
@permission_classes([AllowAny])
def reset_password_submit(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = CustomUser.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
        return Response({"message": "Invalid link"}, status=400)

    if not default_token_generator.check_token(user, token):
        return Response({"message": "Expired token"}, status=400)

    password = request.data.get("password")
    password_confirm = request.data.get("password_confirm")

    if password != password_confirm:
        return Response({"message": "Passwords do not match"}, status=400)

    user.set_password(password)
    user.save()

    return render(request, "accounts/password_reset.html")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_user_history(request):
    # Get all history entries in the last 30 days
    thirty_days_ago = timezone.now() - timezone.timedelta(days=30)
    history_qs = SearchHistory.objects.filter(
        user=request.user,
        searched_at__gte=thirty_days_ago
    ).select_related('product').prefetch_related('product__calories').order_by('-searched_at')

    history_list = []
    is_premium = request.user.is_premium

    for entry in history_qs:
        product = entry.product
        
        product_data = {
            "searched_at": entry.searched_at,
            "barcode": product.barcode,
            "product_name": product.product_name,
            "image_url": product.image_url,
        }
        
        # Only include calories if user is premium
        if is_premium:
            product_calories = 0
            for comp in product.calories.all():
                try:
                    product_calories += float(comp.kcal_value)
                except (ValueError, TypeError):
                    pass  # skip invalid values
            product_data["total_calories"] = product_calories

        history_list.append(product_data)

    return Response({
        "history": history_list
    })

def add_product_to_history(user, product):
    # Add the new history entry
    SearchHistory.objects.update_or_create(
        user=user,
        product=product,
        defaults={"searched_at": timezone.now()}
    )

    # Remove old entries (older than 30 days)
    thirty_days_ago = timezone.now() - timedelta(days=30)
    SearchHistory.objects.filter(user=user, searched_at__lt=thirty_days_ago).delete()


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_scan_statistics(request):
    """
    Get scan statistics for daily and monthly graphs.
    Returns counts of scans for the last 7 days and last 12 months.
    """
    user = request.user
    now = timezone.now()

    # ----------------- DAILY SCANS ----------------- #
    seven_days_ago = now - timedelta(days=6)
    seven_days_ago = seven_days_ago.replace(hour=0, minute=0, second=0, microsecond=0)

    daily_scans = ScanStatistics.objects.filter(
        user=user,
        scanned_at__gte=seven_days_ago
    )

    day_names = []
    daily_data_list = []

    for i in range(6, -1, -1):  # From 6 days ago to today
        day = now - timedelta(days=i)
        day_start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day.replace(hour=23, minute=59, second=59, microsecond=999999)

        day_names.append(day.strftime('%a'))  # Mon, Tue, ...

        count = daily_scans.filter(
            scanned_at__gte=day_start,
            scanned_at__lte=day_end
        ).count()
        daily_data_list.append(count)

    # ----------------- MONTHLY SCANS ----------------- #
    monthly_scans = ScanStatistics.objects.filter(
        user=user,
        scanned_at__gte=now - relativedelta(months=11)  # last 12 months including current
    )

    month_names = []
    monthly_data_list = []

    # Loop from 11 months ago → current month
    for i in range(5, -1, -1):
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - relativedelta(months=i)
        month_end = month_start + relativedelta(months=1)

        month_names.append(month_start.strftime('%b'))  # relative month label

        count = ScanStatistics.objects.filter(
            user=user,
            scanned_at__gte=month_start,
            scanned_at__lt=month_end
        ).count()
        monthly_data_list.append(count)

    return Response({
        "daily_scans": {
            "labels": day_names,
            "data": daily_data_list
        },
        "monthly_scans": {
            "labels": month_names,
            "data": monthly_data_list
        }
    })

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_user_history(request):
    """
    Delete specific history entries by barcode.
    Expects a JSON body with a list of barcodes:
    {
        "barcodes": ["barcode1", "barcode2", ...]
    }
    If no barcodes are provided, deletes all user history.
    """
    barcodes = request.data.get("barcodes", [])
    
    if barcodes:
        # Delete only the specified history entries
        deleted_count, _ = SearchHistory.objects.filter(
            user=request.user,
            product__barcode__in=barcodes
        ).delete()
        
        return Response({
            "message": f"Selected history items deleted successfully.",
            "deleted_records": deleted_count
        })
    else:
        # If no barcodes provided, delete all history
        deleted_count, _ = SearchHistory.objects.filter(user=request.user).delete()
        
        return Response({
            "message": "All user search history deleted successfully.",
            "deleted_records": deleted_count
        })


# ==========================================
# Google Play In-App Purchase (IAP) & Billing Views
# ==========================================

import os
import time
import base64
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse

# The Service Account JSON file must be uploaded to the root project directory (same level as manage.py)
GOOGLE_SERVICE_ACCOUNT_FILE = os.path.join(settings.BASE_DIR, 'credentials.json')

def verify_google_play_one_time_purchase(package_name, product_id, purchase_token):
    """
    Helper function to verify one-time product purchase status with Google Play Developer API.
    """
    if not os.path.exists(GOOGLE_SERVICE_ACCOUNT_FILE):
        return False, {"error": "Google Service Account credentials file (credentials.json) is missing on the server."}
        
    try:
        credentials = service_account.Credentials.from_service_account_file(
            GOOGLE_SERVICE_ACCOUNT_FILE,
            scopes=['https://www.googleapis.com/auth/androidpublisher']
        )
        
        # Build androidpublisher service (v3 API)
        service = build('androidpublisher', 'v3', credentials=credentials)
        
        # Query the one-time product purchase state
        result = service.purchases().products().get(
            packageName=package_name,
            productId=product_id,
            token=purchase_token
        ).execute()
        
        # Verify purchase state
        # purchaseState: 0 means purchased, 1 means canceled, 2 means pending
        purchase_state = result.get('purchaseState')
        
        if purchase_state == 0:
            return True, result
        return False, {"detail": "Product purchase is not active or pending/canceled", "purchaseState": purchase_state}
        
    except HttpError as e:
        return False, {"error": str(e)}
    except Exception as e:
        return False, {"error": f"Internal Google API Client error: {str(e)}"}


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def verify_purchase(request):
    """
    API endpoint for verifying Google Play Store one-time product purchase token.
    Receives request containing 'purchaseToken', 'productId', and 'packageName'
    from the Flutter client. Marks user as premium and saves purchase token.
    """
    purchase_token = request.data.get('purchaseToken')
    product_id = request.data.get('productId') or request.data.get('subscriptionId') # Support both names
    package_name = request.data.get('packageName')
    
    if not all([purchase_token, product_id, package_name]):
        return Response(
            {"error": "purchaseToken, productId, and packageName are required parameters."},
            status=status.HTTP_400_BAD_REQUEST
        )
        
    is_valid, validation_data = verify_google_play_one_time_purchase(
        package_name, product_id, purchase_token
    )
    
    if is_valid:
        # Save token to user profile and upgrade account to lifetime premium
        user = request.user
        user.is_premium = True
        user.gplay_purchase_token = purchase_token
        user.save()
        return Response({
            "message": "Purchase verified successfully. Account upgraded to premium.",
            "is_premium": True
        }, status=status.HTTP_200_OK)
    
    return Response({
        "error": "Failed to verify purchase or order was canceled.",
        "details": validation_data
    }, status=status.HTTP_400_BAD_REQUEST)


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny]) # Cloud Pub/Sub sends notifications anonymously or with OIDC tokens
def play_store_webhook(request):
    """
    Webhook receiver for Real-Time Developer Notifications (RTDN) sent by Google Play Console 
    via Google Cloud Pub/Sub. Syncs one-time product changes (such as refunds or cancellations).
    """
    try:
        # Parse Pub/Sub wrapper
        payload = json.loads(request.body.decode('utf-8'))
        message_data = base64.b64decode(payload['message']['data']).decode('utf-8')
        notification = json.loads(message_data)
        
        # Check for oneTimeProductNotification
        one_time_notification = notification.get('oneTimeProductNotification')
        if one_time_notification:
            notification_type = one_time_notification.get('notificationType')
            purchase_token = one_time_notification.get('purchaseToken')
            
            # Find the user associated with this purchase token
            user = CustomUser.objects.filter(gplay_purchase_token=purchase_token).first()
            if user:
                # notificationType:
                # 1 = ONE_TIME_PRODUCT_PURCHASED (user successfully purchased)
                # 2 = ONE_TIME_PRODUCT_CANCELED (purchase refunded/canceled by user or admin)
                if notification_type == 2:
                    user.is_premium = False
                    user.save()
                elif notification_type == 1:
                    user.is_premium = True
                    user.save()
                    
        return HttpResponse(status=200)
    except Exception as e:
        # Log webhook error and return 400 so Pub/Sub can retry if transient
        print(f"Webhook Exception: {str(e)}")
        return HttpResponse(status=400)