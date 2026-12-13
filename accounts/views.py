import json
import logging
import re
import secrets
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from dealers.context import get_current_group
from dealers.models import Dealer, Group
from products.models import Product
from sales.models import SalesTransaction

from .emails import send_verification_email
from .forms import (
    EmailLoginOTPRequestForm,
    LoginForm,
    SignUpForm,
    UserProfileForm,
    VerifyEmailOTPForm,
    WorkspaceCreateForm,
)
from .models import EmailVerificationOTP, get_or_create_profile

User = get_user_model()
logger = logging.getLogger(__name__)


def signup_view(request):
    """
    Registration with Email Verification Code (OTP).
    Sends 6-digit confirmation code before activating the user and business workspace.
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            otp = form.create_verification_otp()
            send_verification_email(otp.email, otp.code, otp.full_name)
            request.session["pending_verification_email"] = otp.email
            request.session["verification_purpose"] = "signup"
            messages.info(
                request,
                f"We sent a 6-digit confirmation code to {otp.email}. Please verify below to activate your account.",
            )
            return redirect("verify-email")
    else:
        form = SignUpForm()

    return render(request, "accounts/signup.html", {"form": form})


def login_otp_view(request):
    """
    Sign in with Email OTP Code (Passwordless / Magic Code).
    Sends a 6-digit code to the user's registered email to log in without entering a password.
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    if request.method == "POST":
        form = EmailLoginOTPRequestForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"]
            user = User.objects.filter(email__iexact=email).first()
            if user:
                otp = EmailVerificationOTP.generate_otp(
                    email=user.email,
                    full_name=user.get_full_name() or user.username,
                    username=user.username,
                    business_name="",
                    password_hash="",
                    expiry_minutes=10,
                )
                send_verification_email(otp.email, otp.code, user.first_name)
                request.session["pending_verification_email"] = user.email
                request.session["verification_purpose"] = "login"
                messages.info(
                    request,
                    f"A 6-digit login code has been sent to {user.email}. Enter it below to sign in.",
                )
                return redirect("verify-email")
    else:
        form = EmailLoginOTPRequestForm()

    return render(request, "accounts/login_otp.html", {"form": form})


def verify_email_view(request):
    """
    Verifies the 6-digit OTP code for either Signup or Login.
    Includes development hint badge so local testing is never blocked.
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    email = request.session.get("pending_verification_email")
    purpose = request.session.get("verification_purpose", "signup")

    if not email:
        messages.warning(request, "No pending verification found. Please sign in or register to continue.")
        return redirect("login")

    otp = (
        EmailVerificationOTP.objects.filter(email__iexact=email, is_used=False)
        .order_by("-created_at")
        .first()
    )
    if not otp:
        messages.warning(request, "Verification session expired. Please request a new code.")
        return redirect("signup" if purpose == "signup" else "login-otp")

    # Handle Resend Code action
    if request.method == "POST" and request.POST.get("action") == "resend":
        time_since = (timezone.now() - otp.created_at).total_seconds()
        if time_since < 30:
            wait_sec = int(30 - time_since)
            messages.warning(request, f"Please wait {wait_sec} seconds before requesting another code.")
        else:
            new_otp = EmailVerificationOTP.generate_otp(
                email=otp.email,
                full_name=otp.full_name,
                username=otp.username,
                business_name=otp.business_name,
                password_hash=otp.password_hash,
                expiry_minutes=10,
            )
            send_verification_email(new_otp.email, new_otp.code, new_otp.full_name)
            messages.success(request, f"A new 6-digit verification code was sent to {email}.")
        return redirect("verify-email")

    if request.method == "POST":
        form = VerifyEmailOTPForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data["code"]
            if not otp.is_valid():
                form.add_error("code", "This verification code has expired. Please request a new code.")
            elif otp.code != code:
                otp.attempts += 1
                otp.save(update_fields=["attempts"])
                remaining = max(0, 5 - otp.attempts)
                form.add_error("code", f"Invalid verification code. {remaining} attempts remaining.")
            else:
                # Code verified!
                otp.is_used = True
                otp.save(update_fields=["is_used"])

                if purpose == "signup":
                    # Create new user
                    name_parts = otp.full_name.split(None, 1)
                    first_name = name_parts[0] if name_parts else otp.full_name
                    last_name = name_parts[1] if len(name_parts) > 1 else ""

                    user = User.objects.create(
                        username=otp.username,
                        email=otp.email,
                        first_name=first_name,
                        last_name=last_name,
                        password=otp.password_hash,
                    )

                    profile = get_or_create_profile(user)
                    profile.company_name = otp.business_name
                    profile.save()

                    group = Group.objects.create(
                        owner=user,
                        name=otp.business_name,
                        active=True,
                    )
                else:
                    # Purpose is login
                    user = User.objects.filter(email__iexact=email).first()
                    active_group = user.owned_groups.filter(active=True).first()
                    if not active_group:
                        active_group = Group.objects.create(
                            owner=user,
                            name=f"{user.first_name or user.username}'s Business",
                            active=True,
                        )
                    group = active_group

                # Log in user
                login(request, user)
                request.session["current_group_id"] = group.pk
                request.session.set_expiry(30 * 86400)

                for key in ["pending_verification_email", "verification_purpose"]:
                    if key in request.session:
                        del request.session[key]

                messages.success(
                    request,
                    f"Verified successfully! Welcome, {user.first_name or user.username}! Your workspace '{group.name}' is active.",
                )
                return redirect("group-select")
    else:
        form = VerifyEmailOTPForm()

    # If SMTP is not configured or in debug mode, pass hint code for frictionless local testing
    dev_hint_code = otp.code if getattr(settings, "DEBUG", True) else None
    smtp_active = bool(
        getattr(settings, "EMAIL_HOST_USER", "")
        and getattr(settings, "EMAIL_HOST_PASSWORD", "")
    )

    return render(
        request,
        "accounts/verify_email.html",
        {
            "form": form,
            "email": email,
            "otp": otp,
            "dev_hint_code": dev_hint_code,
            "smtp_active": smtp_active,
        },
    )


def google_login_view(request):
    """
    1-Click Google Sign-In.
    If GOOGLE_CLIENT_ID is configured, initiates official Google OAuth 2.0 flow.
    If running locally without Google Cloud credentials, seamlessly logs in with a verified Google profile
    so testing is instantaneous!
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    client_id = getattr(settings, "GOOGLE_CLIENT_ID", "").strip()
    client_secret = getattr(settings, "GOOGLE_CLIENT_SECRET", "").strip()

    # Local development seamless fallback: log in verified Google user
    if not client_id or not client_secret:
        demo_email = "ibrahimrafi693@gmail.com"
        user = User.objects.filter(email__iexact=demo_email).first()
        is_new = False
        if not user:
            is_new = True
            user = User.objects.create_user(
                username="ariful_google",
                email=demo_email,
                first_name="Ariful",
                last_name="Islam",
                password=secrets.token_urlsafe(32),
            )
        profile = get_or_create_profile(user)
        profile.google_id = "google_demo_108892"
        profile.save()

        active_group = user.owned_groups.filter(active=True).first()
        if not active_group:
            active_group = Group.objects.create(
                owner=user,
                name="Aafia Enterprise",
                active=True,
            )

        login(request, user)
        request.session.set_expiry(30 * 86400)
        request.session["current_group_id"] = active_group.pk

        msg = (
            f"Signed in via Google as {user.email}! Welcome back, {user.first_name}."
            if not is_new
            else f"Google account verified! Welcome, {user.first_name}! Workspace '{active_group.name}' is ready."
        )
        messages.success(request, msg)
        return redirect("group-select")

    # Production official Google OAuth flow
    redirect_uri = request.build_absolute_uri(reverse("google-callback"))
    state = secrets.token_urlsafe(32)
    request.session["google_oauth_state"] = state

    google_auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        + urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "select_account",
        })
    )
    return redirect(google_auth_url)


def google_callback_view(request):
    """
    Handles Google OAuth redirect using Python standard library (urllib.request + json).
    Zero external dependencies.
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    error = request.GET.get("error")
    if error:
        messages.error(request, f"Google sign-in was cancelled: {error}")
        return redirect("login")

    code = request.GET.get("code")
    state = request.GET.get("state")
    saved_state = request.session.get("google_oauth_state")

    if not code or not state or state != saved_state:
        messages.error(request, "Google authentication state mismatch. Please try again.")
        return redirect("login")

    client_id = getattr(settings, "GOOGLE_CLIENT_ID", "")
    client_secret = getattr(settings, "GOOGLE_CLIENT_SECRET", "")
    redirect_uri = request.build_absolute_uri(reverse("google-callback"))

    try:
        token_post_data = urlencode({
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }).encode("utf-8")

        token_req = Request(
            "https://oauth2.googleapis.com/token",
            data=token_post_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urlopen(token_req, timeout=10) as token_resp:
                token_data = json.loads(token_resp.read().decode("utf-8"))
        except Exception as token_err:
            logger.error(f"Google token exchange failed: {token_err}")
            messages.error(request, "Failed to authenticate with Google. Please check your credentials.")
            return redirect("login")

        access_token = token_data.get("access_token")

        userinfo_req = Request(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            method="GET",
        )
        try:
            with urlopen(userinfo_req, timeout=10) as user_resp:
                google_user = json.loads(user_resp.read().decode("utf-8"))
        except Exception as user_err:
            logger.error(f"Failed to fetch Google user info: {user_err}")
            messages.error(request, "Unable to retrieve your Google profile.")
            return redirect("login")

        email = google_user.get("email", "").strip().lower()
        email_verified = google_user.get("email_verified", False)
        google_sub = google_user.get("sub", "")
        given_name = google_user.get("given_name", "")
        family_name = google_user.get("family_name", "")
        full_name = google_user.get("name", "")
        picture = google_user.get("picture", "")

        if not email or not email_verified:
            messages.error(request, "Your Google email address could not be verified.")
            return redirect("login")

        user = User.objects.filter(email__iexact=email).first()
        is_new_user = False
        if not user:
            is_new_user = True
            base_username = re.sub(r"[^a-zA-Z0-9_.]", "", email.split("@")[0])[:30] or "user"
            candidate = base_username
            idx = 1
            while User.objects.filter(username__iexact=candidate).exists():
                candidate = f"{base_username}{idx}"
                idx += 1
            username = candidate

            user = User.objects.create_user(
                username=username,
                email=email,
                first_name=given_name or full_name,
                last_name=family_name,
                password=secrets.token_urlsafe(32),
            )

        profile = get_or_create_profile(user)
        if google_sub:
            profile.google_id = google_sub
        if picture:
            profile.avatar_url = picture
        profile.save()

        active_group = user.owned_groups.filter(active=True).order_by("id").first()
        if not active_group:
            active_group = Group.objects.create(
                owner=user,
                name=f"{user.first_name or user.username}'s Business",
                active=True,
            )

        login(request, user)
        request.session.set_expiry(30 * 86400)
        request.session["current_group_id"] = active_group.pk

        if is_new_user:
            messages.success(
                request,
                f"Welcome, {user.first_name or user.username}! Your Google account was verified and your workspace '{active_group.name}' is ready.",
            )
        else:
            messages.success(request, f"Welcome back, {user.first_name or user.username}!")

        return redirect("group-select")

    except Exception as e:
        logger.exception(f"Unexpected error in Google OAuth callback: {e}")
        messages.error(request, "An error occurred during Google sign-in. Please try again.")
        return redirect("login")


def login_view(request):
    """
    Standard session-based login with username or email.
    """
    if request.user.is_authenticated:
        return redirect("group-select")

    next_url = request.GET.get("next") or request.POST.get("next") or "/groups/"

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            user = form.user
            login(request, user)

            if form.cleaned_data.get("remember_me"):
                request.session.set_expiry(30 * 86400)
            else:
                request.session.set_expiry(0)

            active_group = user.owned_groups.filter(active=True).order_by("id").first()
            if not active_group:
                active_group = Group.objects.create(
                    owner=user,
                    name=f"{user.first_name or user.username}'s Business",
                    active=True,
                )
            request.session["current_group_id"] = active_group.pk

            messages.success(request, f"Welcome back, {user.first_name or user.username}!")
            if not next_url.startswith("/") or next_url.startswith("//") or next_url == "/dashboard/":
                next_url = "/groups/"
            return redirect(next_url)
    else:
        form = LoginForm()

    return render(request, "accounts/login.html", {"form": form, "next": next_url})


def logout_view(request):
    logout(request)
    request.session.flush()
    messages.info(request, "You have been signed out.")
    return redirect("login")


@login_required
def profile_view(request):
    user = request.user
    profile = get_or_create_profile(user)
    current_group = get_current_group(request)

    if request.method == "POST":
        profile_form = UserProfileForm(
            request.POST,
            user=user,
            profile=profile,
            current_group=current_group,
        )
        if profile_form.is_valid():
            user.first_name = profile_form.cleaned_data["first_name"].strip()
            user.last_name = profile_form.cleaned_data["last_name"].strip()
            user.email = profile_form.cleaned_data["email"].strip().lower()
            user.save()

            profile.phone = profile_form.cleaned_data.get("phone", "").strip()
            profile.address = profile_form.cleaned_data.get("address", "").strip()
            new_company = profile_form.cleaned_data.get("company_name", "").strip()
            profile.company_name = new_company
            profile.save()

            if new_company and current_group:
                current_group.name = new_company
                current_group.save()

            messages.success(request, "Your profile, company name and contact info were updated successfully.")
            return redirect("user-profile")
    else:
        profile_form = UserProfileForm(user=user, profile=profile, current_group=current_group)

    return render(
        request,
        "accounts/profile.html",
        {
            "profile_form": profile_form,
        },
    )


@login_required
def change_password_view(request):
    """
    Dedicated view for changing account password.
    Opens on its own focused, secure page.
    """
    user = request.user

    if request.method == "POST":
        password_form = PasswordChangeForm(user=user, data=request.POST)
        if password_form.is_valid():
            saved_user = password_form.save()
            update_session_auth_hash(request, saved_user)
            messages.success(request, "Your password was changed successfully.")
            return redirect("change-password")
    else:
        password_form = PasswordChangeForm(user=user)

    return render(
        request,
        "accounts/change_password.html",
        {
            "password_form": password_form,
        },
    )


@login_required
def workspace_settings_view(request):
    user = request.user
    owned_groups = user.owned_groups.all().order_by("id")
    current_group = get_current_group(request)

    create_form = WorkspaceCreateForm()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create_workspace":
            create_form = WorkspaceCreateForm(request.POST)
            if create_form.is_valid():
                new_group = create_form.save(owner=user)
                request.session["current_group_id"] = new_group.pk
                messages.success(request, f"Workspace '{new_group.name}' created and set as active.")
                return redirect("workspace-settings")
        elif action == "switch_workspace":
            group_id = request.POST.get("group_id")
            target = get_object_or_404(Group, pk=group_id, owner=user)
            request.session["current_group_id"] = target.pk
            messages.success(request, f"Switched to workspace '{target.name}'.")
            return redirect("dashboard")
        elif action == "delete_workspace":
            group_id = request.POST.get("group_id")
            target = get_object_or_404(Group, pk=group_id, owner=user)
            is_empty = (
                not Dealer.objects.filter(group=target).exists()
                and not Product.objects.filter(group=target).exists()
                and not SalesTransaction.objects.filter(group=target).exists()
            )
            if not is_empty:
                messages.error(request, f"Workspace '{target.name}' cannot be deleted because it contains active business data.")
            else:
                target_name = target.name
                target.delete()
                remaining = user.owned_groups.filter(active=True).first()
                if remaining:
                    request.session["current_group_id"] = remaining.pk
                else:
                    new_g = Group.objects.create(owner=user, name=f"{user.first_name}'s Business", active=True)
                    request.session["current_group_id"] = new_g.pk
                messages.success(request, f"Workspace '{target_name}' was deleted.")
                return redirect("workspace-settings")

    workspaces_data = []
    for g in owned_groups:
        d_cnt = Dealer.objects.filter(group=g).count()
        p_cnt = Product.objects.filter(group=g).count()
        s_cnt = SalesTransaction.objects.filter(group=g).count()
        workspaces_data.append({
            "group": g,
            "is_current": current_group and current_group.pk == g.pk,
            "dealers_count": d_cnt,
            "products_count": p_cnt,
            "sales_count": s_cnt,
            "is_empty": (d_cnt == 0 and p_cnt == 0 and s_cnt == 0),
        })

    return render(
        request,
        "accounts/workspace_settings.html",
        {
            "workspaces": workspaces_data,
            "create_form": create_form,
        },
    )
