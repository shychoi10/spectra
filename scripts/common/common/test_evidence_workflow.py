"""Bounded transport and saved-response replay tests; no actual CLI is invoked."""
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import evidence_workflow as workflow
from test_condition_recovery import Caller, request
from test_answer_maintenance import Agent, packet


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.config = self.root / "runner.json"
        self.config.write_text(json.dumps({"argv": ["synthetic-agent"]}))
        self.request_path = self.root / "request.json"
        self.output = self.root / "logs" / "run-1"

    def invoke(self, agent):
        def invoke(argv, **kwargs):
            stage = json.loads(kwargs["input"].split("\n", 1)[1])
            response = agent(stage["stage"], stage["payload"])
            return subprocess.CompletedProcess(argv, 0, json.dumps({"agent": "synthetic-reviewer", "result": response}), "diagnostic stderr")
        return invoke

    def create(self, mode="recover", *, agent=None, **kwargs):
        agent = agent or (Caller("Ask", ["u1"]) if mode == "recover" else Agent())
        self.request_path.write_text(json.dumps(request() if mode == "recover" else packet()))
        with patch.object(workflow, "invoke", side_effect=self.invoke(agent)) as mocked:
            receipt = workflow.run_workflow(mode, self.request_path, self.output, self.config,
                                            root=self.root, **kwargs)
        self.assertEqual(mocked.call_count, receipt["physical_dispatches"])
        return receipt

    def update_json(self, path, mutate):
        value = workflow.strict_json(path.read_bytes())
        mutate(value)
        workflow.write_json(path, value)
        return value

    def session_start(self, mode="recover"):
        self.request_path.write_text(json.dumps(request() if mode == "recover" else packet()))
        with patch.object(workflow, "invoke", side_effect=AssertionError("Session work must not dispatch a CLI")):
            return workflow.run_workflow(mode, self.request_path, self.output, root=self.root)

    def submission(self, receipt, agent):
        task_path = self.output / receipt["pending_task"]
        task = workflow.strict_json(task_path.read_bytes())
        envelope = {**task["response_template"], "agent": "synthetic-current-agent",
                    "execution_id": "synthetic-conversation-1",
                    "result": agent(task["stage"], task["payload"])}
        path = task_path.parent / "submission.json"
        workflow.write_json(path, envelope)
        return path

    def session_complete(self, mode="recover", agent=None):
        agent = agent or (Caller("Ask", ["u1"]) if mode == "recover" else Agent())
        receipt = self.session_start(mode)
        with patch.object(workflow, "invoke", side_effect=AssertionError("Unexpected CLI dispatch")):
            for _ in range(8):
                if receipt["state"] != "awaiting_session_result":
                    break
                response = self.submission(receipt, agent)
                receipt = workflow.run_workflow(mode, self.request_path, self.output, root=self.root,
                                                resume=True, response_path=response)
        self.assertEqual(receipt["state"], "candidate_generated")
        return receipt

    def test_current_session_is_default_and_both_engines_complete_with_bound_stage_files(self):
        for mode in ("recover", "maintain"):
            with self.subTest(mode=mode):
                self.output = self.root / "logs" / mode
                receipt = self.session_complete(mode)
                self.assertEqual(receipt["execution_mode"], "current_session")
                self.assertEqual(receipt["physical_dispatches"], 0)
                self.assertEqual(receipt["validated_stages"], len(receipt["calls"]))
                self.assertEqual(receipt["review_status"], "ready_for_independent_review")
                self.assertEqual(receipt["publication_review"], "required")
                artifact = self.output / "candidate.md"
                with patch.object(workflow, "invoke", side_effect=AssertionError("Replay must use saved results")):
                    binding = workflow.verified_binding(self.output, artifact, root=self.root)
                    workflow.verify_registered([binding], artifact, root=self.root)
                for index, record in enumerate(receipt["calls"], 1):
                    call = self.output / "calls" / f"{index:03d}-{record['stage']}"
                    envelope = workflow.strict_json((call / "response.json").read_bytes())
                    self.assertEqual(envelope["execution_id"], record["execution_id"])
                    self.assertEqual(envelope["request_sha256"], receipt["request_sha256"])
                    self.assertEqual(envelope["input_sha256"], record["input_sha256"])
                    self.assertEqual((call / "submission.json").read_bytes(), (call / "response.json").read_bytes())

    def test_session_wait_preserves_source_first_order_and_never_triggers_maintenance_fallback(self):
        receipt = self.session_start("maintain")
        task = workflow.strict_json((self.output / receipt["pending_task"]).read_bytes())
        self.assertEqual(task["stage"], "maintenance_criteria")
        self.assertNotIn("old_answer", task["payload"])
        agent = Agent()
        for stage in ("maintenance_assertions", "maintenance_decision"):
            response = self.submission(receipt, agent)
            receipt = workflow.run_workflow("maintain", self.request_path, self.output, root=self.root,
                                            resume=True, response_path=response)
            task = workflow.strict_json((self.output / receipt["pending_task"]).read_bytes())
            self.assertEqual(task["stage"], stage)
        self.assertEqual(len(receipt["calls"]), 3)
        self.assertFalse((self.output / "result.json").exists())
        self.assertFalse((self.output / "candidate.md").exists())

    def test_pending_resume_without_a_submission_and_completed_resume_are_idempotent(self):
        receipt = self.session_start()
        before = (self.output / "receipt.json").read_bytes()
        repeated = workflow.run_workflow("recover", self.request_path, self.output, root=self.root, resume=True)
        self.assertEqual(repeated, receipt)
        self.assertEqual((self.output / "receipt.json").read_bytes(), before)
        self.output = self.root / "logs" / "completed"
        receipt = self.session_complete()
        before = {path.relative_to(self.output): path.read_bytes() for path in self.output.rglob("*") if path.is_file()}
        repeated = workflow.run_workflow("recover", self.request_path, self.output, root=self.root, resume=True)
        self.assertEqual(repeated, receipt)
        with self.assertRaisesRegex(ValueError, "cannot be replaced"):
            workflow.run_workflow("recover", self.request_path, self.output, root=self.root, resume=True,
                                  response_path=self.root / "must-not-be-read.json")
        self.assertEqual(before, {path.relative_to(self.output): path.read_bytes()
                                 for path in self.output.rglob("*") if path.is_file()})

    def test_session_binding_or_identity_failure_preserves_first_submission_and_stops(self):
        for field, value in (("stage", "recovery_reader"), ("request_sha256", "0" * 64),
                             ("input_sha256", "0" * 64), ("agent", ""),
                             ("execution_id", "<actual conversation execution identity>")):
            with self.subTest(field=field):
                self.output = self.root / "logs" / field
                receipt = self.session_start()
                response = self.submission(receipt, Caller())
                self.update_json(response, lambda envelope: envelope.update({field: value}))
                first = response.read_bytes()
                with self.assertRaises(ValueError):
                    workflow.run_workflow("recover", self.request_path, self.output, root=self.root,
                                          resume=True, response_path=response)
                call = response.parent
                self.assertEqual((call / "response.json").read_bytes(), first)
                failed = workflow.strict_json((self.output / "receipt.json").read_bytes())
                self.assertEqual(failed["state"], "failed")
                self.assertEqual(failed["physical_dispatches"], 0)
                self.assertFalse((self.output / "candidate.md").exists())
                with self.assertRaisesRegex(ValueError, "Only a pending"):
                    workflow.run_workflow("recover", self.request_path, self.output, root=self.root,
                                          resume=True, response_path=response)

    def test_session_request_code_task_and_saved_response_tampering_fail_before_reading_submission(self):
        for kind in ("request", "engine", "adapter", "task", "returned_response"):
            with self.subTest(kind=kind):
                self.output = self.root / "logs" / kind
                receipt = self.session_start()
                if kind == "returned_response":
                    response = self.submission(receipt, Caller())
                    receipt = workflow.run_workflow("recover", self.request_path, self.output, root=self.root,
                                                    resume=True, response_path=response)
                    path = response.parent / "response.json"
                    path.write_bytes(path.read_bytes() + b"\n")
                elif kind == "request":
                    self.request_path.write_bytes(self.request_path.read_bytes() + b"\n")
                elif kind in {"engine", "adapter"}:
                    self.update_json(self.output / "receipt.json", lambda record: record.update({kind + "_sha256": "0" * 64}))
                else:
                    path = self.output / receipt["pending_task"]
                    path.write_bytes(path.read_bytes() + b"\n")
                before = (self.output / "receipt.json").read_bytes()
                with self.assertRaises(ValueError):
                    workflow.run_workflow("recover", self.request_path, self.output, root=self.root, resume=True,
                                          response_path=self.root / "must-not-be-read.json")
                self.assertEqual((self.output / "receipt.json").read_bytes(), before)

    def test_session_replay_rejects_rehashed_changed_prior_result_before_importing_next_response(self):
        receipt = self.session_start()
        response = self.submission(receipt, Caller())
        receipt = workflow.run_workflow("recover", self.request_path, self.output, root=self.root,
                                        resume=True, response_path=response)
        path = response.parent / "response.json"
        self.update_json(path, lambda value: value["result"]["conditions"][0].update(text="Changed condition"))
        record = self.update_json(response.parent / "receipt.json", lambda value: value.update(response_sha256=workflow.sha(path.read_bytes())))
        self.update_json(self.output / "receipt.json", lambda value: value["calls"].__setitem__(0, record))
        pending = self.output / receipt["pending_task"]
        with self.assertRaisesRegex(ValueError, "replay stage or payload mismatch"):
            workflow.run_workflow("recover", self.request_path, self.output, root=self.root, resume=True,
                                  response_path=self.root / "must-not-be-read.json")
        self.assertFalse((pending.parent / "response.json").exists())

    def test_session_result_contract_failure_preserves_engine_review_requirement(self):
        agent = Agent()
        agent.responses["maintenance_assess_new"]["coverage"] = []
        receipt = self.session_complete("maintain", agent)
        self.assertEqual(receipt["review_status"], "review_required")
        with self.assertRaisesRegex(ValueError, "needs review"):
            workflow.verified_binding(self.output, self.output / "candidate.md", root=self.root)

    def test_explicit_runner_is_required_for_call_budget_or_cli_mode(self):
        self.request_path.write_text(json.dumps(request()))
        with patch.object(workflow, "invoke", side_effect=AssertionError("Unexpected CLI")):
            with self.assertRaisesRegex(ValueError, "explicit CLI"):
                workflow.run_workflow("recover", self.request_path, self.output, root=self.root, max_calls=2)
            with self.assertRaisesRegex(ValueError, "without a runner config"):
                workflow.run_workflow("recover", self.request_path, self.output, self.config,
                                      root=self.root, resume=True)
        self.assertFalse(self.output.exists())

    def test_command_defaults_to_session_even_when_runner_environment_is_set_and_waits_with_code_4(self):
        script = Path(__file__).resolve().parents[1] / "bootstrap/run_evidence_workflow.py"
        spec = importlib.util.spec_from_file_location("session_workflow_command", script)
        command = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(command)
        self.request_path.write_text(json.dumps(request()))
        pending = {"state": "awaiting_session_result", "pending_task": "calls/001-recovery_conditions/task.json"}
        with patch.dict("os.environ", {"SPECTRA_AGENT_RUNNER_CONFIG": str(self.config)}), \
                patch.object(command, "run_workflow", return_value=pending) as run, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            status = command.main(["--mode", "recover", "--input", str(self.request_path), "--output", str(self.output)])
        self.assertEqual(status, 4)
        self.assertIsNone(run.call_args.args[3])
        self.assertIn("AWAITING SESSION RESULT", output.getvalue())

    def test_success_replays_without_cli_and_registered_binding_matches(self):
        for mode in ("recover", "maintain"):
            with self.subTest(mode=mode):
                self.output = self.root / "logs" / mode
                receipt = self.create(mode)
                self.assertEqual(receipt["review_status"], "ready_for_independent_review")
                self.assertEqual(receipt["accounting"]["prior_initial_answer_generation"], "not measured")
                artifact = self.output / "candidate.md"
                with patch.object(workflow, "invoke", side_effect=AssertionError("Replay must not invoke agents")):
                    binding = workflow.verified_binding(self.output, artifact, root=self.root)
                    workflow.verify_registered([binding], artifact, root=self.root)
                self.assertEqual(binding["mode"], mode)

    def test_recovery_completion_requires_semantic_coverage_and_resolved_conditions(self):
        result = {"status": "completed", "action": "Stop", "final_answer": "A candidate",
                  "assessments": {"final": {"whole_answer_supported": True, "complete": True}}}
        self.assertTrue(workflow.review_ready("recover", result))
        for key, value in (("unresolved_condition_ids", ["c1"]), ("final_answer", "  "),
                           ("action", "Uncertain"), ("status", "complete")):
            changed = deepcopy(result)
            changed[key] = value
            self.assertFalse(workflow.review_ready("recover", changed))
        result["assessments"]["final"]["complete"] = False
        self.assertFalse(workflow.review_ready("recover", result))

    def test_maintenance_fallback_is_ready_only_when_every_physical_call_returned(self):
        for failed_transport in (True, False):
            with self.subTest(failed_transport=failed_transport):
                self.output = self.root / "logs" / ("failed-call" if failed_transport else "invalid-decision")
                agent = Agent()
                if failed_transport:
                    agent.responses["maintenance_decision"] = RuntimeError("synthetic transport failure")
                else:
                    agent.responses["maintenance_decision"]["action"] = "invalid_action"
                receipt = self.create("maintain", agent=agent)
                result = workflow.strict_json((self.output / "result.json").read_bytes())
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["action"], "full_qa")
                self.assertEqual(receipt["review_status"], "review_required" if failed_transport
                                 else "ready_for_independent_review")
                self.assertEqual(sum(record["status"] == "failed" for record in receipt["calls"]),
                                 int(failed_transport))
                artifact = self.output / "candidate.md"
                if failed_transport:
                    with self.assertRaisesRegex(ValueError, "stage did not return"):
                        workflow.verified_binding(self.output, artifact, root=self.root)
                else:
                    workflow.verified_binding(self.output, artifact, root=self.root)

    def test_candidate_tamper_and_stale_output_are_rejected(self):
        self.create()
        artifact = self.output / "candidate.md"
        artifact.write_text("changed")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            workflow.verified_binding(self.output, artifact, root=self.root)
        with self.assertRaisesRegex(ValueError, "already exists"):
            workflow.run_workflow("recover", self.request_path, self.output, self.config, root=self.root)

    def test_renewed_result_and_candidate_hashes_do_not_bind_an_invented_answer(self):
        self.create()
        result_path = self.output / "result.json"
        self.update_json(result_path, lambda result: result.update(final_answer="Invented replacement"))
        artifact = self.output / "candidate.md"
        artifact.write_text("Invented replacement")
        self.update_json(self.output / "receipt.json", lambda receipt: receipt.update(
            result_sha256=workflow.sha(result_path.read_bytes()), candidate_sha256=workflow.sha(artifact.read_bytes())))
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            workflow.verified_binding(self.output, artifact, root=self.root)

    def test_renewed_request_hash_cannot_reuse_unrelated_call_payloads(self):
        self.create()
        path = self.output / "request.json"
        self.update_json(path, lambda value: value.update(question="An unrelated question"))
        self.update_json(self.output / "receipt.json", lambda receipt: receipt.update(request_sha256=workflow.sha(path.read_bytes())))
        with self.assertRaisesRegex(ValueError, "replay stage or payload mismatch"):
            workflow.verified_binding(self.output, self.output / "candidate.md", root=self.root)

    def test_changed_saved_input_with_refreshed_call_hash_is_rejected(self):
        self.create()
        call = self.output / "calls" / "001-recovery_conditions"
        self.update_json(call / "input.json", lambda value: value.update(question="Changed stage question"))
        record = self.update_json(call / "receipt.json", lambda value: value.update(
            input_sha256=workflow.sha((call / "input.json").read_bytes())))
        self.update_json(self.output / "receipt.json", lambda value: value["calls"].__setitem__(0, record))
        with self.assertRaisesRegex(ValueError, "replay stage or payload mismatch"):
            workflow.verified_binding(self.output, self.output / "candidate.md", root=self.root)

    def test_failed_response_bytes_and_returncode_are_preserved_before_parse(self):
        for returncode, stdout in ((0, "malformed JSON"), (0, '{"result":{}}'), (7, "process failure output")):
            with self.subTest(returncode=returncode, stdout=stdout):
                output = self.root / ("failed-" + str(returncode) + "-" + str(len(stdout)))
                caller = workflow.ApprovedCaller(self.config, output, root=self.root)
                with patch.object(workflow, "invoke", return_value=subprocess.CompletedProcess(
                        ["synthetic-agent"], returncode, stdout, "failure details")):
                    with self.assertRaises((ValueError, RuntimeError)):
                        caller("recovery_diagnosis", {"question": "q"})
                directory = output / "calls" / "001-recovery_diagnosis"
                self.assertEqual((directory / "response.json").read_text(), stdout)
                self.assertEqual((directory / "stderr.txt").read_text(), "failure details")
                record = workflow.strict_json((directory / "receipt.json").read_bytes())
                self.assertEqual(record["returncode"], returncode)
                self.assertEqual(record["status"], "failed")
                self.assertEqual(record["response_sha256"], workflow.sha(stdout.encode()))

    def test_timeout_partial_streams_are_preserved(self):
        caller = workflow.ApprovedCaller(self.config, self.output, root=self.root)
        with patch.object(workflow, "invoke", side_effect=subprocess.TimeoutExpired(
                "synthetic-agent", 1, output=b"partial output", stderr=b"partial errors")):
            with self.assertRaises(subprocess.TimeoutExpired):
                caller("recovery_conditions", {})
        directory = self.output / "calls" / "001-recovery_conditions"
        self.assertEqual((directory / "partial_stdout.txt").read_bytes(), b"partial output")
        self.assertEqual((directory / "partial_stderr.txt").read_bytes(), b"partial errors")

    def test_call_budget_is_enforced_before_an_extra_invocation(self):
        agent = Caller("Ask", ["u1"])
        with self.assertRaisesRegex(RuntimeError, "budget exhausted"):
            self.create(agent=agent, max_calls=1)
        receipt = workflow.strict_json((self.output / "receipt.json").read_bytes())
        self.assertEqual(receipt["physical_dispatches"], 1)
        self.assertEqual(receipt["state"], "failed")
        self.assertFalse((self.output / "candidate.md").exists())
        with self.assertRaisesRegex(ValueError, "no completed candidate"):
            workflow.verified_binding(self.output, self.output / "candidate.md", root=self.root)

    def test_invalid_request_creates_no_workflow_and_invokes_no_agent(self):
        self.request_path.write_text(json.dumps({"question": "incomplete"}))
        with patch.object(workflow, "invoke", side_effect=AssertionError("Unexpected call")):
            with self.assertRaises(ValueError):
                workflow.run_workflow("recover", self.request_path, self.output, self.config, root=self.root)
        self.assertFalse(self.output.exists())

    def test_strict_json_rejects_duplicates_and_nonfinite_numbers(self):
        for raw in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":1e999}'):
            with self.assertRaises(ValueError):
                workflow.strict_json(raw)

    def test_receipt_replace_failure_preserves_previous_record(self):
        path = self.root / 'receipt.json'
        path.write_bytes(b'{"state":"started"}\n')
        with patch('os.replace', side_effect=OSError('replace failed')):
            with self.assertRaises(OSError):
                workflow.write_json(path, {'state': 'candidate_generated'})
        self.assertEqual(path.read_bytes(), b'{"state":"started"}\n')
        self.assertFalse(list(self.root.glob('.receipt.json.*.tmp')))

    def test_receipt_symlink_and_invalid_json_preserve_existing_record(self):
        path = self.root / 'receipt.json'
        path.write_bytes(b'preserved\n')
        link = self.root / 'link.json'
        link.symlink_to(path)
        for destination, value in ((link, {'state': 'returned'}), (path, {'value': float('nan')})):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                workflow.write_json(destination, value)
            self.assertEqual(path.read_bytes(), b'preserved\n')


if __name__ == "__main__":
    unittest.main()
