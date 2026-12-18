from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.login_user, name='login'),
    path('logout/', views.logout_user, name='logout'),
    path('profile/', views.user_profile, name='profile'),
    path('profile/update/', views.update_profile, name='update_profile'),
    path('profile/delete/', views.delete_profile, name='delete_profile'),
    path('change-password/', views.change_password, name='change_password'),
    path('activate/<uidb64>/<token>/', views.activate, name='activate'),
    path('google/', views.google_login, name="google-login"),
    path('set-password/', views.set_password, name="set-password"),
    path("forgot-password/", views.forgot_password, name="forgot-password"),
    path("reset-password/<uidb64>/<token>/", views.reset_password, name="reset-password"),
    path("reset-password-submit/<uidb64>/<token>/", views.reset_password_submit, name="reset-password-submit"),
    path("history/", views.get_user_history, name="history"),
    path("history/delete/", views.delete_user_history, name="delete_user_history"),
    path("scan-statistics/", views.get_scan_statistics, name="scan-statistics"),
    path("verify-purchase/", views.verify_purchase, name="verify_purchase"),
    path("play-store-webhook/", views.play_store_webhook, name="play_store_webhook"),
]