"""
Aafia Enterprise - Quick SMTP Test Utility
Usage:
    python test_email.py [recipient@gmail.com]
"""
import sys
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.conf import settings
from django.core.mail import send_mail

def test_smtp(recipient="ibrahimrafi693@gmail.com"):
    print("=" * 60)
    print(" AAFIA ENTERPRISE - GMAIL SMTP DELIVERY TEST")
    print("=" * 60)
    print(f"EMAIL_BACKEND       : {settings.EMAIL_BACKEND}")
    print(f"EMAIL_HOST          : {settings.EMAIL_HOST}:{settings.EMAIL_PORT}")
    print(f"EMAIL_HOST_USER     : {settings.EMAIL_HOST_USER or '(Not set - needs sender Gmail)'}")
    print(f"EMAIL_HOST_PASSWORD : {'*** CONFIGURED ***' if settings.EMAIL_HOST_PASSWORD else '(Not set - needs 16-char App Password)'}")
    print(f"Target Recipient    : {recipient}")
    print("=" * 60)

    if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
        print("\n[!] WARNING: Gmail credentials are not set in .env!")
        print("To receive real emails in your Gmail inbox:")
        print("1. Go to: https://myaccount.google.com/apppasswords")
        print("2. Create an App Password named 'Aafia'")
        print("3. Add EMAIL_HOST_PASSWORD=your_16_digit_password into .env")
        return False

    print("\nAttempting connection to smtp.gmail.com:587...")
    try:
        send_mail(
            subject="Test Verification Code - Aafia Enterprise",
            message="Hello! This is a test verification email from Aafia Enterprise Dealer Management System.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
        print("\n[SUCCESS] Email successfully delivered to", recipient)
        return True
    except Exception as err:
        print("\n[ERROR] Delivery failed:")
        print(f"  {err}")
        print("\nTips:")
        print("  - If '535 5.7.8 Username and Password not accepted': ensure 2-Step Verification is ON and use a 16-character Google App Password (not your normal Gmail login password).")
        return False

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "ibrahimrafi693@gmail.com"
    test_smtp(target)
