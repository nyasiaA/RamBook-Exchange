
import os
import unittest

# Use an in-memory SQLite database for automated tests.
os.environ["DATABASE_URL"] = "sqlite://"

from app import app, db, Student, Textbook, ExchangeRequest, BookReturn


class RamBookAppTests(unittest.TestCase):
    """Automated route and database tests for RamBook Exchange."""

    def setUp(self):
        app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False,
            SECRET_KEY="test-secret-key",
            LOGIN_DISABLED=False,
        )

        self.app_context = app.app_context()
        self.app_context.push()

        db.session.remove()
        db.drop_all()
        db.create_all()

        self.client = app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def create_student(
        self,
        first_name="Test",
        last_name="Student",
        student_id="123456789",
        email="test@rams.wssu.edu",
        password="Password123"
    ):
        student = Student(
            first_name=first_name,
            last_name=last_name,
            student_id=student_id,
            email=email,
        )
        student.set_password(password)
        db.session.add(student)
        db.session.commit()
        return student

    def login(self, email="test@rams.wssu.edu", password="Password123"):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def create_book(self, seller, **overrides):
        values = {
            "title": "Introduction to Computer Science",
            "author": "Jane Author",
            "isbn": "9781234567890",
            "course": "CSC 1310",
            "category": "technology",
            "condition": "Good",
            "listing_type": "sell",
            "price": 25.00,
            "description": "A gently used textbook.",
            "seller_id": seller.id,
        }
        values.update(overrides)
        book = Textbook(**values)
        db.session.add(book)
        db.session.commit()
        return book

    def test_homepage_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

    def test_marketplace_loads(self):
        response = self.client.get("/marketplace")
        self.assertEqual(response.status_code, 200)

    def test_registration_creates_account_and_logs_user_in(self):
        response = self.client.post(
            "/register",
            data={
                "firstName": "Avery",
                "lastName": "Ram",
                "studentID": "900000001",
                "email": "AVERY@RAMS.WSSU.EDU",
                "password": "Password123",
                "confirmPassword": "Password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        student = Student.query.filter_by(
            email="avery@rams.wssu.edu"
        ).first()
        self.assertIsNotNone(student)
        self.assertTrue(student.check_password("Password123"))

    def test_registration_rejects_short_password(self):
        response = self.client.post(
            "/register",
            data={
                "firstName": "Avery",
                "lastName": "Ram",
                "studentID": "900000002",
                "email": "avery2@rams.wssu.edu",
                "password": "short",
                "confirmPassword": "short",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            Student.query.filter_by(email="avery2@rams.wssu.edu").first()
        )

    def test_registration_rejects_password_mismatch(self):
        response = self.client.post(
            "/register",
            data={
                "firstName": "Avery",
                "lastName": "Ram",
                "studentID": "900000003",
                "email": "avery3@rams.wssu.edu",
                "password": "Password123",
                "confirmPassword": "Different123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            Student.query.filter_by(email="avery3@rams.wssu.edu").first()
        )

    def test_registration_rejects_duplicate_email(self):
        self.create_student()
        response = self.client.post(
            "/register",
            data={
                "firstName": "Other",
                "lastName": "Student",
                "studentID": "987654321",
                "email": "test@rams.wssu.edu",
                "password": "Password123",
                "confirmPassword": "Password123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Student.query.count(), 1)

    def test_login_rejects_invalid_password(self):
        self.create_student()
        response = self.client.post(
            "/login",
            data={"email": "test@rams.wssu.edu", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Invalid email or password", response.data)

    def test_dashboard_requires_login(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_and_logout(self):
        self.create_student()
        response = self.login()
        self.assertEqual(response.status_code, 200)

        dashboard_response = self.client.get("/dashboard")
        self.assertEqual(dashboard_response.status_code, 200)

        logout_response = self.client.get("/logout", follow_redirects=True)
        self.assertEqual(logout_response.status_code, 200)

        protected_response = self.client.get("/dashboard")
        self.assertEqual(protected_response.status_code, 302)

    def test_marketplace_displays_available_book(self):
        seller = self.create_student()
        self.create_book(seller)
        response = self.client.get("/marketplace")
        self.assertEqual(response.status_code, 200)

    def test_book_details_returns_404_for_missing_book(self):
        response = self.client.get("/books/99999")
        self.assertEqual(response.status_code, 404)

    def test_add_book_requires_login(self):
        response = self.client.get("/books/add")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_logged_in_student_can_add_book(self):
        self.create_student()
        self.login()
        response = self.client.post(
            "/books/add",
            data={
                "title": "Database Systems",
                "author": "A. Writer",
                "isbn": "111222333",
                "course": "CSC 3310",
                "category": "technology",
                "condition": "Like New",
                "listingType": "sell",
                "price": "30",
                "description": "Clean copy",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(
            Textbook.query.filter_by(title="Database Systems").first()
        )

    def test_student_cannot_edit_another_students_book(self):
        owner = self.create_student()
        book = self.create_book(owner)

        self.create_student(
            first_name="Second",
            student_id="222222222",
            email="second@rams.wssu.edu",
        )

        self.login(email="second@rams.wssu.edu")
        response = self.client.get(
            f"/books/{book.id}/edit",
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            db.session.get(Textbook, book.id).title,
            "Introduction to Computer Science",
        )

    def test_student_can_request_another_students_book(self):
        seller = self.create_student()
        book = self.create_book(seller)

        self.create_student(
            first_name="Buyer",
            student_id="222222222",
            email="buyer@rams.wssu.edu",
        )

        self.login(email="buyer@rams.wssu.edu")
        response = self.client.post(
            f"/books/{book.id}/request",
            data={"request_type": "Purchase"},
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ExchangeRequest.query.count(), 1)
        self.assertEqual(
            ExchangeRequest.query.first().request_type,
            "Purchase",
        )

    def test_student_cannot_request_own_book(self):
        seller = self.create_student()
        book = self.create_book(seller)

        self.login()
        self.client.post(
            f"/books/{book.id}/request",
            data={"request_type": "Purchase"},
        )

        self.assertEqual(ExchangeRequest.query.count(), 0)

    def test_return_schedule_creates_return_record(self):
        response = self.client.post(
            "/returns/schedule",
            data={
                "studentName": "Avery Ram",
                "studentID": "900000010",
                "email": "avery@rams.wssu.edu",
                "bookTitle": "Biology",
                "isbn": "123456789",
                "orderNumber": "ORD-100",
                "condition": "Good",
                "returnDate": "2026-12-10",
            },
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        record = BookReturn.query.filter_by(
            email="avery@rams.wssu.edu"
        ).first()
        self.assertIsNotNone(record)
        self.assertTrue(record.return_code.startswith("RAM-"))

    def test_return_tracking_finds_existing_return(self):
        record = BookReturn(
            return_code="RAM-123456",
            student_name="Avery Ram",
            student_id_number="900000010",
            email="avery@rams.wssu.edu",
            book_title="Biology",
            isbn="123456789",
            order_number="ORD-100",
            condition="Good",
            return_date="2026-12-10",
        )

        db.session.add(record)
        db.session.commit()

        response = self.client.post(
            "/returns/track",
            data={"returnCode": "ram-123456"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"RAM-123456", response.data)

    def test_return_tracking_reports_unknown_code(self):
        response = self.client.post(
            "/returns/track",
            data={"returnCode": "RAM-999999"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Return code not found", response.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
