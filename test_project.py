"""Repeatable parser, API, report, and bulk UI checks."""

from io import BytesIO
from pathlib import Path
from threading import Thread
from unittest import TestCase, main
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile
import base64
import json
from http.server import ThreadingHTTPServer

from streamlit.testing.v1 import AppTest

from resume_parser.api import ResumeAPIHandler
from resume_parser.evaluation import evaluate
from resume_parser.parser import ResumeParseError, parse_resume
from resume_parser.reports import make_csv, make_xlsx
from resume_parser.review import annotate_records, apply_verified_values, match_requirements, save_verified_values
from resume_parser.storage import authenticate, create_account, get_workspace, init_db, list_workspaces, save_workspace
import resume_parser.storage as storage

ROOT = Path(__file__).parent
SAMPLES = ROOT / "sample_resumes"


class ProjectTests(TestCase):
    def setUp(self):
        import tempfile
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.db"
        self.original_db_path = storage.DB_PATH
        storage.DB_PATH = self.db_path
        init_db(self.db_path)

    def tearDown(self):
        storage.DB_PATH = self.original_db_path
        self.tempdir.cleanup()

    def test_local_accounts_and_saved_draft_are_private_and_resumable(self):
        owner = create_account("Jordan Lee", "Jordan@example.test", "strong-passphrase-1", self.db_path)
        other = create_account("Alex Morgan", "alex@example.test", "different-passphrase-2", self.db_path)
        self.assertEqual(authenticate(owner["email"], "strong-passphrase-1", self.db_path)["member_id"], owner["member_id"])
        self.assertEqual(authenticate(owner["member_id"], "strong-passphrase-1", self.db_path)["email"], owner["email"])
        self.assertIsNone(authenticate(owner["email"], "wrong-password", self.db_path))
        with self.assertRaisesRegex(ValueError, "already exists"):
            create_account("Jordan Lee", "jordan@example.test", "another-strong-passphrase", self.db_path)

        records = [{"name": "Synthetic Candidate", "email": "candidate@example.test"}]
        work_id = save_workspace(owner["member_id"], "First review", "in_progress", records, db_path=self.db_path)
        self.assertIsNone(get_workspace(other["member_id"], work_id, self.db_path))
        saved = get_workspace(owner["member_id"], work_id, self.db_path)
        self.assertEqual(saved["records"], records)
        self.assertEqual(saved["status"], "in_progress")
        save_workspace(owner["member_id"], "First review", "completed", records, work_id, self.db_path)
        self.assertEqual(list_workspaces(owner["member_id"], self.db_path)[0]["status"], "completed")

    def test_application_name_and_dark_brand_are_present(self):
        app_source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn('page_title="Resume Parser Application"', app_source)
        self.assertIn("Resume Parser Application</div>", app_source)
        self.assertIn("--bg:#0b111a", app_source)
        self.assertNotIn("Astra", app_source)

    def test_email_tokens_expire_after_single_use_and_password_reset_works(self):
        user = create_account("Token User", "token@example.test", "initial-password-123", self.db_path)
        token = storage.create_auth_token(user["member_id"], "reset", db_path=self.db_path)
        owner = storage.consume_auth_token(token, "reset", self.db_path)
        self.assertEqual(owner, user["member_id"])
        self.assertIsNone(storage.consume_auth_token(token, "reset", self.db_path))
        storage.reset_password(user["member_id"], "replacement-password-123", self.db_path)
        self.assertIsNone(authenticate(user["email"], "initial-password-123", self.db_path))
        self.assertIsNotNone(authenticate(user["email"], "replacement-password-123", self.db_path))

    def test_export_import_and_retention_setting(self):
        user = create_account("Export User", "export@example.test", "export-password-123", self.db_path)
        work_id = save_workspace(user["member_id"], "Saved", "completed", [{"name": "Candidate"}], db_path=self.db_path)
        payload = storage.export_account_data(user["member_id"], self.db_path)
        self.assertEqual(payload["format"], "resume-parser-account-export-v1")
        other = create_account("Restore User", "restore@example.test", "restore-password-123", self.db_path)
        self.assertEqual(storage.import_account_workspaces(other["member_id"], payload, self.db_path), 1)
        self.assertEqual(list_workspaces(other["member_id"], self.db_path)[0]["records"][0]["name"], "Candidate")
        storage.set_retention(user["member_id"], 90, self.db_path)
        self.assertEqual(storage.account_info(user["member_id"], self.db_path)["retention_days"], 90)
        with storage._database(self.db_path) as db:
            db.execute("UPDATE workspaces SET completed_at='2000-01-01T00:00:00+00:00' WHERE work_id=?", (work_id,))
        self.assertEqual(storage.purge_expired_completed(user["member_id"], self.db_path), 1)

    def test_encrypted_backup_roundtrip_and_wrong_passphrase(self):
        try:
            from resume_parser.backup import decrypt_backup, encrypt_backup
            encrypt_backup({}, "a-long-backup-passphrase")
        except ImportError:
            self.skipTest("cryptography dependency has not been installed in this test environment")
        payload = {"format": "resume-parser-account-export-v1", "workspaces": []}
        encoded = encrypt_backup(payload, "a-long-backup-passphrase")
        self.assertNotIn(b"resume-parser-account-export-v1", encoded)
        self.assertEqual(decrypt_backup(encoded, "a-long-backup-passphrase"), payload)
        with self.assertRaisesRegex(ValueError, "incorrect"):
            decrypt_backup(encoded, "a-different-backup-passphrase")

    def test_candidate_review_status_and_notes_persist(self):
        user = create_account("Review User", "review@example.test", "review-password-123", self.db_path)
        record = {"file_name": "candidate.pdf", "name": "Casey Candidate", "email": "casey@example.test", "phone": "Not found", "education": "BSc", "skills": "Python", "work_experience": "Analyst", "evidence": {}}
        work_id = save_workspace(user["member_id"], "Review batch", "in_progress", [record], db_path=self.db_path)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.session_state["account"] = user
        app.session_state["active_work_id"] = work_id
        app.session_state["work_title"] = "Review batch"
        app.session_state["work_status"] = "in_progress"
        app.session_state["records"] = [record]
        app.session_state["page_select"] = "Candidates"
        app.run()
        next(widget for widget in app.selectbox if widget.label == "Human review status").set_value("Shortlisted")
        next(widget for widget in app.text_input if widget.label == "Candidate name").set_value("Casey Verified")
        next(widget for widget in app.text_area if widget.label == "Private HR notes").set_value("Verify project dates")
        next(widget for widget in app.get("form_submit_button") if widget.label == "Save verified profile and notes").click().run()
        self.assertFalse(app.exception)
        saved = get_workspace(user["member_id"], work_id, self.db_path)
        self.assertEqual(saved["records"][0].get("review_status"), "Shortlisted", repr(dict(app.session_state)))
        self.assertEqual(saved["records"][0].get("review_notes"), "Verify project dates")
        self.assertEqual(saved["records"][0]["name"], "Casey Candidate")
        self.assertEqual(saved["records"][0]["verified_values"]["name"], "Casey Verified")

    def test_human_corrections_preserve_parsed_originals_and_export_both(self):
        from resume_parser.reports import flatten_record
        record = {"name": "Parsed Name", "email": "parsed@example.test"}
        save_verified_values(record, {"name": "Confirmed Name"})
        self.assertEqual(record["name"], "Parsed Name")
        self.assertEqual(apply_verified_values(record)["name"], "Confirmed Name")
        flat = flatten_record(record)
        self.assertEqual(flat["name"], "Confirmed Name")
        self.assertEqual(flat["original_name"], "Parsed Name")
        corrected = {"name": "Not found", "email": "Not found", "phone": "Not found", "education": "Not found", "skills": "Not found", "work_experience": "Not found", "verified_values": {"name": "Confirmed Name", "email": "confirmed@example.test"}}
        annotated = annotate_records([corrected])[0]
        self.assertEqual(annotated["name"], "Not found")
        self.assertEqual(annotated["review_flags"]["missing_fields"], ["phone", "education", "skills", "work_experience"])

    def test_pdf_and_docx_field_extraction(self):
        for filename in ("sample_resume.docx", "sample_resume.pdf"):
            with self.subTest(filename=filename):
                result = parse_resume(filename, (SAMPLES / filename).read_bytes())
                self.assertEqual(result["name"], "Jordan Lee")
                self.assertEqual(result["email"], "jordan.lee@example.test")
                self.assertIn("415 555 0123", result["phone"])
                self.assertIn("Northshore University", result["education"])
                self.assertIn("Python", result["skills"])
                self.assertIn("Data Analyst", result["work_experience"])
                self.assertTrue(result["experience_entries"])
                self.assertIn("Data Analyst", " ".join(result["evidence"]["work_experience"]))
                self.assertIn("jordan.lee@example.test", " ".join(result["evidence"]["email"]))

    def test_review_flags_missing_fields_and_duplicate_contacts(self):
        rows = [
            {"name": "Jordan Lee", "email": "same@example.test", "phone": "+1 415 555 0123", "education": "Not found", "skills": "Python", "work_experience": "Not found"},
            {"name": "Jordan L", "email": "same@example.test", "phone": "+1 (415) 555-0123", "education": "BSc", "skills": "SQL", "work_experience": "Analyst"},
        ]
        reviewed = annotate_records(rows)
        self.assertTrue(all(row["review_flags"]["possible_duplicate_contact"] for row in reviewed))
        self.assertEqual(reviewed[0]["review_flags"]["missing_fields"], ["education", "work_experience"])

    def test_role_criteria_are_presence_checks_with_evidence_not_a_score(self):
        record = parse_resume("sample_resume.docx", (SAMPLES / "sample_resume.docx").read_bytes())
        result = match_requirements(record, ["Python", "Kubernetes"])
        self.assertEqual([(item["requirement"], item["present"]) for item in result], [("Python", True), ("Kubernetes", False)])
        self.assertTrue(result[0]["evidence"])
        self.assertNotIn("score", result[0])

    def test_invalid_files_and_scanned_pdf_return_useful_errors(self):
        cases = [
            ("broken.pdf", b"not PDF", "Could not read this PDF"),
            ("photo.pdf", self._image_pdf(), "scanned PDF"),
            ("resume.txt", b"plain text", "Unsupported file type"),
            ("empty.docx", b"", "file is empty"),
        ]
        for filename, content, expected in cases:
            with self.subTest(filename=filename), self.assertRaisesRegex(ResumeParseError, expected):
                parse_resume(filename, content)

    @staticmethod
    def _image_pdf():
        import pymupdf
        image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 40, 40), 0)
        image.clear_with(255)
        document = pymupdf.open()
        page = document.new_page()
        page.insert_image(page.rect, pixmap=image)
        data = document.tobytes()
        document.close()
        return data

    def test_csv_xlsx_and_json_ready_data(self):
        record = parse_resume("sample_resume.docx", (SAMPLES / "sample_resume.docx").read_bytes())
        self.assertIn(b"Jordan Lee", make_csv([record]))
        workbook_bytes = make_xlsx([record])
        with ZipFile(BytesIO(workbook_bytes)) as workbook:
            self.assertIn("xl/worksheets/sheet1.xml", workbook.namelist())
            sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
            self.assertIn("Jordan Lee", "".join(sheet.itertext()))
        self.assertEqual(json.loads(json.dumps(record))["name"], "Jordan Lee")

    def test_evaluation_metrics(self):
        score = evaluate([{"name": "Jordan Lee", "email": "jordan@example.test"}],
                         [{"name": "Jordan Lee", "email": "wrong@example.test"}])
        self.assertEqual(score["fields"]["name"]["precision"], 1.0)
        self.assertEqual(score["fields"]["email"]["recall"], 0.0)

    def test_api_health_and_parse_endpoint(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ResumeAPIHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/health", timeout=5) as response:
                self.assertEqual(json.loads(response.read())["status"], "ok")
            body = json.dumps({
                "filename": "sample_resume.docx",
                "content_base64": base64.b64encode((SAMPLES / "sample_resume.docx").read_bytes()).decode("ascii"),
            }).encode()
            request = Request(base + "/api/parse", data=body, headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=10) as response:
                self.assertEqual(json.loads(response.read())["result"]["name"], "Jordan Lee")
            bad = Request(base + "/api/parse", data=b"{}", headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as error:
                urlopen(bad, timeout=5)
            with error.exception:
                self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_landing_page_and_auth_navigation_render(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 0)
        self.assertTrue(any(button.label == "Sign in" for button in app.button))
        self.assertTrue(any(button.label == "Create account" for button in app.button))
        self.assertTrue(any("About Resume Parser Application" in item.value for item in app.markdown))
        next(button for button in app.button if button.label == "Sign in").click().run()
        self.assertTrue(any("Email or member ID" in item.label for item in app.text_input))

    def test_account_creation_member_id_login_and_signout(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        next(button for button in app.button if button.label == "Create account").click().run()
        for label, value in (("Full name", "Taylor Example"), ("Email address", "taylor@example.test"), ("Create password", "account-password-123"), ("Confirm password", "account-password-123")):
            next(widget for widget in app.text_input if widget.label == label).set_value(value)
        next(button for button in app.get("form_submit_button") if button.label == "Create my account").click().run()
        self.assertFalse(app.exception)
        account = app.session_state["account"]
        self.assertTrue(account["member_id"].startswith("RPA-"))
        self.assertEqual(account["email"], "taylor@example.test")

        app.radio[0].set_value("Account").run()
        next(button for button in app.button if button.label == "Sign out").click().run()
        app.text_input[0].set_value(account["member_id"])
        app.text_input[1].set_value("account-password-123")
        app.get("form_submit_button")[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["account"]["member_id"], account["member_id"])

    def test_bulk_ui_keeps_good_files_and_autosaves_draft(self):
        user = create_account("UI Test User", "ui-test@example.test", "testing-password-123", self.db_path)
        uploads = [
            ("sample_resume.docx", (SAMPLES / "sample_resume.docx").read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            ("sample_resume.pdf", (SAMPLES / "sample_resume.pdf").read_bytes(), "application/pdf"),
            ("broken.pdf", b"not PDF", "application/pdf"),
        ]
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.session_state["account"] = user
        app.session_state["page_select"] = "New batch"
        app.run()
        app.file_uploader[0].set_value(uploads).run()
        next(button for button in app.button if button.label.startswith("Parse ")).click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state["records"]), 2)
        self.assertTrue(any("broken.pdf" in error.value for error in app.error))
        saved = list_workspaces(user["member_id"], self.db_path)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["status"], "in_progress")
        self.assertEqual(len(saved[0]["records"]), 2)


if __name__ == "__main__":
    main()
