import re
from django import forms
from django.contrib.auth import get_user_model, authenticate
from django.core.exceptions import ValidationError
from dealers.models import Group

User = get_user_model()


class SignUpForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        label="Full Name",
        widget=forms.TextInput(attrs={
            "placeholder": "e.g. Rafiul Hasan",
            "class": "form-control",
            "autocomplete": "name",
            "required": True,
        }),
    )
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={
            "placeholder": "you@business.com",
            "class": "form-control",
            "autocomplete": "email",
            "required": True,
        }),
    )
    username = forms.CharField(
        max_length=150,
        required=False,
        label="Username (Optional)",
        widget=forms.TextInput(attrs={
            "placeholder": "Leave blank to use your email",
            "class": "form-control",
            "autocomplete": "username",
        }),
    )
    business_name = forms.CharField(
        max_length=160,
        label="Business / Workspace Name",
        widget=forms.TextInput(attrs={
            "placeholder": "e.g. Aafia Enterprise, New Zealand Dairy Distributorship",
            "class": "form-control",
            "required": True,
        }),
    )
    password = forms.CharField(
        min_length=6,
        label="Password",
        widget=forms.PasswordInput(attrs={
            "placeholder": "Minimum 6 characters",
            "class": "form-control",
            "autocomplete": "new-password",
            "required": True,
        }),
    )
    confirm_password = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            "placeholder": "Re-enter your password",
            "class": "form-control",
            "autocomplete": "new-password",
            "required": True,
        }),
    )

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists. Please log in.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if username and User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken. Please choose another.")
        return username

    def clean_business_name(self):
        name = self.cleaned_data.get("business_name", "").strip()
        if not name:
            raise ValidationError("Business name is required to initialize your workspace.")
        return name

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "Passwords do not match. Please re-enter.")
        return cleaned_data

    def save(self):
        full_name = self.cleaned_data["full_name"].strip()
        email = self.cleaned_data["email"].strip().lower()
        username = self.cleaned_data.get("username", "").strip()
        business_name = self.cleaned_data["business_name"].strip()
        password = self.cleaned_data["password"]

        if not username:
            base_username = re.sub(r"[^a-zA-Z0-9_.]", "", email.split("@")[0])[:30] or "user"
            candidate = base_username
            idx = 1
            while User.objects.filter(username__iexact=candidate).exists():
                candidate = f"{base_username}{idx}"
                idx += 1
            username = candidate

        name_parts = full_name.split(None, 1)
        first_name = name_parts[0] if name_parts else full_name
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )

        group = Group.objects.create(
            owner=user,
            name=business_name,
            active=True,
        )

        return user, group

    def create_verification_otp(self):
        from django.contrib.auth.hashers import make_password
        from .models import EmailVerificationOTP

        full_name = self.cleaned_data["full_name"].strip()
        email = self.cleaned_data["email"].strip().lower()
        username = self.cleaned_data.get("username", "").strip()
        business_name = self.cleaned_data["business_name"].strip()
        raw_password = self.cleaned_data["password"]

        if not username:
            base_username = re.sub(r"[^a-zA-Z0-9_.]", "", email.split("@")[0])[:30] or "user"
            candidate = base_username
            idx = 1
            while User.objects.filter(username__iexact=candidate).exists():
                candidate = f"{base_username}{idx}"
                idx += 1
            username = candidate

        password_hash = make_password(raw_password)

        return EmailVerificationOTP.generate_otp(
            email=email,
            full_name=full_name,
            username=username,
            business_name=business_name,
            password_hash=password_hash,
            expiry_minutes=10,
        )


class VerifyEmailOTPForm(forms.Form):
    code = forms.CharField(
        max_length=6,
        min_length=6,
        label="6-Digit Verification Code",
        widget=forms.TextInput(attrs={
            "placeholder": "123456",
            "class": "form-control otp-code-input",
            "maxlength": "6",
            "pattern": "[0-9]{6}",
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
            "autofocus": True,
            "required": True,
        }),
    )

    def clean_code(self):
        code = self.cleaned_data.get("code", "").strip()
        if not code.isdigit() or len(code) != 6:
            raise ValidationError("Please enter a valid 6-digit numeric verification code.")
        return code


class EmailLoginOTPRequestForm(forms.Form):
    email = forms.EmailField(
        label="Your Account Email",
        widget=forms.EmailInput(attrs={
            "placeholder": "you@business.com",
            "class": "form-control",
            "autocomplete": "email",
            "required": True,
            "autofocus": True,
        }),
    )

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not User.objects.filter(email__iexact=email).exists():
            raise ValidationError("No registered account found with this email address. Please sign up first.")
        return email


class LoginForm(forms.Form):
    username_or_email = forms.CharField(
        label="Username or Email",
        widget=forms.TextInput(attrs={
            "placeholder": "Enter username or email address",
            "class": "form-control",
            "autocomplete": "username",
            "required": True,
            "autofocus": True,
        }),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "placeholder": "Enter your password",
            "class": "form-control",
            "autocomplete": "current-password",
            "required": True,
        }),
    )
    remember_me = forms.BooleanField(
        required=False,
        initial=True,
        label="Remember this device for 30 days",
        widget=forms.CheckboxInput(attrs={"class": "form-checkbox"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        login_input = cleaned_data.get("username_or_email", "").strip()
        password = cleaned_data.get("password", "")

        if login_input and password:
            user = None
            if "@" in login_input:
                user_obj = User.objects.filter(email__iexact=login_input).first()
                if user_obj:
                    user = authenticate(username=user_obj.username, password=password)
            if not user:
                user = authenticate(username=login_input, password=password)

            if not user:
                raise ValidationError("Invalid login credentials. Please check your username/email and password.")
            if not user.is_active:
                raise ValidationError("This account has been deactivated. Please contact support.")

            self.user = user
        return cleaned_data


class UserProfileForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        label="First Name",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "First Name", "required": True}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        label="Last Name",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Last Name"}),
    )
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address", "required": True}),
    )
    company_name = forms.CharField(
        max_length=160,
        required=False,
        label="Primary Business / Company Name",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Aafia Enterprise"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=False,
        label="Phone Number",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 018XXXXXXXX"}),
    )
    address = forms.CharField(
        max_length=255,
        required=False,
        label="Office / Company Address",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Main Road, Station Bazaar"}),
    )

    def __init__(self, *args, user=None, profile=None, current_group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.profile = profile
        self.current_group = current_group
        if user and not self.is_bound:
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["email"].initial = user.email
        if profile and not self.is_bound:
            self.fields["phone"].initial = profile.phone
            self.fields["address"].initial = profile.address
            self.fields["company_name"].initial = (
                current_group.name if current_group else profile.company_name
            )

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if self.user:
            if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
                raise ValidationError("This email is already in use by another account.")
        return email


class WorkspaceCreateForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Apex Brands, Mother Dairy, Distribution Unit 2",
                "required": True,
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()
        if not name:
            raise ValidationError("Workspace name is required.")
        if self.user:
            qs = Group.objects.filter(owner=self.user, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError("You already have a workspace with this name.")
        return name
