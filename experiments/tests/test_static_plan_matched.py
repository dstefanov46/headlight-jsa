import sys
import unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from headlight.profile import load_service_profile
from headlight.closed_loop_v2 import ClosedLoopConfig, ClosedLoopEnvironment, ControllerAction, run_episode
from experiments.lib.static_plan_matched import fixed_placement
from experiments.lib.matched_closed_loop import StaticClosedLoopEnvironment, FixedStaticController

class StaticPlanTests(unittest.TestCase):
    def setUp(self):
        self.profile=load_service_profile(ROOT/'ai-module/configs/service_profiles/advanced-ticket.json')
    def vector(self,n):
        plan=fixed_placement(n,self.profile)
        return np.array([[plan[name][c] for c in ('cluster2','cluster3')] for name in self.profile.node_order])
    def test_all_bounds_and_fixed_databases(self):
        for n in (2,3,4,6,8,10,12,14):
            plan=fixed_placement(n,self.profile)
            for node in self.profile.nodes:
                self.assertTrue(1<=plan[node.name]['cluster2']<=6)
                self.assertTrue(1<=plan[node.name]['cluster3']<=8)
                self.assertEqual(sum(plan[node.name].values()),n if node.scalable else 2)
    def test_pending_capacity_and_trace_repeatability(self):
        vector=self.vector(14); config=ClosedLoopConfig(steps=40)
        for case in ('gradual-ramp','capacity-readiness-failure'):
            environment=StaticClosedLoopEnvironment(case=case,seed=711,config=config,placement=vector)
            dynamic=ClosedLoopEnvironment(case=case,seed=711,config=config)
            self.assertEqual(environment.trace_hash,dynamic.trace_hash)
            np.testing.assert_array_equal(environment.ready_placement,0)
            action=ControllerAction(vector.sum(-1),vector,'fixed')
            while not environment.done:
                observation,applied=environment.step(action)
                np.testing.assert_array_equal(observation.desired_placement,vector)
                self.assertTrue(np.all(observation.ready_placement.sum(0)<=environment._cluster_capacities()))
                self.assertEqual(applied.replica_changes,0)
            if case=='capacity-readiness-failure': self.assertGreater(observation.pending_replicas.sum(),0)
            first=run_episode(environment,FixedStaticController(vector))
            second=run_episode(environment,FixedStaticController(vector))
            for key in ('success_rate','mean_pod_count','migration_proxy'): self.assertEqual(first[key],second[key])
    def test_changed_desired_rejected(self):
        vector=self.vector(4)
        env=StaticClosedLoopEnvironment(case='gradual-ramp',seed=711,placement=vector)
        with self.assertRaises(ValueError): env.step(ControllerAction(np.ones(18)*2,np.ones((18,2)),'reactive'))

    def test_database_capacity_is_reserved_while_starting(self):
        from headlight.synthetic_v2 import DATABASE_NODES
        vector=self.vector(14)
        env=StaticClosedLoopEnvironment(case='gradual-ramp',seed=711,config=ClosedLoopConfig(normal_cluster_capacity=(18,18)),placement=vector)
        database=np.array([name in DATABASE_NODES for name in self.profile.node_order])
        env.startup_steps[database]=10; env.startup_steps[~database]=1
        action=ControllerAction(vector.sum(-1),vector,'fixed')
        env.step(action)
        self.assertEqual(env.ready_placement[database].sum(),0)
        self.assertTrue(np.all(env.ready_placement.sum(0)<=18-vector[database].sum(0)))
        for _ in range(9): env.step(action)
        np.testing.assert_array_equal(env.ready_placement[database],vector[database])
        self.assertTrue(np.all(env.ready_placement.sum(0)<=18))

if __name__=='__main__': unittest.main()
