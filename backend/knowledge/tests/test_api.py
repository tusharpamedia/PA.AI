from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from knowledge.models import Document, DocumentChunk, DocumentSummary, ProcessingJob, Project, UserProfile
from knowledge.organizations import set_organization
from knowledge.services.processing import claim_next_job, execute_claimed_job, process_available, recover_interrupted_jobs
from knowledge.services.schemas import AnswerExtraction, CitationExtraction

SECRET = "SUPER_SECRET_SOURCE_TEXT"
NOTE = f"# Notes\n\nThe workshop code name is zephyr.\n{SECRET} stays in the source.\n"


def summary_payload(passages, client=None, heartbeat=None, provider=None):
    passage = passages[0]
    text = " ".join(passage.text.split())
    return {
        "overview": text,
        "overview_passage_ids": [passage.passage_id],
        "key_learnings": [
            {
                "text": text,
                "source_passage_ids": [passage.passage_id],
                "uncertainty_note": "",
            }
        ],
        "decisions": [],
        "completed_work": [],
        "open_tasks": [],
        "blockers": [],
        "next_steps": [],
        "source_references": [],
        "model_name": "test-model",
    }


class KnowledgeApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user("owner", password="pass-owner")
        self.member = user_model.objects.create_user("member", password="pass-member")
        self.other = user_model.objects.create_user("other", password="pass-other")
        self.owner_client = APIClient()
        self.member_client = APIClient()
        self.other_client = APIClient()
        self.owner_client.login(username="owner", password="pass-owner")
        self.member_client.login(username="member", password="pass-member")
        self.other_client.login(username="other", password="pass-other")

    def create_project(self, client, name="Workshop"):
        response = client.post("/api/projects/", {"name": name, "description": "Internal notes"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def upload(self, client, project_id, name="notes.md", content=NOTE, expected=201):
        uploaded = SimpleUploadedFile(name, content.encode("utf-8"), content_type="text/markdown")
        response = client.post(
            f"/api/projects/{project_id}/documents/",
            {"files": uploaded},
            format="multipart",
        )
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_auth_and_project_permissions(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get("/api/auth/me/").status_code, 403)
        self.assertEqual(anonymous.get("/api/projects/").status_code, 403)
        login = anonymous.post("/api/auth/login/", {"username": "owner", "password": "wrong"}, format="json")
        self.assertEqual(login.status_code, 400)
        self.assertIn("credentials", login.json()["errors"])

        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_client.enforce_csrf_checks = True
        denied = csrf_client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "pass-owner"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(csrf_client.get("/api/auth/csrf/").status_code, 200)
        token = csrf_client.cookies["csrftoken"].value
        allowed = csrf_client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "pass-owner", "organization": "PA"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(allowed.status_code, 200, allowed.content)
        signed_in = csrf_client.get("/api/auth/me/").json()
        self.assertEqual(signed_in["username"], "owner")
        self.assertEqual(signed_in["organization"], "PA")
        token = csrf_client.cookies["csrftoken"].value
        self.assertEqual(csrf_client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(csrf_client.get("/api/auth/me/").status_code, 403)

        project = self.create_project(self.owner_client)
        project_id = project["id"]
        self.assertTrue(project["permissions"]["manage_members"])
        self.assertEqual(self.other_client.get(f"/api/projects/{project_id}/").status_code, 404)
        self.assertEqual(self.other_client.get(f"/api/projects/{project_id}/documents/").status_code, 404)
        self.assertEqual(
            self.member_client.patch(
                f"/api/projects/{project_id}/",
                {"name": "Taken"},
                format="json",
            ).status_code,
            404,
        )
        added = self.owner_client.post(
            f"/api/projects/{project_id}/members/",
            {"username": "member"},
            format="json",
        )
        self.assertEqual(added.status_code, 201, added.content)
        self.assertEqual(
            self.member_client.patch(f"/api/projects/{project_id}/", {"description": "no"}, format="json").status_code,
            403,
        )
        renamed = self.owner_client.patch(
            f"/api/projects/{project_id}/",
            {"name": "Workshop notes"},
            format="json",
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["name"], "Workshop notes")
        self.assertEqual(
            self.member_client.post(
                f"/api/projects/{project_id}/members/",
                {"username": "other"},
                format="json",
            ).status_code,
            403,
        )

    def test_upload_validation_and_duplicate_detection(self):
        project_id = self.create_project(self.owner_client)["id"]
        other_project = self.create_project(self.other_client, "Other")["id"]
        bad = self.owner_client.post(
            f"/api/projects/{project_id}/documents/",
            {"files": SimpleUploadedFile("notes.pdf", b"hello", content_type="application/pdf")},
            format="multipart",
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("files", bad.json()["errors"])
        binary = self.owner_client.post(
            f"/api/projects/{project_id}/documents/",
            {"files": SimpleUploadedFile("notes.md", b"\xff\xfehello", content_type="text/markdown")},
            format="multipart",
        )
        self.assertEqual(binary.status_code, 400)
        with override_settings(MAX_UPLOAD_BYTES=20):
            large = self.owner_client.post(
                f"/api/projects/{project_id}/documents/",
                {"files": SimpleUploadedFile("notes.md", b"# " + b"a" * 40, content_type="text/markdown")},
                format="multipart",
            )
        self.assertEqual(large.status_code, 400)

        created = self.upload(self.owner_client, project_id, content="# Hello\r\n\r\nWe waited.\n")
        document = created["results"][0]["document"]
        self.assertFalse(created["results"][0]["duplicate"])
        self.assertEqual(document["processing_status"], "pending")
        detail = self.owner_client.get(f"/api/documents/{document['id']}/")
        self.assertEqual(detail.json()["markdown_text"], "# Hello\n\nWe waited.\n")
        duplicate = self.upload(
            self.owner_client,
            project_id,
            name="copy.markdown",
            content="# Hello\n\nWe waited.\n",
            expected=200,
        )
        self.assertTrue(duplicate["results"][0]["duplicate"])
        self.assertEqual(duplicate["results"][0]["document"]["id"], document["id"])
        self.assertEqual(Document.objects.filter(project_id=project_id).count(), 1)
        separate = self.upload(self.other_client, other_project, content="# Hello\n\nWe waited.\n")
        self.assertNotEqual(separate["results"][0]["document"]["id"], document["id"])

    @patch("knowledge.services.processing.summarize_passages", side_effect=RuntimeError(f"boom {SECRET}"))
    def test_processing_failure_retry_and_log_redaction(self, _summarize):
        project_id = self.create_project(self.owner_client)["id"]
        document_id = self.upload(self.owner_client, project_id)["results"][0]["document"]["id"]
        job = ProcessingJob.objects.get(document_id=document_id)
        job.max_attempts = 1
        job.save(update_fields=["max_attempts"])
        with self.assertLogs("knowledge.services.processing", level="ERROR") as logs:
            processed = process_available()
        self.assertEqual(processed, 1)
        document = Document.objects.get(pk=document_id)
        self.assertEqual(document.processing_status, Document.Status.FAILED)
        self.assertNotIn(SECRET, document.safe_error)
        self.assertNotIn(SECRET, "\n".join(logs.output))
        self.assertIn("RuntimeError", document.safe_error)

        retried = self.owner_client.post(f"/api/documents/{document_id}/retry/")
        self.assertEqual(retried.status_code, 200, retried.content)
        document.refresh_from_db()
        self.assertEqual(document.processing_status, Document.Status.PENDING)
        self.assertEqual(document.safe_error, "")
        self.assertTrue(
            document.jobs.filter(status=ProcessingJob.Status.QUEUED).exists()
        )

    @patch("knowledge.services.processing.summarize_passages", side_effect=summary_payload)
    def test_search_is_isolated_by_project_membership(self, _summarize):
        project_a = self.create_project(self.owner_client, "Alpha")["id"]
        project_b = self.create_project(self.other_client, "Beta")["id"]
        document_a = self.upload(self.owner_client, project_a)["results"][0]["document"]["id"]
        self.upload(self.other_client, project_b, content="# Other\n\nQuartz was mentioned.\n")
        self.assertEqual(process_available(), 2)

        found = self.owner_client.get("/api/search/", {"q": "zephyr", "project_id": project_a})
        self.assertEqual(found.status_code, 200, found.content)
        self.assertGreaterEqual(found.json()["count"], 1)
        self.assertEqual(found.json()["results"][0]["document_id"], document_a)
        self.assertEqual(found.json()["results"][0]["retrieval"], "keyword")
        self.assertIn("filename", found.json()["results"][0])
        self.assertTrue(found.json()["results"][0]["start_line"])

        hidden = self.other_client.get("/api/search/", {"q": "zephyr"})
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual(hidden.json()["count"], 0)
        self.assertEqual(self.other_client.get("/api/search/", {"q": "zephyr", "project_id": project_a}).status_code, 404)
        own = self.other_client.get("/api/search/", {"q": "quartz", "project_id": project_b})
        self.assertEqual(own.status_code, 200)
        self.assertGreaterEqual(own.json()["count"], 1)

    def test_answers_keep_only_supplied_citations(self):
        project_id = self.create_project(self.owner_client)["id"]
        document_id = self.upload(self.owner_client, project_id)["results"][0]["document"]["id"]
        with patch("knowledge.services.processing.summarize_passages", side_effect=summary_payload):
            process_available()
        passage_id = DocumentChunk.objects.get(document_id=document_id).passage_id

        class FakeMessages:
            def parse(self, **kwargs):
                parsed = AnswerExtraction(
                    answer="The note names zephyr.",
                    insufficient_evidence=False,
                    citations=[
                        CitationExtraction(passage_id=passage_id, excerpt="code name is zephyr"),
                        CitationExtraction(passage_id="forged", excerpt="invented"),
                    ],
                )
                return type("Parsed", (), {"parsed_output": parsed})()

        class FakeClient:
            messages = FakeMessages()

        with patch("knowledge.services.ai.build_client", return_value=FakeClient()) as build:
            response = self.owner_client.post(
                f"/api/projects/{project_id}/ask/",
                {"question": "What is zephyr?"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(build.call_args.args[0], "anthropic")
        body = response.json()
        self.assertEqual(body["retrieval"], "keyword")
        self.assertFalse(body["insufficient_evidence"])
        self.assertEqual([item["passage_id"] for item in body["citations"]], [passage_id])
        self.assertEqual(body["citations"][0]["document_id"], document_id)

        with patch("knowledge.services.ai.build_client", side_effect=AssertionError("network")):
            missing = self.owner_client.post(
                f"/api/projects/{project_id}/ask/",
                {"question": "qqqqzzzzunique"},
                format="json",
            )
        self.assertEqual(missing.status_code, 200, missing.content)
        self.assertTrue(missing.json()["insufficient_evidence"])
        self.assertEqual(missing.json()["citations"], [])

    def test_desk_ask_uses_only_accessible_project_summaries(self):
        owner_project = self.create_project(self.owner_client, name="Owner desk")["id"]
        self.upload(self.owner_client, owner_project)
        other_project = self.create_project(self.other_client, name="Other desk")["id"]
        self.upload(
            self.other_client,
            other_project,
            name="other.md",
            content="# Other\n\nThe workshop code name is quartz.\n",
        )
        with patch("knowledge.services.processing.summarize_passages", side_effect=summary_payload):
            process_available()

        captured = {}

        class FakeMessages:
            def parse(self, **kwargs):
                captured["content"] = kwargs["messages"][0]["content"]
                parsed = AnswerExtraction(answer="No.", insufficient_evidence=True, citations=[])
                return type("Parsed", (), {"parsed_output": parsed})()

        class FakeClient:
            messages = FakeMessages()

        with patch("knowledge.services.ai.build_client", return_value=FakeClient()):
            response = self.other_client.post("/api/ask/", {"question": "What are these projects about?"}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("quartz", captured["content"])
        self.assertNotIn("zephyr", captured["content"])

    def test_provider_choice_is_stored_on_the_job(self):
        current = self.owner_client.get("/api/ai/provider/")
        self.assertEqual(current.status_code, 200, current.content)
        self.assertEqual(current.json()["provider"], "anthropic")
        self.assertEqual(current.json()["choices"][0]["id"], "anthropic")
        switched = self.owner_client.put(
            "/api/ai/provider/",
            {"provider": "anthropic"},
            format="json",
        )
        self.assertEqual(switched.status_code, 200, switched.content)
        self.assertEqual(switched.json()["provider"], "anthropic")
        rejected = self.owner_client.put("/api/ai/provider/", {"provider": "other"}, format="json")
        self.assertEqual(rejected.status_code, 400)

        project_id = self.create_project(self.owner_client)["id"]
        document_id = self.upload(self.owner_client, project_id)["results"][0]["document"]["id"]
        self.assertEqual(ProcessingJob.objects.get(document_id=document_id).ai_provider, "anthropic")

    @patch("knowledge.services.processing.summarize_passages", side_effect=summary_payload)
    def test_review_keeps_original_generation_and_records_history(self, _summarize):
        project_id = self.create_project(self.owner_client)["id"]
        self.owner_client.post(f"/api/projects/{project_id}/members/", {"username": "member"}, format="json")
        document_id = self.upload(self.member_client, project_id)["results"][0]["document"]["id"]
        process_available()
        summary = DocumentSummary.objects.get(document_id=document_id)
        original = summary.overview
        self.assertEqual(summary.review_status, DocumentSummary.ReviewStatus.UNREVIEWED)
        denied = self.other_client.patch(
            f"/api/documents/{document_id}/review/",
            {"action": "approve"},
            format="json",
        )
        self.assertEqual(denied.status_code, 404)
        forbidden = self.owner_client.post(f"/api/projects/{project_id}/members/", {"username": "other"}, format="json")
        self.assertEqual(forbidden.status_code, 201)
        self.assertEqual(
            self.other_client.patch(
                f"/api/documents/{document_id}/review/",
                {"action": "approve"},
                format="json",
            ).status_code,
            403,
        )
        corrected = self.member_client.patch(
            f"/api/documents/{document_id}/review/",
            {
                "action": "correct",
                "corrections": {
                    "overview": "A human corrected the overview.",
                    "overview_passage_ids": [],
                    "key_learnings": [],
                    "decisions": [],
                    "completed_work": [],
                    "open_tasks": [],
                    "blockers": [],
                    "next_steps": [{"text": "File the notes.", "uncertainty_note": ""}],
                },
            },
            format="json",
        )
        self.assertEqual(corrected.status_code, 200, corrected.content)
        body = corrected.json()
        self.assertEqual(body["label"], "Corrected")
        self.assertEqual(body["display"]["overview"], "A human corrected the overview.")
        self.assertEqual(body["original"]["overview"], original)
        self.assertEqual(body["history"][0]["action"], "corrected")
        self.assertEqual(body["history"][0]["reviewer"], "member")
        summary.refresh_from_db()
        self.assertEqual(summary.overview, original)
        self.assertEqual(summary.corrections["overview"], "A human corrected the overview.")

        approved = self.owner_client.patch(
            f"/api/documents/{document_id}/review/",
            {"action": "approve"},
            format="json",
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["review_status"], "approved")
        self.assertEqual(approved.json()["label"], "Approved")
        self.assertEqual(len(approved.json()["history"]), 2)

    @patch("knowledge.services.processing.summarize_passages", side_effect=summary_payload)
    def test_deletion_and_stale_jobs_do_not_restore_documents(self, summarize):
        project_id = self.create_project(self.owner_client)["id"]
        self.owner_client.post(f"/api/projects/{project_id}/members/", {"username": "member"}, format="json")
        document_id = self.upload(self.owner_client, project_id)["results"][0]["document"]["id"]
        self.assertEqual(
            self.member_client.delete(f"/api/documents/{document_id}/").status_code,
            403,
        )
        process_available()
        self.assertTrue(DocumentSummary.objects.filter(document_id=document_id).exists())
        self.assertEqual(self.owner_client.delete(f"/api/documents/{document_id}/").status_code, 204)
        self.assertFalse(Document.objects.filter(pk=document_id).exists())
        self.assertFalse(DocumentChunk.objects.filter(document_id=document_id).exists())
        self.assertFalse(DocumentSummary.objects.filter(document_id=document_id).exists())
        self.assertFalse(ProcessingJob.objects.filter(document_id=document_id).exists())

        replacement_id = self.upload(self.owner_client, project_id, name="again.md")["results"][0]["document"]["id"]
        job = claim_next_job("worker-a")
        self.assertIsNotNone(job)

        def delete_during_summary(passages, client=None, heartbeat=None, provider=None):
            Document.objects.filter(pk=replacement_id).delete()
            return summary_payload(passages)

        summarize.side_effect = delete_during_summary
        self.assertEqual(execute_claimed_job(job, "worker-a"), "discarded")
        self.assertFalse(Document.objects.filter(pk=replacement_id).exists())

        third_id = self.upload(self.owner_client, project_id, name="third.md")["results"][0]["document"]["id"]
        stale = ProcessingJob.objects.get(document_id=third_id)
        stale.status = ProcessingJob.Status.RUNNING
        stale.attempts = 1
        stale.locked_until = timezone.now() - timedelta(minutes=5)
        stale.locked_by = "old-worker"
        stale.save()
        recover_interrupted_jobs()
        stale.refresh_from_db()
        self.assertEqual(stale.status, ProcessingJob.Status.QUEUED)
        Document.objects.filter(pk=third_id).delete()
        recover_interrupted_jobs()
        self.assertFalse(Document.objects.filter(pk=third_id).exists())
        self.assertFalse(ProcessingJob.objects.filter(pk=stale.id).exists())


class DashboardRoleTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.superuser = user_model.objects.create_superuser("root", "root@localhost", "pass-root")
        self.admin = user_model.objects.create_user("desk-admin", password="pass-admin")
        self.admin.is_staff = True
        self.admin.save()
        self.owner = user_model.objects.create_user("owner", password="pass-owner")
        self.super_client = APIClient()
        self.admin_client = APIClient()
        self.owner_client = APIClient()
        set_organization(self.admin, UserProfile.Organization.PA)
        set_organization(self.owner, UserProfile.Organization.PA)
        self.super_client.login(username="root", password="pass-root")
        self.admin_client.login(username="desk-admin", password="pass-admin")
        self.owner_client.login(username="owner", password="pass-owner")

    def test_roles_gate_users_and_project_access(self):
        self.assertEqual(self.owner_client.get("/api/auth/me/").json()["role"], "normal")
        self.assertEqual(self.admin_client.get("/api/auth/me/").json()["role"], "admin")
        self.assertEqual(self.super_client.get("/api/auth/me/").json()["role"], "super_admin")
        self.assertEqual(self.owner_client.get("/api/users/").status_code, 403)

        project = self.owner_client.post(
            "/api/projects/",
            {"name": "Private", "description": ""},
            format="json",
        ).json()
        self.assertEqual(self.admin_client.get(f"/api/projects/{project['id']}/").status_code, 200)
        edited = self.super_client.patch(
            f"/api/projects/{project['id']}/",
            {"name": "Visible to operators"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertTrue(edited.json()["permissions"]["delete"])

        blocked = self.admin_client.post(
            "/api/users/",
            {"username": "extra-admin", "password": "pass-extra", "role": "admin"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)
        created = self.admin_client.post(
            "/api/users/",
            {"username": "reader", "password": "pass-reader", "role": "normal"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["role"], "normal")
        promoted = self.super_client.patch(
            f"/api/users/{created.json()['id']}/",
            {"role": "admin"},
            format="json",
        )
        self.assertEqual(promoted.status_code, 200, promoted.content)
        self.assertTrue(get_user_model().objects.get(username="reader").is_staff)
        self.assertEqual(
            self.admin_client.delete(f"/api/users/{self.superuser.id}/").status_code,
            403,
        )
        self.assertEqual(self.super_client.delete(f"/api/users/{self.superuser.id}/").status_code, 400)

    def test_normal_login_asks_for_an_organization(self):
        anonymous = APIClient()
        missing = anonymous.post(
            "/api/auth/login/",
            {"username": "owner", "password": "pass-owner"},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertIn("organization", missing.json()["errors"])
        self.assertEqual(anonymous.get("/api/auth/me/").status_code, 403)

        rejected = anonymous.post(
            "/api/auth/login/",
            {"username": "owner", "password": "pass-owner", "organization": "OTHER"},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)

        signed = anonymous.post(
            "/api/auth/login/",
            {"username": "owner", "password": "pass-owner", "organization": "HOMMEA"},
            format="json",
        )
        self.assertEqual(signed.status_code, 200, signed.content)
        self.assertEqual(signed.json()["organization"], "HOMMEA")
        staff = anonymous.post(
            "/api/auth/login/",
            {"username": "desk-admin", "password": "pass-admin"},
            format="json",
        )
        self.assertEqual(staff.status_code, 200, staff.content)
        self.assertEqual(staff.json()["organization"], "PA")

    def test_admins_see_only_their_organization(self):
        user_model = get_user_model()
        home_admin = user_model.objects.create_user("home-admin", password="pass-home")
        home_admin.is_staff = True
        home_admin.save()
        home_user = user_model.objects.create_user("home-user", password="pass-home-user")
        set_organization(home_admin, UserProfile.Organization.HOMMEA)
        set_organization(home_user, UserProfile.Organization.HOMMEA)
        home_project = Project.objects.create(name="HOMMEA work", description="", owner=home_user)
        Project.objects.create(name="PA work", description="", owner=self.owner)
        Document.objects.create(
            project=home_project,
            uploader=home_user,
            filename="chat.md",
            markdown_text="# Chat\n\nHello from HOMMEA.",
            content_hash="a" * 64,
        )
        pa_file = Document.objects.create(
            project=Project.objects.get(name="PA work"),
            uploader=self.owner,
            filename="pa-chat.md",
            markdown_text="# Chat\n\nHello from PA.",
            content_hash="b" * 64,
        )

        home_client = APIClient()
        home_client.login(username="home-admin", password="pass-home")
        pa_names = {item["name"] for item in self.admin_client.get("/api/projects/").json()["results"]}
        home_names = {item["name"] for item in home_client.get("/api/projects/").json()["results"]}
        self.assertIn("PA work", pa_names)
        self.assertNotIn("HOMMEA work", pa_names)
        self.assertIn("HOMMEA work", home_names)
        self.assertNotIn("PA work", home_names)

        pa_users = {item["username"] for item in self.admin_client.get("/api/users/").json()["results"]}
        self.assertIn("owner", pa_users)
        self.assertIn("desk-admin", pa_users)
        self.assertNotIn("home-user", pa_users)
        self.assertNotIn("home-admin", pa_users)

        pa_uploads = self.admin_client.get("/api/processing/").json()["results"]
        self.assertEqual([item["id"] for item in pa_uploads], [pa_file.id])
        self.assertEqual(pa_uploads[0]["organization"], "PA")
        self.assertEqual(pa_uploads[0]["uploader"], "owner")

        everyone = {item["username"] for item in self.super_client.get("/api/users/").json()["results"]}
        self.assertIn("home-user", everyone)
        self.assertIn("owner", everyone)
        pa_only = {item["username"] for item in self.super_client.get("/api/users/?organization=PA").json()["results"]}
        self.assertIn("owner", pa_only)
        self.assertIn("desk-admin", pa_only)
        self.assertNotIn("home-user", pa_only)
        home_only = {
            item["username"]
            for item in self.super_client.get("/api/users/", HTTP_X_ORGANIZATION="HOMMEA").json()["results"]
        }
        self.assertIn("home-user", home_only)
        self.assertNotIn("owner", home_only)
        pa_projects = {item["name"] for item in self.super_client.get("/api/projects/?organization=PA").json()["results"]}
        self.assertIn("PA work", pa_projects)
        self.assertNotIn("HOMMEA work", pa_projects)
        widened = {item["username"] for item in self.admin_client.get("/api/users/?organization=HOMMEA").json()["results"]}
        self.assertNotIn("home-user", widened)
        self.assertIn("owner", widened)
        both = {item["filename"] for item in self.super_client.get("/api/processing/").json()["results"]}
        self.assertEqual(both, {"chat.md", "pa-chat.md"})

        created = self.admin_client.post(
            "/api/users/",
            {"username": "reader", "password": "pass-reader", "role": "normal"},
            format="json",
        )
        self.assertEqual(created.json()["organization"], "PA")
        blocked = self.super_client.post(
            "/api/users/",
            {"username": "no-org", "password": "pass-no-org", "role": "admin"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("organization", blocked.json()["errors"])
