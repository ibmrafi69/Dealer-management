from datetime import timedelta
import secrets
from django.conf import settings
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    phone = models.CharField(max_length=30, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    business_address = models.TextField(blank=True, default="")
    company_name = models.CharField(max_length=160, blank=True, default="")
    google_id = models.CharField(max_length=100, blank=True, default="")
    avatar_url = models.URLField(max_length=500, blank=True, default="")

    def __str__(self):
        return f"Profile of {self.user.username}"


class EmailVerificationOTP(models.Model):
    email = models.EmailField(db_index=True)
    code = models.CharField(max_length=6)
    full_name = models.CharField(max_length=150, blank=True)
    username = models.CharField(max_length=150, blank=True)
    business_name = models.CharField(max_length=160)
    password_hash = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["email", "code", "is_used"]),
        ]

    def __str__(self):
        return f"OTP for {self.email} (expires {self.expires_at})"

    def is_valid(self):
        return not self.is_used and timezone.now() <= self.expires_at and self.attempts < 5

    @classmethod
    def generate_otp(cls, email, full_name, username, business_name, password_hash, expiry_minutes=10):
        # Invalidate previous unused codes for this email
        cls.objects.filter(email__iexact=email, is_used=False).update(is_used=True)

        # Generate cryptographically secure 6-digit code
        code = f"{secrets.randbelow(900000) + 100000}"
        expires_at = timezone.now() + timedelta(minutes=expiry_minutes)

        return cls.objects.create(
            email=email.strip().lower(),
            code=code,
            full_name=full_name.strip(),
            username=username.strip(),
            business_name=business_name.strip(),
            password_hash=password_hash,
            expires_at=expires_at,
        )


def get_or_create_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile
