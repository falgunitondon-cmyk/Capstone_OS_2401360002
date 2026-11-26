import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osim import scheduler
from osim.errors import SimulationError, ValidationError
from osim.models import Process

SAMPLE_JOBS = [Process("P1", 0, 8), Process("P2", 1, 4), Process("P3", 2, 9), Process("P4", 3, 5)]


class TestScheduler(unittest.TestCase):
    # ---- valid
    def test_known_averages(self):
        expect = {"FCFS": 8.75, "SJF": 7.75, "SRTF": 6.5}
        for policy, wait_val in expect.items():
            self.assertEqual(scheduler.run(SAMPLE_JOBS, policy).summary["avg_waiting"], wait_val, policy)

    def test_every_process_completes_and_conserves_cpu_time(self):
        for policy in scheduler.ALGORITHMS:
            result_obj = scheduler.run(SAMPLE_JOBS, policy, 3)
            busy_time = sum(seg_e - seg_s for proc, seg_s, seg_e in result_obj.gantt if proc)
            self.assertEqual(busy_time, sum(proc.burst for proc in SAMPLE_JOBS), policy)
            for rec in result_obj.rows:
                self.assertEqual(rec["turnaround"], rec["waiting"] + rec["burst"])

    def test_priority_picks_lowest_number_first(self):
        jobs = [Process("A", 0, 5, 3), Process("B", 0, 5, 1)]
        self.assertEqual(scheduler.run(jobs, "PRIORITY").gantt[0][0], "B")

    def test_round_robin_quantum(self):
        result_obj = scheduler.run([Process("A", 0, 5), Process("B", 0, 5)], "RR", 2)
        self.assertEqual([seg[0] for seg in result_obj.gantt], ["A", "B", "A", "B", "A", "B"])

    # ---- boundary
    def test_single_process(self):
        result_obj = scheduler.run([Process("A", 0, 1)], "SRTF")
        self.assertEqual(result_obj.summary["avg_waiting"], 0)
        self.assertEqual(result_obj.summary["cpu_utilization"], 100.0)

    def test_idle_gap_recorded(self):
        result_obj = scheduler.run([Process("A", 0, 2), Process("B", 10, 2)], "FCFS")
        self.assertIn((None, 2, 10), result_obj.gantt)
        self.assertLess(result_obj.summary["cpu_utilization"], 100)

    def test_quantum_larger_than_bursts_equals_fcfs(self):
        rr_wait = scheduler.run(SAMPLE_JOBS, "RR", 1000).summary["avg_waiting"]
        self.assertEqual(rr_wait, scheduler.run(SAMPLE_JOBS, "FCFS").summary["avg_waiting"])

    def test_all_arrive_late(self):
        result_obj = scheduler.run([Process("A", 50, 3)], "FCFS")
        self.assertEqual(result_obj.rows[0]["response"], 0)

    # ---- invalid
    def test_empty_workload(self):
        with self.assertRaises(ValidationError):
            scheduler.run([], "FCFS")

    def test_zero_burst_and_negative_arrival(self):
        with self.assertRaises(ValidationError):
            scheduler.run([Process("A", 0, 0)], "FCFS")
        with self.assertRaises(ValidationError):
            scheduler.run([Process("A", -1, 3)], "FCFS")

    def test_duplicate_pid(self):
        with self.assertRaises(ValidationError):
            scheduler.run([Process("A", 0, 3), Process("A", 1, 3)], "FCFS")

    def test_bad_quantum_and_algorithm(self):
        with self.assertRaises(ValidationError):
            scheduler.run(SAMPLE_JOBS, "RR", 0)
        with self.assertRaises(SimulationError):
            scheduler.run(SAMPLE_JOBS, "LOTTERY")


if __name__ == "__main__":
    unittest.main()
