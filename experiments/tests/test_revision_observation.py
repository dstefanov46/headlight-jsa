import unittest
from experiments.scripts.revision_observation import summarize_resources

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.instance = {"context":"cluster2", "namespace":"trainticket", "pod":"app-a", "container":"app",
            "uid":"u1", "container_id":"container://abc", "birth":0, "end":None, "components":["trainticket:cluster2:app"]}
        self.labels = {"namespace":"trainticket", "pod":"app-a", "container":"app", "uid":"u1"}
    def stream(self, signal, values, labels=None):
        return {"source_context":"cluster2", "signal":signal, "scrape_interval_seconds":30, "metric":labels or self.labels, "values":values}
    def test_source_timestamps_clip_cpu_and_time_weight_memory(self):
        samples=[self.stream("cpu", [[-1,99],[0,100],[30,103],[60,106],[61,200]]),
                 self.stream("memory", [[0,10],[30,20],[60,30]])]
        result=summarize_resources(samples,[self.instance],0,60)
        self.assertTrue(result["complete"])
        total=result["components"][0]
        self.assertEqual(total["cpu_seconds"],6)
        self.assertEqual(total["mean_working_set_bytes"],20)
    def test_missing_or_nonfinite_samples_are_not_zero(self):
        result=summarize_resources([self.stream("cpu",[[0,1],[60,float("nan")]])],[self.instance],0,60)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["components"][0]["cpu_seconds"])
        self.assertIsNone(result["components"][0]["mean_working_set_bytes"])
    def test_same_name_replacement_does_not_borrow_old_uid(self):
        other=dict(self.instance,uid="u2",container_id="container://def")
        result=summarize_resources([self.stream("cpu",[[0,1],[30,2],[60,3]])],[other],0,60)
        self.assertFalse(result["complete"])
    def test_duplicate_streams_not_double_counted_and_reset_recorded(self):
        cpu=self.stream("cpu",[[0,10],[30,1],[60,3]])
        result=summarize_resources([cpu,cpu,self.stream("memory",[[0,10],[30,10],[60,10]])],[self.instance],0,60)
        self.assertTrue(result["complete"])
        self.assertEqual(result["components"][0]["cpu_seconds"],3)
        self.assertEqual(result["instances"][0]["cpu"]["counter_resets"],1)
    def test_missing_component_instance_prevents_partial_total(self):
        other=dict(self.instance,pod="app-b",uid="u2",container_id="container://def")
        data=[self.stream("cpu",[[0,1],[30,2],[60,3]]),self.stream("memory",[[0,10],[30,10],[60,10]])]
        result=summarize_resources(data,[self.instance,other],0,60)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["components"][0]["cpu_seconds"])

    def test_two_endpoint_scrapes_cannot_hide_a_long_gap(self):
        result=summarize_resources([self.stream("cpu",[[0,1],[1200,3]]),
            self.stream("memory",[[0,10],[1200,10]])],[self.instance],0,1200)
        self.assertFalse(result["complete"])

    def test_safe_projection_preserves_runtime_identity(self):
        from experiments.scripts.preflight_capture import safe_item
        p={"kind":"Pod","metadata":{"name":"ai","uid":"u"},"spec":{},
           "status":{"containerStatuses":[{"name":"ai","containerID":"container://abc"}]}}
        self.assertEqual(safe_item(p)["status"]["containerStatuses"][0]["containerID"],"container://abc")
