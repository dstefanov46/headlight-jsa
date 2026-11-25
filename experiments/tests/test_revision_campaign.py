import json
from pathlib import Path
import tempfile
import unittest
from experiments.scripts import revision_campaign as batch

class FakeRunner:
    def __init__(self, failure=None): self.calls=[]; self.failure=failure
    def run(self, stage, output, env):
        self.calls.append(stage["name"])
        status = self.failure[1] if self.failure and self.failure[0]==stage["name"] else "complete"
        path=output / stage["result_file"]
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({"status":status,"cleanup_verified":status!="restoration-unconfirmed"}))
        return 3 if status=="restoration-unconfirmed" else 1 if status=="incomplete" else 0

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def test_plan_does_not_execute_any_command(self):
        runner=FakeRunner()
        result=batch.run_campaign(self.root/"plan",runner=runner)
        self.assertEqual(result["status"],"planned")
        self.assertEqual(runner.calls,[])
        self.assertEqual(len(result["plan"]["stages"]),9)
    def test_complete_batch_records_all_attempts_and_checksums(self):
        runner=FakeRunner()
        result=batch.run_campaign(self.root/"live",execute=True,runner=runner)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(runner.calls),9)
        self.assertTrue((self.root/"live/SHA256SUMS").is_file())
    def test_uncertain_restoration_stops_following_stages(self):
        runner=FakeRunner(("measured-pair","restoration-unconfirmed"))
        result=batch.run_campaign(self.root/"unsafe",execute=True,runner=runner)
        self.assertEqual(result["status"],"restoration-unconfirmed")
        self.assertNotIn("crp-normal",runner.calls)
    def test_incomplete_fault_with_confirmed_cleanup_preserves_other_cases(self):
        runner=FakeRunner(("crp-stale-status","incomplete"))
        result=batch.run_campaign(self.root/"partial",execute=True,runner=runner)
        self.assertEqual(result["status"],"incomplete")
        self.assertIn("crp-partition",runner.calls)
    def test_resume_keeps_successes_and_retries_failed_case_in_new_output(self):
        first=batch.run_campaign(self.root/"first",execute=True,runner=FakeRunner(("crp-stale-status","incomplete")))
        original=(self.root/"first/summary.json").read_bytes()
        runner=FakeRunner()
        second=batch.run_campaign(self.root/"second",execute=True,runner=runner,resume_from=self.root/"first")
        self.assertEqual(second["status"],"complete")
        self.assertEqual(runner.calls,["startup","preflight","predictive-readiness","crp-stale-status"])
        self.assertEqual((self.root/"first/summary.json").read_bytes(),original)
    def test_tampered_resume_receipt_is_not_accepted(self):
        batch.run_campaign(self.root/"first",execute=True,runner=FakeRunner())
        (self.root/"first/measured-pair/status.json").write_text("{}")
        with self.assertRaises(ValueError):
            batch.run_campaign(self.root/"second",execute=True,runner=FakeRunner(),resume_from=self.root/"first")

    def test_child_exception_after_launch_is_not_resumable_without_restoration(self):
        class Broken(FakeRunner):
            def run(self, stage, output, env):
                if stage["name"]=="measured-pair": raise RuntimeError("private-token")
                return super().run(stage,output,env)
        result=batch.run_campaign(self.root/"broken",execute=True,runner=Broken())
        self.assertEqual(result["status"],"restoration-unconfirmed")
        self.assertEqual(result["active_stage"],"measured-pair")
        self.assertNotIn("private-token",(self.root/"broken/summary.json").read_text())
        with self.assertRaises(ValueError):
            batch.run_campaign(self.root/"resume",execute=True,runner=FakeRunner(),resume_from=self.root/"broken")

    def test_transitive_resume_checks_original_raw_artifacts(self):
        batch.run_campaign(self.root/"one",execute=True,runner=FakeRunner())
        batch.run_campaign(self.root/"two",execute=True,runner=FakeRunner(),resume_from=self.root/"one")
        (self.root/"one/measured-pair/status.json").write_text("{}")
        with self.assertRaises(ValueError):
            batch.run_campaign(self.root/"three",execute=True,runner=FakeRunner(),resume_from=self.root/"two")

    def test_repaired_controller_endpoint_replaces_stale_inherited_value(self):
        env=batch.inherited_environment({"HEADLIGHT_PROMETHEUS_URL":"http://new:9090", 
                                       "HEADLIGHT_CONTROLLER_PROMETHEUS_URL":"http://old:9090"})
        self.assertEqual(env["HEADLIGHT_CONTROLLER_PROMETHEUS_URL"],"http://new:9090")

    def test_predictive_idle_downgrade_does_not_hide_wrong_bundle_or_restart(self):
        pod={"runtime":{"fresh_decision":True,"bundle_matches":True,"services":[{
            "status":"predictive-input-stale","model_status":"predictive-input-stale"}]},
            "endpoints":[{"kind":"prometheus","passed":True},{"kind":"actions-handler-tcp","passed":True}]}
        evidence={"passed":False,"instance_stable":True,"pods":[pod]}
        stage={"name":"predictive-readiness"}
        self.assertEqual(batch.classify(stage,1,evidence),"observed-input-gap")
        pod["runtime"]["bundle_matches"]=False
        self.assertEqual(batch.classify(stage,1,evidence),"incomplete")
        pod["runtime"]["bundle_matches"]=True
        evidence["instance_stable"]=False
        self.assertEqual(batch.classify(stage,1,evidence),"incomplete")

    def test_missing_normal_control_blocks_fault_trials(self):
        runner=FakeRunner(("crp-normal","incomplete"))
        result=batch.run_campaign(self.root/"control",execute=True,runner=runner)
        self.assertEqual(result["status"],"incomplete")
        self.assertNotIn("crp-stale-status",runner.calls)

    def test_verified_recovery_receipt_clears_only_its_unresolved_fault(self):
        class Fault(FakeRunner):
            def run(self,stage,output,env):
                code=super().run(stage,output,env)
                if stage["name"]=="crp-partition":
                    folder=output/"partition"
                    folder.mkdir()
                    (folder/"journal.json").write_text('{"scenario":"partition"}')
                return code
        old=self.root/"unsafe"
        batch.run_campaign(old,execute=True,runner=Fault(("crp-partition","restoration-unconfirmed")))
        journal=old/"crp-partition/partition/journal.json"
        receipt=self.root/"restoration.json"
        receipt.write_text(json.dumps({"status":"complete","restoration_errors":[],
            "source_journal":str(journal),"source_journal_sha256":batch.digest(journal)}))
        runner=FakeRunner()
        result=batch.run_campaign(self.root/"restored",execute=True,runner=runner,resume_from=old,recovery_receipt=receipt)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(runner.calls,["startup","preflight","predictive-readiness","crp-partition"])
