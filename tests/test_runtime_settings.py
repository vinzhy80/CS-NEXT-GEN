"""Workspace-scoped model preference and billing-consent tests."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.provider_config import GEMINI_FREE_CHAT_MODELS
from engine.runtime_settings import (
    create_runtime_setting, delete_runtime_setting, get_runtime_setting,
    get_selected_runtime_setting, list_runtime_settings, select_runtime_setting,
    update_runtime_setting,
)
from engine.workspaces import WorkspaceError, create_workspace


class RuntimeSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Runtime settings")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_openrouter_free_requires_variant_and_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, ":free"):
            create_runtime_setting(ws, "openrouter", "provider/model")
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "openrouter", "provider/model:free")
        created = create_runtime_setting(
            ws, "openrouter", "provider/model:free", free_tier_confirmed=True
        )
        self.assertEqual(created["tier"], "free")
        self.assertTrue(created["free_tier_confirmed"])

    def test_gemini_free_requires_allowlisted_model_and_confirmation(self):
        ws = self.workspace["id"]
        model = sorted(GEMINI_FREE_CHAT_MODELS)[0]
        with self.assertRaisesRegex(WorkspaceError, "Free Tier"):
            create_runtime_setting(ws, "gemini", "gemini-unknown-flash", free_tier_confirmed=True)
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "gemini", model)
        created = create_runtime_setting(
            ws, "gemini", model, free_tier_confirmed=True
        )
        self.assertEqual(created["provider"], "gemini")
        self.assertTrue(created["free_tier_confirmed"])

    def test_paid_model_requires_explicit_consent(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            create_runtime_setting(ws, "groq", "paid-model", tier="paid")
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            create_runtime_setting(
                ws, "groq", "paid-model", tier="free",
                free_tier_confirmed=True, paid_use_approved=True,
            )
        paid = create_runtime_setting(
            ws, "groq", "paid-model", tier="paid", paid_use_approved=True
        )
        self.assertEqual(paid["tier"], "paid")
        self.assertTrue(paid["paid_use_approved"])

    def test_paid_selection_cannot_be_silently_downgraded_or_promoted(self):
        ws = self.workspace["id"]
        free = create_runtime_setting(
            ws, "openrouter", "provider/model:free", free_tier_confirmed=True
        )
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            update_runtime_setting(ws, free["id"], tier="paid")
        with self.assertRaisesRegex(WorkspaceError, ":free"):
            update_runtime_setting(ws, free["id"], model="provider/model")

    def test_settings_never_store_api_keys(self):
        ws = self.workspace["id"]
        created = create_runtime_setting(
            ws, "groq", "llama-3.3-70b-versatile",
            free_tier_confirmed=True,
        )
        raw = (self.root / ws / "runtime-settings.json").read_text(encoding="utf-8")
        self.assertNotIn("api_key", raw)
        self.assertEqual(
            set(created) - {"schema_version", "id", "workspace_id", "created_at", "updated_at"},
            {
                "provider", "model", "tier", "label", "notes",
                "free_tier_confirmed", "paid_use_approved", "selected",
            },
        )
        with self.assertRaises(TypeError):
            create_runtime_setting(
                ws, "groq", "llama-3.3-70b-versatile",
                free_tier_confirmed=True, api_key="secret",
            )

    def test_selection_is_exclusive_and_delete_clears_selection(self):
        ws = self.workspace["id"]
        first = create_runtime_setting(
            ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True
        )
        second = create_runtime_setting(
            ws, "openrouter", "provider/model:free", free_tier_confirmed=True
        )
        select_runtime_setting(ws, first["id"])
        self.assertEqual(get_selected_runtime_setting(ws)["id"], first["id"])
        select_runtime_setting(ws, second["id"])
        self.assertEqual(get_selected_runtime_setting(ws)["id"], second["id"])
        selected = [item for item in list_runtime_settings(ws) if item["selected"]]
        self.assertEqual(len(selected), 1)
        result = delete_runtime_setting(ws, second["id"])
        self.assertTrue(result["selection_cleared"])
        self.assertIsNone(get_selected_runtime_setting(ws))
        with self.assertRaises(WorkspaceError):
            get_runtime_setting(ws, second["id"])

    def test_strict_boolean_and_provider_validation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "boolean"):
            create_runtime_setting(
                ws, "groq", "model", free_tier_confirmed="true"
            )
        with self.assertRaisesRegex(WorkspaceError, "Provider"):
            create_runtime_setting(ws, "not-registered", "model", free_tier_confirmed=True)
        with self.assertRaisesRegex(WorkspaceError, "ID model"):
            create_runtime_setting(ws, "groq", "bad model\n", free_tier_confirmed=True)


if __name__ == "__main__":
    unittest.main()
