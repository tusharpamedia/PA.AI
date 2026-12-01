import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.exceptions import ValidationError

from knowledge.services.uploads import decode_markdown_upload
from knowledge.views import HealthView


def uploaded(name: str, content: str):
    return SimpleUploadedFile(name, content.encode("utf-8"), content_type="text/plain")


class HealthTests(SimpleTestCase):
    def test_health_needs_no_login(self):
        response = HealthView.as_view()(RequestFactory().get("/api/health/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok"})


class ConversationImportTests(SimpleTestCase):
    def test_markdown_is_kept_in_order(self):
        text = "# Hello\r\n\r\n- one\n- two\n"
        name, markdown = decode_markdown_upload(uploaded("notes.md", text))[0]
        self.assertEqual(name, "notes.md")
        self.assertEqual(markdown, "# Hello\n\n- one\n- two\n")

    def test_plain_text_keeps_roles_code_and_timestamps(self):
        text = "\n".join(
            [
                "You said:",
                "2024-05-01 10:00 UTC",
                "How do I keep the list?",
                "",
                "- first",
                "- second",
                "",
                "```",
                "User: this stays inside the code block",
                "```",
                "",
                "ChatGPT said:",
                "Use Markdown.",
            ]
        )
        markdown = decode_markdown_upload(uploaded("home-screen.txt", text))[0][1]
        user_at = markdown.index("## User")
        assistant_at = markdown.index("## Assistant")
        self.assertLess(user_at, assistant_at)
        self.assertIn("*2024-05-01 10:00 UTC*", markdown)
        self.assertIn("- first", markdown)
        self.assertEqual(markdown.count("## User"), 1)
        self.assertIn("User: this stays inside the code block", markdown)
        self.assertIn("Use Markdown.", markdown)

    def test_unstructured_text_is_still_saved(self):
        markdown = decode_markdown_upload(uploaded("project-discussion.txt", "hello"))[0][1]
        self.assertIn("hello", markdown)
        self.assertTrue(markdown.startswith("# project discussion"))

    def test_chatgpt_export_follows_the_current_path(self):
        payload = {
            "title": "Home screen",
            "current_node": "c",
            "mapping": {
                "a": {
                    "parent": None,
                    "message": {
                        "author": {"role": "system"},
                        "create_time": 1700000000,
                        "content": {"parts": ["Be concise."]},
                    },
                },
                "b": {
                    "parent": "a",
                    "message": {
                        "author": {"role": "user"},
                        "create_time": 1700000060,
                        "content": {"parts": ["Where is the heading?"]},
                    },
                },
                "c": {
                    "parent": "b",
                    "message": {
                        "author": {"role": "assistant"},
                        "create_time": 1700000120,
                        "content": {"parts": ["Under ## Assistant.\n\n```js\nconst n = 1;\n```"]},
                    },
                },
                "ignored": {
                    "parent": "b",
                    "message": {
                        "author": {"role": "assistant"},
                        "create_time": 1700000200,
                        "content": {"parts": ["This branch was not current."]},
                    },
                },
            },
        }
        name, markdown = decode_markdown_upload(uploaded("conversations.json", json.dumps(payload)))[0]
        self.assertEqual(name, "Home-screen.md")
        self.assertLess(markdown.index("Be concise."), markdown.index("Where is the heading?"))
        self.assertLess(markdown.index("Where is the heading?"), markdown.index("const n = 1"))
        self.assertNotIn("This branch was not current.", markdown)
        self.assertIn("*2023-11-14 22:13 UTC*", markdown)

    def test_claude_export_keeps_message_order(self):
        payload = {
            "name": "Project discussion",
            "chat_messages": [
                {"sender": "human", "text": "First question", "created_at": "2024-05-01T10:00:00Z"},
                {"sender": "assistant", "text": "First answer", "created_at": "2024-05-01T10:01:00Z"},
            ],
        }
        markdown = decode_markdown_upload(uploaded("claude.json", json.dumps(payload)))[0][1]
        self.assertLess(markdown.index("## User"), markdown.index("## Assistant"))
        self.assertLess(markdown.index("First question"), markdown.index("First answer"))
        self.assertIn("2024-05-01T10:00:00Z", markdown)

    def test_unknown_and_broken_json_are_rejected(self):
        with self.assertRaises(ValidationError) as unknown:
            decode_markdown_upload(uploaded("notes.json", json.dumps({"foo": 1})))
        self.assertIn("ChatGPT or Claude", unknown.exception.detail["files"][0])
        with self.assertRaises(ValidationError) as broken:
            decode_markdown_upload(uploaded("notes.json", "{"))
        self.assertIn("JSON", broken.exception.detail["files"][0])

    def test_other_file_types_are_rejected(self):
        with self.assertRaises(ValidationError) as rejected:
            decode_markdown_upload(SimpleUploadedFile("notes.pdf", b"hello", content_type="application/pdf"))
        self.assertIn(".json", rejected.exception.detail["files"][0])

    @override_settings(MAX_UPLOAD_FILES=2)
    def test_large_exports_report_the_conversation_limit(self):
        payload = [
            {
                "title": f"Chat {index}",
                "messages": [
                    {"role": "user", "content": f"Question {index}"},
                    {"role": "assistant", "content": f"Answer {index}"},
                ],
            }
            for index in range(3)
        ]
        with self.assertRaises(ValidationError) as limited:
            decode_markdown_upload(uploaded("conversations.json", json.dumps(payload)))
        self.assertIn("3 conversations", limited.exception.detail["files"][0])
