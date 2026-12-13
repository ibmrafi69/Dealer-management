from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse

from accounts.models import EmailVerificationOTP
from dealers.models import Dealer, Group, Route
from products.models import Category, Product

User = get_user_model()


class AuthenticationAndSaaSTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_signup_creates_user_and_isolated_workspace(self):
        signup_data = {
            "full_name": "Rahim Khan",
            "email": "rahim@distributor.com",
            "username": "rahimk",
            "business_name": "Rahim Distribution Ltd",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
        }
        # Step 1: Submit signup form, expects redirect to verify-email
        response = self.client.post(reverse("signup"), signup_data)
        self.assertRedirects(response, reverse("verify-email"))

        otp = EmailVerificationOTP.objects.filter(email="rahim@distributor.com", is_used=False).first()
        self.assertIsNotNone(otp)

        # Step 2: Submit 6-digit verification code
        verify_resp = self.client.post(reverse("verify-email"), {"code": otp.code})
        self.assertRedirects(verify_resp, reverse("group-select"))

        # Verify user created
        user = User.objects.get(username="rahimk")
        self.assertEqual(user.email, "rahim@distributor.com")
        self.assertEqual(user.first_name, "Rahim")

        # Verify default group workspace created and owned by this user
        group = Group.objects.get(name="Rahim Distribution Ltd")
        self.assertEqual(group.owner, user)
        self.assertEqual(self.client.session.get("current_group_id"), group.pk)

    def test_login_with_email_and_username(self):
        user = User.objects.create_user(
            username="karim123",
            email="karim@enterprise.com",
            password="Password456!",
        )
        group = Group.objects.create(owner=user, name="Karim Trade", active=True)

        # Login with email
        response = self.client.post(reverse("login"), {
            "username_or_email": "karim@enterprise.com",
            "password": "Password456!",
            "remember_me": True,
        })
        self.assertRedirects(response, reverse("group-select"))
        self.assertEqual(self.client.session.get("current_group_id"), group.pk)

        # Logout
        logout_resp = self.client.post(reverse("logout"))
        self.assertRedirects(logout_resp, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_with_email_otp(self):
        user = User.objects.create_user(
            username="salim_otp",
            email="salim@enterprise.com",
            password="Password789!",
            first_name="Salim",
        )
        group = Group.objects.create(owner=user, name="Salim Foods", active=True)

        # Request OTP
        req_resp = self.client.post(reverse("login-otp"), {"email": "salim@enterprise.com"})
        self.assertRedirects(req_resp, reverse("verify-email"))

        otp = EmailVerificationOTP.objects.filter(email="salim@enterprise.com", is_used=False).first()
        self.assertIsNotNone(otp)

        # Verify OTP
        verify_resp = self.client.post(reverse("verify-email"), {"code": otp.code})
        self.assertRedirects(verify_resp, reverse("group-select"))
        self.assertEqual(int(self.client.session.get("_auth_user_id")), user.pk)

    def test_google_login_fallback_dev(self):
        # In dev mode without Google Cloud credentials, 1-click Google login works immediately
        resp = self.client.get(reverse("google-login"))
        self.assertRedirects(resp, reverse("group-select"))
        self.assertIn("_auth_user_id", self.client.session)

    def test_strict_multi_tenant_data_isolation(self):
        # User A
        user_a = User.objects.create_user(username="usera", email="a@co.com", password="PassUserA123!")
        group_a = Group.objects.create(owner=user_a, name="Workspace A", active=True)
        dealer_a = Dealer.objects.create(group=group_a, name="Shop Alpha", code="D-A-001", opening_due=Decimal("5000.00"))

        # User B
        user_b = User.objects.create_user(username="userb", email="b@co.com", password="PassUserB123!")
        group_b = Group.objects.create(owner=user_b, name="Workspace B", active=True)
        dealer_b = Dealer.objects.create(group=group_b, name="Shop Beta", code="D-B-001", opening_due=Decimal("2000.00"))

        # User B logs in
        client_b = Client()
        client_b.login(username="userb", password="PassUserB123!")

        # 1. User B accesses dealer list - MUST only see Shop Beta, NEVER Shop Alpha
        resp = client_b.get(reverse("dealer-list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Shop Beta")
        self.assertNotContains(resp, "Shop Alpha")

        # 2. User B tries IDOR URL tampering to edit User A's dealer - MUST return 404!
        tamper_resp = client_b.get(reverse("dealer-edit", args=[dealer_a.pk]))
        self.assertEqual(tamper_resp.status_code, 404)

        # 3. User B tries IDOR URL tampering to view User A's dealer statement - MUST return 404!
        statement_tamper = client_b.get(reverse("dealer-statement", args=[dealer_a.pk]))
        self.assertEqual(statement_tamper.status_code, 404)

        # 4. User B tries to switch to User A's group - MUST be blocked
        switch_tamper = client_b.post(reverse("group-switch"), {"group_id": group_a.pk})
        self.assertRedirects(switch_tamper, reverse("group-select"))
        # Active group remains group_b
        self.assertNotEqual(client_b.session.get("current_group_id"), group_a.pk)

    def test_unauthenticated_user_redirected_to_login(self):
        # Accessing dashboard without login redirects to login
        resp = self.client.get(reverse("dashboard"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.url.startswith(reverse("login")))

        # Public landing page is accessible
        landing_resp = self.client.get(reverse("home"))
        self.assertEqual(landing_resp.status_code, 200)

    def test_user_profile_get_and_post_updates(self):
        user = User.objects.create_user(
            username="arif_test",
            email="arif@test.com",
            password="SecurePassword999!",
            first_name="Ariful",
            last_name="Islam",
        )
        group = Group.objects.create(owner=user, name="Arif Enterprise", active=True)
        self.client.login(username="arif_test", password="SecurePassword999!")
        self.client.session["current_group_id"] = group.pk

        # GET profile page
        resp = self.client.get(reverse("user-profile"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ariful")
        self.assertContains(resp, "Change Password")
        self.assertContains(resp, "Office / Business Address")

        # POST update profile & company
        post_resp = self.client.post(reverse("user-profile"), {
            "first_name": "Ariful",
            "last_name": "Islam",
            "email": "arif_new@test.com",
            "phone": "01700000000",
            "company_name": "Aafia Trading Co",
            "address": "Dhanmondi, Dhaka",
        })
        self.assertRedirects(post_resp, reverse("user-profile"))

        user.refresh_from_db()
        group.refresh_from_db()
        self.assertEqual(user.email, "arif_new@test.com")
        self.assertEqual(group.name, "Aafia Trading Co")
        self.assertEqual(user.profile.address, "Dhanmondi, Dhaka")
        self.assertEqual(user.profile.phone, "01700000000")

    def test_dedicated_change_password_view(self):
        user = User.objects.create_user(
            username="pass_user",
            email="pass@test.com",
            password="OldPassword123!",
        )
        self.client.login(username="pass_user", password="OldPassword123!")

        # GET change password page
        resp = self.client.get(reverse("change-password"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Change Account Password")

        # POST change password
        post_resp = self.client.post(reverse("change-password"), {
            "old_password": "OldPassword123!",
            "new_password1": "NewSecurePassword456!",
            "new_password2": "NewSecurePassword456!",
        })
        self.assertRedirects(post_resp, reverse("change-password"))

        # Verify new password works
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewSecurePassword456!"))

    def test_group_select_renders_logout_and_user_pill(self):
        user = User.objects.create_user(
            username="arif_ui",
            email="arifui@test.com",
            password="SecurePassword999!",
            first_name="Ariful",
            last_name="Islam",
        )
        Group.objects.create(owner=user, name="Brand Alpha", active=True)
        self.client.login(username="arif_ui", password="SecurePassword999!")

        resp = self.client.get(reverse("group-select"))
        self.assertEqual(resp.status_code, 200)
        # Verify Logout button exists
        self.assertContains(resp, "Logout")
        # Verify user dropdown exists
        self.assertContains(resp, "topbar-user-anchor")
        self.assertContains(resp, "Account &amp; Address")
        self.assertContains(resp, "Change Password")
