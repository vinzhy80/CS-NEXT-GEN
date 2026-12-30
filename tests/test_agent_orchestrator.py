import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from engine.agent_orchestrator import AgentError, AgentOrchestrator, AgentRun, JsonRunStore, ToolSpec


class AgentOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = JsonRunStore(Path(self.tmp.name) / "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_final_result_is_persisted(self):
        agent = AgentOrchestrator(self.store, lambda messages, tools: {"type": "final", "content": "ready"})
        run = agent.start("workspace-a", "Make a content plan", "project-a")
        loaded = self.store.get(run.run_id)
        self.assertEqual(loaded.status, "completed")
        self.assertEqual(loaded.result["content"], "ready")
        self.assertEqual(loaded.project_id, "project-a")

    def test_allowlisted_tool_executes(self):
        calls = []
        def model(messages, tools):
            if not any(m.get("role") == "tool" for m in messages):
                return {"type": "tool_call", "name": "research.search", "arguments": {"q": "topic"}}
            return {"type": "final", "content": "done"}
        agent = AgentOrchestrator(self.store, model, [
            ToolSpec("research.search", lambda args: calls.append(args) or {"items": 2})
        ])
        run = agent.start("workspace-a", "Research topic")
        self.assertEqual(run.status, "completed")
        self.assertEqual(calls, [{"q": "topic"}])

    def test_unknown_tool_fails_closed(self):
        agent = AgentOrchestrator(self.store, lambda m, t: {
            "type": "tool_call", "name": "shell.exec", "arguments": {"cmd": "id"}
        })
        run = agent.start("workspace-a", "Run a command")
        self.assertEqual(run.status, "failed")
        self.assertIn("allowlisted", run.error)

    def test_approval_gate_and_denial(self):
        agent = AgentOrchestrator(self.store, lambda m, t: {
            "type": "tool_call", "name": "publish", "arguments": {"target": "social"}
        }, [ToolSpec("publish", lambda args: {"published": True}, requires_approval=True)])
        run = agent.start("workspace-a", "Publish")
        self.assertEqual(run.status, "awaiting_approval")
        denied = agent.approve(run.run_id, False)
        self.assertEqual(denied.status, "denied")

    def test_approval_executes_only_after_explicit_consent(self):
        calls = []
        def model(messages, tools):
            if not any(item.get("role") == "tool" for item in messages):
                return {"type": "tool_call", "name": "publish", "arguments": {"target": "social"}}
            return {"type": "final", "content": "complete"}
        agent = AgentOrchestrator(self.store, model, [
            ToolSpec("publish", lambda args: calls.append(args) or {"published": True},
                     requires_approval=True)
        ])
        pending = agent.start("workspace-a", "Publish")
        self.assertEqual(pending.status, "awaiting_approval")
        self.assertEqual(calls, [])
        completed = agent.approve(pending.run_id, True)
        self.assertEqual(completed.status, "completed")
        self.assertEqual(calls, [{"target": "social"}])

    def test_cancel_is_terminal(self):
        now = time.time()
        run = AgentRun("8e1f9d6a-25c4-4b5f-8b0e-47f3f2a8c6a1", "workspace-a", None,
                       "running", "test", now, now)
        self.store.save(run)
        agent = AgentOrchestrator(self.store, lambda m, t: {"type": "final", "content": "x"})
        cancelled = agent.cancel(run.run_id)
        self.assertEqual(cancelled.status, "cancelled")

    def test_concurrent_resume_does_not_execute_model_twice(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []
        def model(messages, tools):
            calls.append(1)
            entered.set()
            self.assertTrue(release.wait(3))
            return {"type": "final", "content": "once"}
        agent = AgentOrchestrator(self.store, model)
        now = time.time()
        run = AgentRun("c2e1d2a8-7b4c-4e9d-9a5c-2d3f4a5b6c7d", "workspace-a", None,
                       "running", "test", now, now)
        self.store.save(run)
        results = []
        first = threading.Thread(target=lambda: results.append(agent.resume(run.run_id)))
        second = threading.Thread(target=lambda: results.append(agent.resume(run.run_id)))
        first.start()
        self.assertTrue(entered.wait(2))
        second.start()
        release.set()
        first.join(3)
        second.join(3)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(len(calls), 1)
        self.assertEqual([item.status for item in results], ["completed", "completed"])

    def test_concurrent_resume_is_serialized_across_orchestrator_instances(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []
        def model(messages, tools):
            calls.append(1)
            entered.set()
            self.assertTrue(release.wait(3))
            return {"type": "final", "content": "once"}
        second_store = JsonRunStore(Path(self.tmp.name) / "runs")
        first_agent = AgentOrchestrator(self.store, model)
        second_agent = AgentOrchestrator(second_store, model)
        now = time.time()
        run = AgentRun("7d31e6a1-0a2c-4f0d-8f11-2a0c9b7e4d52", "workspace-a", None,
                       "running", "test", now, now)
        self.store.save(run)
        results = []
        first = threading.Thread(target=lambda: results.append(first_agent.resume(run.run_id)))
        second = threading.Thread(target=lambda: results.append(second_agent.resume(run.run_id)))
        first.start()
        self.assertTrue(entered.wait(2))
        second.start()
        release.set()
        first.join(3)
        second.join(3)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(len(calls), 1)
        self.assertEqual([item.status for item in results], ["completed", "completed"])

    def test_workspace_scoped_listing(self):
        agent = AgentOrchestrator(self.store, lambda m, t: {"type": "final", "content": "x"})
        agent.start("workspace-a", "a")
        agent.start("workspace-b", "b")
        self.assertEqual(len(self.store.list("workspace-a")), 1)

    def test_step_limit_is_enforced(self):
        agent = AgentOrchestrator(self.store, lambda m, t: {
            "type": "tool_call", "name": "noop", "arguments": {}
        }, [ToolSpec("noop", lambda args: {"ok": True})], max_steps=2)
        run = agent.start("workspace-a", "loop")
        self.assertEqual(run.status, "failed")
        self.assertIn("Maximum", run.error)

    def test_run_id_is_validated(self):
        with self.assertRaises(AgentError):
            self.store.get("../escape")


if __name__ == "__main__":
    unittest.main()
