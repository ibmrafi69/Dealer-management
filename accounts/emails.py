import logging
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_verification_email(email, code, full_name=""):
    """
    Sends a 6-digit OTP email to the user with HTML and plain-text fallback.
    Prints clearly in terminal console for development.
    """
    subject = f"{code} is your Aafia Enterprise verification code"
    recipient_name = full_name or "Valued Partner"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; margin: 0; padding: 24px; color: #0f172a; }}
            .email-container {{ max-width: 520px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; }}
            .header {{ background: #0f172a; padding: 28px 32px; color: #ffffff; text-align: center; }}
            .header h1 {{ margin: 0; font-size: 20px; font-weight: 800; letter-spacing: -0.01em; }}
            .header p {{ margin: 4px 0 0; font-size: 13px; color: #94a3b8; }}
            .content {{ padding: 32px; }}
            .greeting {{ font-size: 16px; font-weight: 600; margin-bottom: 12px; }}
            .body-text {{ font-size: 14px; line-height: 1.6; color: #475569; margin-bottom: 24px; }}
            .code-box {{ background: #eff6ff; border: 1.5px dashed #2563eb; border-radius: 12px; padding: 20px; text-align: center; margin: 24px 0; }}
            .code-digits {{ font-family: 'Courier New', monospace; font-size: 34px; font-weight: 800; letter-spacing: 8px; color: #1d4ed8; display: block; }}
            .code-note {{ font-size: 12px; color: #64748b; margin-top: 8px; }}
            .warning {{ font-size: 12.5px; color: #64748b; border-top: 1px solid #f1f5f9; padding-top: 16px; margin-top: 24px; }}
            .footer {{ background: #fafafa; padding: 18px 32px; text-align: center; font-size: 11.5px; color: #94a3b8; border-top: 1px solid #f1f5f9; }}
        </style>
    </head>
    <body>
        <div class="email-container">
            <div class="header">
                <h1>AAFIA ENTERPRISE</h1>
                <p>Dealer Management &amp; Distribution System</p>
            </div>
            <div class="content">
                <div class="greeting">Hello {recipient_name},</div>
                <p class="body-text">
                    Use the following 6-digit confirmation code to verify your account and access your business workspace:
                </p>
                <div class="code-box">
                    <span class="code-digits">{code}</span>
                    <div class="code-note">Valid for 10 minutes &bull; Do not share this code with anyone</div>
                </div>
                <p class="warning">
                    If you did not request this verification code, please ignore this email.
                </p>
            </div>
            <div class="footer">
                &copy; Aafia Enterprise. All rights reserved. Secure Cloud Distribution.
            </div>
        </div>
    </body>
    </html>
    """

    plain_content = f"""Hello {recipient_name},

Your Aafia Enterprise verification code is: {code}

This code is valid for 10 minutes.
If you did not request this, please ignore this email.

Aafia Enterprise Team"""

    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "AAFIA ENTERPRISE <no-reply@aafiaenterprise.com>")

    sent_smtp = False
    try:
        send_mail(
            subject=subject,
            message=plain_content,
            from_email=from_email,
            recipient_list=[email],
            html_message=html_content,
            fail_silently=False,
        )
        sent_smtp = True
        logger.info(f"Verification email successfully sent to {email}")
    except Exception as e:
        logger.warning(f"SMTP dispatch warning: {e}")

    # Development terminal announcement
    print(f"\n=======================================================")
    print(f" [AAFIA ENTERPRISE] EMAIL VERIFICATION CODE")
    print(f" Recipient : {email} ({recipient_name})")
    print(f" OTP Code  : >>> {code} <<< (Expires in 10 minutes)")
    print(f" SMTP Sent : {'YES' if sent_smtp else 'CONSOLE FALLBACK (Configure .env for real inbox delivery)'}")
    print(f"=======================================================\n")
    return sent_smtp
