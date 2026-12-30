import unittest
from datetime import datetime

from engine import usage_tracker as ut


class ModelScopedQuotaTests(unittest.TestCase):
    def test_groq_daily_quota_is_scoped_to_the_selected_model(self):
        entry = ut._empty_provider()
        entry["models"] = {
            "openai/gpt-oss-120b": {
                "day": ut._today(),
                "month": ut._month(),
                "requests_today": 100,
                "tokens_today": 0,
                "requests_month": 100,
                "tokens_month": 0,
                "request_timestamps": [],
            }
        }

        exhausted_model = ut._quota_status_from_entry("groq", "openai/gpt-oss-120b", entry)
        available_model = ut._quota_status_from_entry("groq", "qwen/qwen3.8-27b", entry)
        provider_summary = ut._quota_status_from_entry("groq", "", entry)

        self.assertEqual(exhausted_model["status"], "exhausted")
        self.assertEqual(exhausted_model["used"], 100)
        self.assertEqual(available_model["status"], "ok")
        self.assertEqual(available_model["used"], 0)
        self.assertEqual(provider_summary["status"], "ok")
        self.assertEqual(provider_summary["limit"], 0)

    def test_groq_usage_is_recorded_per_model_with_own_minute_window(self):
        entry = ut._empty_provider()
        ut._apply_usage(entry, model="qwen/qwen3.8-27b", requests=2, tokens=120)

        model_entry = entry["models"]["qwen/qwen3.8-27b"]
        self.assertEqual(model_entry["requests_today"], 2)
        self.assertEqual(model_entry["tokens_today"], 120)
        self.assertEqual(len(model_entry["request_timestamps"]), 2)
        self.assertEqual(entry["requests_today"], 2)

    def test_other_providers_keep_account_wide_quota_behavior(self):
        entry = ut._empty_provider()
        entry["requests_today"] = 50
        status = ut._quota_status_from_entry("openrouter", "provider/model:free", entry)
        self.assertEqual(status["used"], 50)
        self.assertEqual(status["limit"], 50)
        self.assertEqual(status["status"], "exhausted")


if __name__ == "__main__":
    unittest.main()
