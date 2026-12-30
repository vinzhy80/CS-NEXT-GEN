from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from engine.conversations import create_conversation
from engine.llm_hub import _base_system_prompt, _csnext_context_block
from engine.workspaces import create_workspace


class LlmHubContextContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": self.temp.name,
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        workspace = create_workspace(
            "Workspace DNA",
            "Workspace description",
            {
                "core": {
                    "identity": "Independent football culture publisher",
                    "niche": "Football edits and fan culture",
                    "positioning": "Fast, witty, culturally specific",
                    "audience": "Young football fans",
                    "editorial_principles": "Original framing, no fake claims",
                    "standards": "Accurate names and match context",
                    "boundaries": "No fabricated footage provenance",
                },
                "creative": {
                    "tone": "dry humor",
                    "pacing_profile": "fast cuts with deliberate holds",
                    "visual_continuity": "consistent within each sequence",
                },
            },
        )
        self.workspace_id = workspace["id"]
        conversation = create_conversation(
            self.workspace_id,
            "Conversation DNA",
            "Create an original short-form football edit.",
        )
        self.conversation_id = conversation["id"]

    def test_chat_context_includes_core_and_creative_dna(self):
        with patch.dict(os.environ, {
            "CSNEXT_ACTIVE_WORKSPACE_ID": self.workspace_id,
            "CSNEXT_ACTIVE_PROJECT_ID": self.conversation_id,
        }):
            context = _csnext_context_block()
        self.assertIn("CORE DNA WORKSPACE", context)
        self.assertIn("Independent football culture publisher", context)
        self.assertIn("Young football fans", context)
        self.assertIn("CREATIVE DNA WORKSPACE", context)
        self.assertIn("fast cuts with deliberate holds", context)
        self.assertIn("Conversation DNA", context)

    def test_bound_chat_injects_full_agent_context_not_only_dna(self):
        with patch.dict(os.environ, {
            "CSNEXT_ACTIVE_WORKSPACE_ID": self.workspace_id,
            "CSNEXT_ACTIVE_PROJECT_ID": self.conversation_id,
        }):
            context = _csnext_context_block("Build a short-form football edit.")
        self.assertIn("ACTIVE WORKSPACE CONTEXT (JSON)", context)
        self.assertIn('"references"', context)
        self.assertIn('"research_semantics"', context)
        self.assertIn('"workspace_knowledge"', context)
        self.assertIn('"media_assets"', context)
        self.assertIn('"creative_artifacts"', context)
        self.assertIn("Conversation DNA", context)

    def test_base_prompt_rejects_generic_templates_and_repeated_mistakes(self):
        prompt = _base_system_prompt("director").lower()
        self.assertIn("template jawaban generik", prompt)
        self.assertIn("koreksi dan penolakan terbaru", prompt)
        self.assertIn("jangan meminta ulang informasi", prompt)


if __name__ == "__main__":
    unittest.main()
