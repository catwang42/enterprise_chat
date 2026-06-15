"""Tests for input_parser_utils helpers."""

import json

from app.utils.input_parser_utils import plain_text_preview_from_user_input


class TestPlainTextPreviewFromUserInput:
    def test_omniagent_text_json_shows_data_field(self):
        raw = json.dumps([{"type": "text", "data": "what is 1+1"}])
        assert plain_text_preview_from_user_input(raw) == "what is 1+1"

    def test_plain_string_unchanged(self):
        assert plain_text_preview_from_user_input("hello") == "hello"

    def test_invalid_json_unchanged(self):
        s = "[{not json"
        assert plain_text_preview_from_user_input(s) == s

    def test_multiple_text_parts_joined(self):
        raw = json.dumps(
            [
                {"type": "text", "data": "first"},
                {"type": "text", "data": "second"},
            ]
        )
        assert plain_text_preview_from_user_input(raw) == "first\nsecond"

    def test_image_and_file_placeholders(self):
        raw = json.dumps(
            [
                {"type": "text", "data": "see this"},
                {"type": "image", "data": "...", "name": "pic.png"},
                {"type": "file", "data": "...", "name": "doc.pdf"},
            ]
        )
        assert plain_text_preview_from_user_input(raw) == (
            "see this\n[Image: pic.png]\n[File: doc.pdf]"
        )

    def test_empty_string(self):
        assert plain_text_preview_from_user_input("") == ""
