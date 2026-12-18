from rest_framework import serializers
from django.contrib.auth import authenticate, get_user_model
import requests

User = get_user_model()  # use your CustomUser model


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ('email', 'full_name', 'password', 'password_confirm', 'profile_picture')

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError("Passwords don't match")
        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')

        profile_picture = validated_data.get('profile_picture')
        user_data = {
            'email': validated_data['email'],
            'full_name': validated_data['full_name'],
            'password': validated_data['password'],
            'is_active': False
        }

        # Only include profile_picture if it exists
        if profile_picture:
            user_data['profile_picture'] = profile_picture

        user = User.objects.create_user(**user_data)
        return user

class UserLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get('email')
        password = attrs.get('password')

        if email and password:
            user = authenticate(email=email, password=password)
            if not user:
                raise serializers.ValidationError('Invalid credentials')
            if not user.is_active:
                raise serializers.ValidationError('User account is disabled')
            attrs['user'] = user
            return attrs
        else:
            raise serializers.ValidationError('Must include email and password')


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'full_name', 'profile_picture', 'date_joined', 'is_premium')
        read_only_fields = ('id', 'date_joined')


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('full_name', 'profile_picture')
        extra_kwargs = {
            'full_name': {'required': False, 'allow_blank': True},
        }


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    confirm_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError("New passwords don't match.")
        return attrs

class GoogleAuthSerializer(serializers.Serializer):
    id_token = serializers.CharField()

    def validate_id_token(self, value):
        # Verify token with Google
        response = requests.get(f"https://oauth2.googleapis.com/tokeninfo?id_token={value}")
        data = response.json()
        if "error_description" in data:
            raise serializers.ValidationError("Invalid Google token")

        self.google_email = data.get("email")
        self.google_name = data.get("name", "")
        if not self.google_email:
            raise serializers.ValidationError("Google token missing email")
        return value

    def create_or_get_user(self):
        """
        Create a new user if they don't exist.
        Determine if password is set based on whether the user has a usable password.
        """
        user, created = User.objects.get_or_create(
            email=self.google_email,
            defaults={
                "full_name": self.google_name,
            }
        )

        if created:
            # Newly created Google users have no password
            user.set_unusable_password()
            user.save()

        # password_set is True only if the user has a usable password
        password_set = user.has_usable_password()

        return user, created, password_set

    

class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError("Passwords do not match")
        return attrs

    def save(self, user):
        user.set_password(self.validated_data['password'])
        user.save()
        return user