"""Module 4 - Storage: disk-head scheduling.

Algorithms: FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK.
Head movement includes the return jump of C-SCAN / C-LOOK (documented choice).
"""
from typing import List

from .errors import SimulationError
from .logger import get_logger
from .models import DiskResult
from .validators import validate_disk

logger = get_logger("storage")
DISK_ALGOS = ["FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK"]


def _order(policy: str, head_pos: int, req_queue: List[int], cyl_count: int, sweep_dir: str) -> List[int]:
    """Return the sequence of head positions visited (starting after `head`)."""
    last_cyl = cyl_count - 1
    if policy == "FCFS":
        return list(req_queue)
    if policy == "SSTF":
        waiting_list, cur_pos, visited = list(req_queue), head_pos, []
        while waiting_list:
            closest = min(waiting_list, key=lambda rq_val: (abs(rq_val - cur_pos), rq_val))
            visited.append(closest)
            waiting_list.remove(closest)
            cur_pos = closest
        return visited
    below = sorted(rq_val for rq_val in req_queue if rq_val < head_pos)
    above = sorted(rq_val for rq_val in req_queue if rq_val >= head_pos)
    going_up = sweep_dir == "up"
    if policy == "SCAN":
        return (above + ([last_cyl] if below else []) + below[::-1]) if going_up else \
               (below[::-1] + ([0] if above else []) + above)
    if policy == "C-SCAN":
        return (above + [last_cyl, 0] + below) if going_up else (below[::-1] + [0, last_cyl] + above[::-1])
    if policy == "LOOK":
        return (above + below[::-1]) if going_up else (below[::-1] + above)
    if policy == "C-LOOK":
        return (above + below) if going_up else (below[::-1] + above[::-1])
    raise SimulationError(f"Unknown disk algorithm {policy!r}.")


def run(policy_name: str, head_pos: int, req_list: List[int], cyl_count: int = 200,
        sweep_dir: str = "up") -> DiskResult:
    validate_disk({"cylinders": cyl_count, "head": head_pos, "requests": req_list, "direction": sweep_dir})
    policy = policy_name.upper()
    if policy not in DISK_ALGOS:
        raise SimulationError(f"Unknown disk algorithm {policy_name!r}. Choose from {DISK_ALGOS}.")
    visit_order = _order(policy, head_pos, req_list, cyl_count, sweep_dir)
    total_move, cur_pos = 0, head_pos
    for cyl in visit_order:
        total_move += abs(cyl - cur_pos)
        cur_pos = cyl
    mean_seek = round(total_move / len(req_list), 2)
    logger.info("Disk %s head=%d requests=%d movement=%d", policy, head_pos, len(req_list), total_move)
    return DiskResult(policy, visit_order, total_move, mean_seek)


def compare_all(head_pos, req_list, cyl_count=200, sweep_dir="up"):
    return {alg_name: run(alg_name, head_pos, req_list, cyl_count, sweep_dir) for alg_name in DISK_ALGOS}
