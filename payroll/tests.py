from datetime import date
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse

from dealers.models import Group
from payroll.models import Employee, EmployeeAttendance, MonthlySalary, SalaryPayment, EmployeeDocument
from payroll.services import get_employee_attendance_calendar, get_employee_month_salary


class EmployeeAttendanceTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.group = Group.objects.create(name="Aafia Foods")
        session = self.client.session
        session["current_group_id"] = self.group.id
        session.save()

        self.employee = Employee.objects.create(
            group=self.group,
            employee_id="EMP-001",
            name="Md. Karim",
            designation="Sales Representative",
            phone="01700000000",
            monthly_salary=Decimal("25000.00"),
            status="Active",
        )

    def test_attendance_service_calendar(self):
        # Mark day 1 as Present, day 2 as Absent, day 6 (Friday) as Holiday
        EmployeeAttendance.objects.create(
            group=self.group,
            employee=self.employee,
            date=date(2026, 11, 1),
            status="Present",
            note="On duty",
        )
        EmployeeAttendance.objects.create(
            group=self.group,
            employee=self.employee,
            date=date(2026, 11, 2),
            status="Absent",
            note="Sick leave",
        )
        EmployeeAttendance.objects.create(
            group=self.group,
            employee=self.employee,
            date=date(2026, 11, 6),
            status="Holiday",
            note="Friday Weekend",
        )

        cal_data = get_employee_attendance_calendar(self.group, self.employee, "2026-11")
        self.assertEqual(cal_data["present_count"], 1)
        self.assertEqual(cal_data["absent_count"], 1)
        self.assertEqual(cal_data["holiday_count"], 4)  # All 4 Fridays count as holidays by default
        self.assertEqual(cal_data["total_fridays"], 4)
        self.assertEqual(cal_data["working_days"], 26)
        self.assertEqual(cal_data["total_days"], 30)
        self.assertEqual(cal_data["unmarked_count"], 27)
        self.assertEqual(cal_data["attendance_rate"], 50.0)
        self.assertEqual(cal_data["prev_month"], "2026-10")
        self.assertEqual(cal_data["next_month"], "2026-12")

    def test_employee_attendance_update_ajax(self):
        url = reverse("payroll:employee-attendance-update", args=[self.employee.id])
        response = self.client.post(
            url,
            {
                "date": "2026-11-10",
                "status": "Present",
                "note": "Reported on time",
                "ajax": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["status"], "Present")
        self.assertEqual(data["stats"]["present_count"], 1)

        # Verify DB
        att = EmployeeAttendance.objects.get(employee=self.employee, date=date(2026, 11, 10))
        self.assertEqual(att.status, "Present")
        self.assertEqual(att.note, "Reported on time")

        # Now clear it
        response2 = self.client.post(
            url,
            {
                "date": "2026-11-10",
                "status": "Clear",
                "note": "",
                "ajax": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response2.status_code, 200)
        data2 = response2.json()
        self.assertTrue(data2["success"])
        self.assertEqual(data2["status"], "")
        self.assertFalse(EmployeeAttendance.objects.filter(employee=self.employee, date=date(2026, 11, 10)).exists())

    def test_employee_attendance_batch_actions(self):
        batch_url = reverse("payroll:employee-attendance-batch", args=[self.employee.id])

        # 1. Mark Fridays as Holiday
        response = self.client.post(
            batch_url,
            {"month": "2026-11", "action": "mark_fridays_holiday"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        friday_count = EmployeeAttendance.objects.filter(
            employee=self.employee, status="Holiday", date__year=2026, date__month=11
        ).count()
        self.assertEqual(friday_count, 4)  # Nov 2026 has 4 Fridays: 6, 13, 20, 27

        # 2. Fill unmarked as Present
        response2 = self.client.post(
            batch_url,
            {"month": "2026-11", "action": "mark_unmarked_present"},
            follow=True,
        )
        self.assertEqual(response2.status_code, 200)
        present_count = EmployeeAttendance.objects.filter(
            employee=self.employee, status="Present", date__year=2026, date__month=11
        ).count()
        self.assertEqual(present_count, 26)  # 30 total - 4 fridays = 26

        # 3. Clear Month
        response3 = self.client.post(
            batch_url,
            {"month": "2026-11", "action": "clear_month"},
            follow=True,
        )
        self.assertEqual(response3.status_code, 200)
        total_count = EmployeeAttendance.objects.filter(
            employee=self.employee, date__year=2026, date__month=11
        ).count()
        self.assertEqual(total_count, 0)

    def test_employee_detail_page_renders_attendance(self):
        detail_url = reverse("payroll:employee-detail", args=[self.employee.id])
        
        # Test Overview tab has attendance widget
        response_overview = self.client.get(f"{detail_url}?tab=overview&month=2026-11")
        self.assertEqual(response_overview.status_code, 200)
        self.assertContains(response_overview, "Monthly Attendance")
        self.assertContains(response_overview, "Attendance Calendar")

        # Test Attendance Calendar tab
        response_att = self.client.get(f"{detail_url}?tab=attendance&month=2026-11")
        self.assertEqual(response_att.status_code, 200)
        self.assertContains(response_att, "Total Present")
        self.assertContains(response_att, "Total Absent")
        self.assertContains(response_att, "Working Days")
        self.assertContains(response_att, "Fridays (Off-days)")
        self.assertContains(response_att, "November 2026")
        self.assertContains(response_att, "attendance-modal")

    def test_attendance_with_unicode_note_and_isolation(self):
        emp2 = Employee.objects.create(
            group=self.group,
            employee_id="EMP-002",
            name="Rahim Mia",
            designation="Driver",
            phone="01800000000",
            monthly_salary=Decimal("18000.00"),
            status="Active",
        )
        url = reverse("payroll:employee-attendance-update", args=[self.employee.id])
        # Update with Bengali note
        response = self.client.post(
            url,
            {
                "date": "2026-11-15",
                "status": "Absent",
                "note": "অসুস্থতার কারণে ছুটি",
                "ajax": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["note"], "অসুস্থতার কারণে ছুটি")

        # Verify emp2 has no attendance on that date
        self.assertFalse(EmployeeAttendance.objects.filter(employee=emp2, date=date(2026, 11, 15)).exists())
        self.assertTrue(EmployeeAttendance.objects.filter(employee=self.employee, date=date(2026, 11, 15)).exists())

    def test_standard_form_attendance_update(self):
        url = reverse("payroll:employee-attendance-update", args=[self.employee.id])
        # Standard POST without AJAX header
        response = self.client.post(
            url,
            {
                "date": "2026-11-20",
                "status": "Holiday",
                "note": "Govt Holiday",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        att = EmployeeAttendance.objects.get(employee=self.employee, date=date(2026, 11, 20))
        self.assertEqual(att.status, "Holiday")
        self.assertEqual(att.note, "Govt Holiday")

    def test_attendance_based_salary_calculation(self):
        # Create an employee with 10,000 monthly salary
        emp = Employee.objects.create(
            group=self.group,
            employee_id="EMP-100",
            name="Test Worker",
            designation="Helper",
            phone="01900000000",
            monthly_salary=Decimal("10000.00"),
            status="Active",
        )

        # Mark 3 days absent on working days in November 2026 (Nov has 30 days, 4 Fridays -> 26 working days)
        # Daily rate = 10,000 / 26 = 384.62
        for d in [5, 12, 19]:
            EmployeeAttendance.objects.create(
                group=self.group,
                employee=emp,
                date=date(2026, 11, d),
                status="Absent",
                note="Uninformed leave",
            )

        # Mark 3 regular Fridays as Holiday
        for d in [13, 20, 27]:
            EmployeeAttendance.objects.create(
                group=self.group,
                employee=emp,
                date=date(2026, 11, d),
                status="Holiday",
                note="Weekly holiday",
            )

        # Mark 1 Friday (Nov 6) as Present -> Holiday duty / Overtime!
        EmployeeAttendance.objects.create(
            group=self.group,
            employee=emp,
            date=date(2026, 11, 6),
            status="Present",
            note="Friday emergency market duty",
        )

        summary = get_employee_month_salary(self.group, emp, "2026-11")

        self.assertEqual(summary["days_in_month"], 30)
        self.assertEqual(summary["total_fridays"], 4)
        self.assertEqual(summary["working_days"], 26)
        self.assertEqual(summary["per_day_salary"], Decimal("384.62"))
        self.assertEqual(summary["absent_days"], 3)
        self.assertEqual(summary["overtime_days"], 1)
        # 3 * 384.62 = 1153.86 deduction
        self.assertEqual(summary["absent_deduction"], Decimal("1153.86"))
        # 1 * 384.62 = 384.62 overtime pay
        self.assertEqual(summary["overtime_pay"], Decimal("384.62"))
        # 10000 - 1153.86 + 384.62 = 9230.76
        self.assertEqual(summary["gross_earned_salary"], Decimal("9230.76"))
        self.assertEqual(summary["net_payable"], Decimal("9230.76"))
        self.assertEqual(summary["remaining_salary"], Decimal("9230.76"))

    def test_reset_payroll_data(self):
        reset_url = reverse("payroll:payroll-reset")

        # Create another group to verify group isolation
        other_group = Group.objects.create(name="Other Enterprise")
        other_emp = Employee.objects.create(
            group=other_group,
            employee_id="EMP-999",
            name="Other Staff",
            phone="01600000000",
            monthly_salary=Decimal("15000.00"),
        )

        # 1. GET request should return 405 Method Not Allowed without deleting
        get_resp = self.client.get(reset_url)
        self.assertEqual(get_resp.status_code, 405)
        self.assertTrue(Employee.objects.filter(id=self.employee.id).exists())

        # 2. POST without "YES" should fail to delete
        post_fail = self.client.post(reset_url, {"confirm_phrase": "NO"})
        self.assertEqual(post_fail.status_code, 302)
        self.assertTrue(Employee.objects.filter(id=self.employee.id).exists())

        # 3. POST with "YES" deletes all universal payroll data
        post_ok = self.client.post(reset_url, {"confirm_phrase": "YES"}, follow=True)
        self.assertEqual(post_ok.status_code, 200)
        self.assertFalse(Employee.objects.filter(id=self.employee.id).exists())
        self.assertFalse(Employee.objects.filter(id=other_emp.id).exists())
        self.assertEqual(EmployeeAttendance.objects.count(), 0)

    def test_employee_delete(self):
        delete_url = reverse("payroll:employee-delete", args=[self.employee.id])

        # 1. GET should be rejected with 405 Method Not Allowed
        get_resp = self.client.get(delete_url)
        self.assertEqual(get_resp.status_code, 405)
        self.assertTrue(Employee.objects.filter(id=self.employee.id).exists())

        # 2. Add records that reference Employee with PROTECT and CASCADE
        EmployeeAttendance.objects.create(
            group=self.group,
            employee=self.employee,
            date=date(2026, 11, 1),
            status="Present",
        )
        monthly_salary = MonthlySalary.objects.create(
            group=self.group,
            employee=self.employee,
            salary_month="2026-11",
            base_salary=Decimal("25000.00"),
        )
        SalaryPayment.objects.create(
            group=self.group,
            employee=self.employee,
            transaction_id="TXN-202611-TEST01",
            salary_month="2026-11",
            payment_type="Weekly",
            payment_method="Cash",
            amount=Decimal("5000.00"),
            payment_date=date(2026, 11, 7),
        )
        self.assertEqual(EmployeeAttendance.objects.filter(employee=self.employee).count(), 1)
        self.assertEqual(SalaryPayment.objects.filter(employee=self.employee).count(), 1)

        # 3. POST without confirmation phrase 'YES' must fail
        bad_post = self.client.post(delete_url, {"confirm_phrase": "NO"}, follow=True)
        self.assertEqual(bad_post.status_code, 200)
        self.assertTrue(Employee.objects.filter(id=self.employee.id).exists())

        # 4. POST with confirm_phrase='YES' deletes the employee and all related records without ProtectedError
        good_post = self.client.post(delete_url, {"confirm_phrase": "YES"}, follow=True)
        self.assertEqual(good_post.status_code, 200)
        self.assertFalse(Employee.objects.filter(id=self.employee.id).exists())
        self.assertEqual(EmployeeAttendance.objects.filter(employee_id=self.employee.id).count(), 0)
        self.assertEqual(SalaryPayment.objects.filter(employee_id=self.employee.id).count(), 0)
        self.assertEqual(MonthlySalary.objects.filter(employee_id=self.employee.id).count(), 0)

    def test_realtime_ajax_attendance_and_payment_updates(self):
        # Create an employee with 26,000 monthly salary in November 2026 (26 working days = 1000/day)
        emp = Employee.objects.create(
            group=self.group,
            employee_id="EMP-777",
            name="Realtime Tester",
            phone="01500000000",
            monthly_salary=Decimal("26000.00"),
            status="Active",
        )

        att_url = reverse("payroll:employee-attendance-update", args=[emp.id])

        # Mark 1 day Absent via AJAX (Thursday, 2026-11-05)
        resp = self.client.post(
            att_url,
            {
                "date": "2026-11-05",
                "status": "Absent",
                "note": "Uninformed",
                "ajax": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertIn("financials", data)
        # 26,000 / 26 = 1000.00/day. Deducts 1000.00 immediately
        self.assertEqual(data["financials"]["working_days"], 26)
        self.assertEqual(data["financials"]["per_day_salary"], 1000.00)
        self.assertEqual(data["financials"]["absent_deduction"], 1000.00)
        self.assertEqual(data["financials"]["remaining_salary"], 25000.00)

        # Record a 5000 Payment via AJAX
        pay_url = reverse("payroll:payment-create")
        resp_pay = self.client.post(
            pay_url,
            {
                "employee": emp.id,
                "salary_month": "2026-11",
                "payment_date": "2026-11-06",
                "amount": "5000.00",
                "payment_type": "Weekly",
                "payment_method": "Cash",
                "reference_no": "TRX-12345",
                "notes": "Fast payout",
                "ajax": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp_pay.status_code, 200)
        pay_data = resp_pay.json()
        self.assertTrue(pay_data["success"])
        self.assertIn("financials", pay_data)
        # Total paid becomes 5000.00, remaining becomes 20000.00
        self.assertEqual(pay_data["financials"]["total_paid"], 5000.00)
        self.assertEqual(pay_data["financials"]["remaining_salary"], 20000.00)

    def test_staff_photo_upload_and_removal(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Create dummy image
        buf = io.BytesIO()
        img = Image.new("RGB", (120, 120), color="blue")
        img.save(buf, format="JPEG")
        photo_file = SimpleUploadedFile("profile.jpg", buf.getvalue(), content_type="image/jpeg")

        create_url = reverse("payroll:employee-create")
        resp = self.client.post(
            create_url,
            {
                "name": "Arif Hossain",
                "phone": "01711223344",
                "designation": "Sales Executive",
                "monthly_salary": "20000.00",
                "joining_date": "2026-11-01",
                "status": "Active",
                "address": "Dhaka, Bangladesh",
                "photo_file": photo_file,
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        emp = Employee.objects.get(name="Arif Hossain")
        self.assertTrue(emp.photo.startswith("data:image/jpeg;base64,"))

        # Check detail page renders the photo
        detail_url = reverse("payroll:employee-detail", args=[emp.id])
        resp_detail = self.client.get(detail_url)
        self.assertEqual(resp_detail.status_code, 200)
        self.assertContains(resp_detail, "data:image/jpeg;base64,")

        # Edit and remove photo
        edit_url = reverse("payroll:employee-edit", args=[emp.id])
        resp_edit = self.client.post(
            edit_url,
            {
                "name": "Arif Hossain",
                "phone": "01711223344",
                "designation": "Sales Executive",
                "monthly_salary": "20000.00",
                "joining_date": "2026-11-01",
                "status": "Active",
                "address": "Dhaka, Bangladesh",
                "remove_photo": "true",
            },
            follow=True,
        )
        self.assertEqual(resp_edit.status_code, 200)
        emp.refresh_from_db()
        self.assertEqual(emp.photo, "")

    def test_personal_documents_kyc_management(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Helper image file
        buf = io.BytesIO()
        img = Image.new("RGB", (100, 100), color="green")
        img.save(buf, format="JPEG")
        dummy_file = SimpleUploadedFile("nid_front.jpg", buf.getvalue(), content_type="image/jpeg")

        upload_url = reverse("payroll:document-upload", args=[self.employee.id])

        # 1. Upload Staff NID
        resp_nid = self.client.post(
            upload_url,
            {
                "document_type": "National ID (NID)",
                "title": "Staff Smart NID Front and Back",
                "document_number": "19941234567890",
                "file": dummy_file,
                "notes": "Verified against voter database",
            },
            follow=True,
        )
        self.assertEqual(resp_nid.status_code, 200)
        nid_doc = EmployeeDocument.objects.get(employee=self.employee, document_type="National ID (NID)")
        self.assertEqual(nid_doc.document_number, "19941234567890")
        self.assertTrue(nid_doc.file_data.startswith("data:image/jpeg;base64,"))

        # 2. Upload Father's NID
        dummy_file.seek(0)
        resp_father = self.client.post(
            upload_url,
            {
                "document_type": "Father's NID",
                "title": "Father NID Copy",
                "document_number": "19601234567890",
                "file": dummy_file,
            },
            follow=True,
        )
        self.assertEqual(resp_father.status_code, 200)

        # 3. Upload Mother's NID
        dummy_file.seek(0)
        resp_mother = self.client.post(
            upload_url,
            {
                "document_type": "Mother's NID",
                "title": "Mother NID Copy",
                "document_number": "19651234567890",
                "file": dummy_file,
            },
            follow=True,
        )
        self.assertEqual(resp_mother.status_code, 200)

        # 4. Upload Passport
        dummy_file.seek(0)
        resp_pass = self.client.post(
            upload_url,
            {
                "document_type": "Passport",
                "title": "Staff Passport Copy",
                "document_number": "A01234567",
                "file": dummy_file,
            },
            follow=True,
        )
        self.assertEqual(resp_pass.status_code, 200)

        # Verify all 4 documents exist
        self.assertEqual(self.employee.documents.count(), 4)

        # Verify personal documents tab rendering
        detail_url = reverse("payroll:employee-detail", args=[self.employee.id])
        resp_tab = self.client.get(f"{detail_url}?tab=documents")
        self.assertEqual(resp_tab.status_code, 200)
        self.assertContains(resp_tab, "Staff Smart NID Front and Back")
        self.assertContains(resp_tab, "Father NID Copy")
        self.assertContains(resp_tab, "Mother NID Copy")
        self.assertContains(resp_tab, "Staff Passport Copy")
        self.assertContains(resp_tab, "19941234567890")
        self.assertContains(resp_tab, "Personal Documents")

        # 5. Delete Staff NID
        delete_url = reverse("payroll:document-delete", args=[self.employee.id, nid_doc.id])
        resp_del = self.client.post(delete_url, follow=True)
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(self.employee.documents.count(), 3)
        self.assertFalse(EmployeeDocument.objects.filter(id=nid_doc.id).exists())
