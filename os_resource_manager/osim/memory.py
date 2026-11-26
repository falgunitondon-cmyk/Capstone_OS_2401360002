"""Module 2 - Memory management.

Part A: page replacement (FIFO, LRU, Optimal, Clock/second-chance).
Part B: contiguous allocation (first / best / worst fit) with fragmentation stats.
"""
from typing import Dict, List

from .errors import SimulationError, ValidationError
from .logger import get_logger
from .models import PageResult
from .validators import validate_frames

logger = get_logger("memory")
PAGE_ALGOS = ["FIFO", "LRU", "OPT", "CLOCK"]


# ------------------------------------------------------------- page replacement
def _victim_opt(slots, page_seq, cursor):
    far_page, far_use = None, -1
    for pg in slots:
        try:
            next_use = page_seq.index(pg, cursor + 1)
        except ValueError:
            return pg                 # never used again -> ideal victim
        if next_use > far_use:
            far_page, far_use = pg, next_use
    return far_page


def simulate_pages(page_seq: List[int], slot_count: int, policy_name: str) -> PageResult:
    slot_count = validate_frames(slot_count)
    if not page_seq:
        raise ValidationError("Reference string is empty.")
    policy = policy_name.upper()
    if policy not in PAGE_ALGOS:
        raise SimulationError(f"Unknown page-replacement algorithm {policy_name!r}.")

    slots: List[int] = []
    last_seen: Dict[int, int] = {}
    use_bit: Dict[int, int] = {}
    clock_hand = 0
    fault_cnt = hit_cnt = 0
    step_log = []

    for cursor, pg in enumerate(page_seq):
        victim = None
        if pg in slots:
            hit_cnt += 1
            is_fault = False
            last_seen[pg] = cursor
            use_bit[pg] = 1
        else:
            is_fault = True
            fault_cnt += 1
            if len(slots) < slot_count:
                slots.append(pg)
                use_bit[pg] = 1
            else:
                if policy == "FIFO":
                    victim_idx = 0
                elif policy == "LRU":
                    victim_idx = slots.index(min(slots, key=lambda fr_n: last_seen[fr_n]))
                elif policy == "OPT":
                    victim_idx = slots.index(_victim_opt(slots, page_seq, cursor))
                else:  # CLOCK
                    while use_bit[slots[clock_hand]]:
                        use_bit[slots[clock_hand]] = 0
                        clock_hand = (clock_hand + 1) % slot_count
                    victim_idx = clock_hand
                    clock_hand = (clock_hand + 1) % slot_count
                victim = slots[victim_idx]
                use_bit.pop(victim, None)
                if policy == "FIFO":
                    slots.pop(0)
                    slots.append(pg)
                else:
                    slots[victim_idx] = pg
                use_bit[pg] = 1
            last_seen[pg] = cursor
        step_log.append({"ref": pg, "frames": list(slots), "fault": is_fault, "evicted": victim})
    logger.info("Paging %s frames=%d refs=%d faults=%d", policy, slot_count, len(page_seq), fault_cnt)
    return PageResult(policy, slot_count, fault_cnt, hit_cnt, step_log)


def sweep_frames(page_seq: List[int], frame_limit: int) -> Dict[str, List[int]]:
    """Fault counts for 1..max_frames frames for every algorithm (for charts)."""
    return {alg: [simulate_pages(page_seq, fr_n, alg).faults for fr_n in range(1, frame_limit + 1)]
            for alg in PAGE_ALGOS}


# -------------------------------------------------------- contiguous allocation
class Allocator:
    """Dynamic-partition allocator with hole coalescing."""
    STRATEGIES = ("first", "best", "worst")

    def __init__(self, capacity: int, fit_mode: str):
        if fit_mode not in self.STRATEGIES:
            raise SimulationError(f"Strategy must be one of {self.STRATEGIES}.")
        if capacity < 1:
            raise ValidationError("Total memory must be positive.")
        self.total, self.strategy = capacity, fit_mode
        self.holes: List[List[int]] = [[0, capacity]]      # [start, size]
        self.allocs: Dict[str, tuple] = {}
        self.failed: List[str] = []

    def alloc(self, blk_name: str, blk_size: int) -> bool:
        if blk_size < 1:
            raise ValidationError(f"{blk_name}: size must be >= 1.")
        if blk_name in self.allocs:
            raise ValidationError(f"{blk_name} already has an allocation.")
        candidates = [hole_item for hole_item in self.holes if hole_item[1] >= blk_size]
        if not candidates:
            self.failed.append(blk_name)
            logger.warning("Allocation of %s (%d) failed under %s-fit", blk_name, blk_size, self.strategy)
            return False
        chosen_hole = (candidates[0] if self.strategy == "first" else
                min(candidates, key=lambda hole_item: hole_item[1]) if self.strategy == "best" else
                max(candidates, key=lambda hole_item: hole_item[1]))
        self.allocs[blk_name] = (chosen_hole[0], blk_size)
        if chosen_hole[1] == blk_size:
            self.holes.remove(chosen_hole)
        else:
            chosen_hole[0] += blk_size
            chosen_hole[1] -= blk_size
        return True

    def free(self, blk_name: str) -> None:
        if blk_name not in self.allocs:
            raise ValidationError(f"Cannot free {blk_name!r}: no such allocation.")
        seg_begin, seg_size = self.allocs.pop(blk_name)
        self.holes.append([seg_begin, seg_size])
        self.holes.sort()
        coalesced = [self.holes[0]]
        for seg_start, seg_len in self.holes[1:]:
            if coalesced[-1][0] + coalesced[-1][1] == seg_start:
                coalesced[-1][1] += seg_len
            else:
                coalesced.append([seg_start, seg_len])
        self.holes = coalesced

    def stats(self) -> dict:
        free_sum = sum(hole_item[1] for hole_item in self.holes)
        max_hole = max((hole_item[1] for hole_item in self.holes), default=0)
        frag_pct = round(100.0 * (1 - max_hole / free_sum), 2) if free_sum else 0.0
        return {"strategy": self.strategy, "used": self.total - free_sum,
                "free": free_sum, "largest_hole": max_hole, "holes": len(self.holes),
                "external_fragmentation_pct": frag_pct, "failed": list(self.failed),
                "utilization_pct": round(100.0 * (self.total - free_sum) / self.total, 2)}


def run_allocation(capacity: int, op_list, fit_mode: str) -> dict:
    alloc_obj = Allocator(capacity, fit_mode)
    for op_kind, blk_name, blk_size in op_list:
        alloc_obj.alloc(blk_name, blk_size) if op_kind == "alloc" else alloc_obj.free(blk_name)
    summary_out = alloc_obj.stats()
    summary_out["layout"] = sorted((seg_start, hole_len, proc_cnt) for proc_cnt, (seg_start, hole_len) in alloc_obj.allocs.items())
    summary_out["holes_list"] = [tuple(hole_item) for hole_item in alloc_obj.holes]
    logger.info("Allocation %s-fit total=%d failed=%s", fit_mode, capacity, summary_out["failed"])
    return summary_out
