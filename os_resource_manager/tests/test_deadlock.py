import copy, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osim import deadlock
from osim.errors import ValidationError

SAMPLE_STATE = {"available": [3, 3, 2],
         "max": [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]],
         "allocation": [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]}


class TestBanker(unittest.TestCase):
    def test_safe_sequence(self):
        rv = deadlock.check_state(SAMPLE_STATE)
        self.assertTrue(rv["safe"])
        self.assertEqual(rv["sequence"], ["P1", "P3", "P4", "P0", "P2"])

    def test_request_granted_when_safe(self):
        rv = deadlock.request_resources(SAMPLE_STATE, 1, [1, 0, 2])
        self.assertTrue(rv["granted"])

    def test_request_denied_when_unavailable(self):
        st_copy = copy.deepcopy(SAMPLE_STATE)
        st_copy["available"] = [2, 3, 0]
        self.assertFalse(deadlock.request_resources(st_copy, 4, [3, 3, 0])["granted"])

    def test_request_denied_when_unsafe(self):
        st_copy = copy.deepcopy(SAMPLE_STATE)
        st_copy["available"], st_copy["allocation"][1] = [2, 3, 0], [3, 0, 2]
        rv = deadlock.request_resources(st_copy, 0, [0, 2, 0])
        self.assertFalse(rv["granted"])
        self.assertIn("UNSAFE", rv["reason"])

    def test_request_exceeding_need_denied(self):
        rv = deadlock.request_resources(SAMPLE_STATE, 1, [9, 9, 9])
        self.assertFalse(rv["granted"])
        self.assertIn("maximum", rv["reason"])

    def test_state_not_mutated(self):
        snapshot = copy.deepcopy(SAMPLE_STATE)
        deadlock.request_resources(SAMPLE_STATE, 1, [1, 0, 2])
        self.assertEqual(snapshot, SAMPLE_STATE)

    def test_unsafe_state_detected(self):
        st_copy = {"available": [1, 0], "max": [[3, 2], [2, 3]], "allocation": [[1, 1], [1, 2]]}
        self.assertFalse(deadlock.check_state(st_copy)["safe"])

    # invalid / boundary
    def test_bad_process_and_vector(self):
        with self.assertRaises(ValidationError):
            deadlock.request_resources(SAMPLE_STATE, 99, [0, 0, 0])
        with self.assertRaises(ValidationError):
            deadlock.request_resources(SAMPLE_STATE, 1, [1, 0])
        with self.assertRaises(ValidationError):
            deadlock.request_resources(SAMPLE_STATE, 1, [-1, 0, 0])

    def test_allocation_above_max_rejected(self):
        bad_case = {"available": [1], "max": [[2]], "allocation": [[3]]}
        with self.assertRaises(ValidationError):
            deadlock.check_state(bad_case)

    def test_ragged_matrix_rejected(self):
        with self.assertRaises(ValidationError):
            deadlock.check_state({"available": [1, 1], "max": [[1, 1], [1]], "allocation": [[0, 0], [0]]})

    def test_zero_request_is_granted(self):
        self.assertTrue(deadlock.request_resources(SAMPLE_STATE, 0, [0, 0, 0])["granted"])


class TestDetection(unittest.TestCase):
    BASE_CASE = {"available": [0, 0, 0],
            "allocation": [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]],
            "request": [[0, 0, 0], [2, 0, 2], [0, 0, 0], [1, 0, 0], [0, 0, 2]]}

    def test_no_deadlock(self):
        self.assertFalse(deadlock.detect_deadlock(self.BASE_CASE)["has_deadlock"])

    def test_deadlock_found(self):
        det_case = copy.deepcopy(self.BASE_CASE)
        det_case["request"][2] = [0, 0, 1]
        rv = deadlock.detect_deadlock(det_case)
        self.assertEqual(rv["deadlocked"], ["P1", "P2", "P3", "P4"])

    def test_missing_key(self):
        with self.assertRaises(ValidationError):
            deadlock.detect_deadlock({"available": [0]})


if __name__ == "__main__":
    unittest.main()
