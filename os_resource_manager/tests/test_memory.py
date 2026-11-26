import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osim import memory
from osim.errors import SimulationError, ValidationError

REF_STR = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]
BELADY_STR = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]


class TestPaging(unittest.TestCase):
    def test_known_fault_counts(self):
        counts = {alg: memory.simulate_pages(REF_STR, 3, alg).faults for alg in ("FIFO", "LRU", "OPT")}
        self.assertEqual(counts, {"FIFO": 15, "LRU": 12, "OPT": 9})

    def test_optimal_is_never_worse(self):
        for frame_n in range(1, 6):
            opt_faults = memory.simulate_pages(REF_STR, frame_n, "OPT").faults
            for alg in ("FIFO", "LRU", "CLOCK"):
                self.assertLessEqual(opt_faults, memory.simulate_pages(REF_STR, frame_n, alg).faults)

    def test_belady_anomaly(self):
        self.assertEqual(memory.simulate_pages(BELADY_STR, 3, "FIFO").faults, 9)
        self.assertEqual(memory.simulate_pages(BELADY_STR, 4, "FIFO").faults, 10)

    def test_faults_plus_hits_equals_references(self):
        rv = memory.simulate_pages(REF_STR, 3, "LRU")
        self.assertEqual(rv.faults + rv.hits, len(REF_STR))

    # boundary
    def test_one_frame_every_change_faults(self):
        self.assertEqual(memory.simulate_pages([1, 1, 2, 2, 1], 1, "FIFO").faults, 3)

    def test_frames_ge_distinct_pages_only_cold_faults(self):
        self.assertEqual(memory.simulate_pages(REF_STR, 8, "LRU").faults, len(set(REF_STR)))

    def test_single_reference(self):
        self.assertEqual(memory.simulate_pages([5], 2, "OPT").faults, 1)

    # invalid
    def test_invalid_inputs(self):
        with self.assertRaises(ValidationError):
            memory.simulate_pages(REF_STR, 0, "FIFO")
        with self.assertRaises(ValidationError):
            memory.simulate_pages([], 3, "FIFO")
        with self.assertRaises(SimulationError):
            memory.simulate_pages(REF_STR, 3, "RANDOM")


class TestAllocation(unittest.TestCase):
    OP_LIST = [("alloc", "A", 300), ("alloc", "B", 200), ("alloc", "C", 100), ("free", "B", 0)]

    def test_first_best_worst_differ(self):
        first_alloc = memory.Allocator(1000, "first")
        best_alloc = memory.Allocator(1000, "best")
        for alloc_obj in (first_alloc, best_alloc):
            for op_kind, blk, blk_size in self.OP_LIST:
                alloc_obj.alloc(blk, blk_size) if op_kind == "alloc" else alloc_obj.free(blk)
            alloc_obj.alloc("D", 150)
        self.assertEqual(first_alloc.allocs["D"][0], 300)     # first hole (freed B)
        self.assertEqual(best_alloc.allocs["D"][0], 300)      # 200-hole is tightest fit

    def test_coalescing(self):
        alloc_obj = memory.Allocator(100, "first")
        alloc_obj.alloc("A", 40); alloc_obj.alloc("B", 40)
        alloc_obj.free("A"); alloc_obj.free("B")
        self.assertEqual(alloc_obj.holes, [[0, 100]])

    def test_allocation_failure_logged(self):
        alloc_obj = memory.Allocator(100, "first")
        self.assertFalse(alloc_obj.alloc("BIG", 101))
        self.assertEqual(alloc_obj.failed, ["BIG"])

    def test_exact_fit_removes_hole(self):
        alloc_obj = memory.Allocator(100, "best")
        self.assertTrue(alloc_obj.alloc("A", 100))
        self.assertEqual(alloc_obj.holes, [])
        self.assertEqual(alloc_obj.stats()["utilization_pct"], 100.0)

    def test_invalid(self):
        alloc_obj = memory.Allocator(100, "first")
        with self.assertRaises(ValidationError):
            alloc_obj.free("ghost")
        with self.assertRaises(ValidationError):
            alloc_obj.alloc("Z", 0)
        alloc_obj.alloc("A", 10)
        with self.assertRaises(ValidationError):
            alloc_obj.alloc("A", 10)
        with self.assertRaises(SimulationError):
            memory.Allocator(100, "random")


if __name__ == "__main__":
    unittest.main()
