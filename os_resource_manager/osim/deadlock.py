"""Module 3 - Deadlock handling: Banker's algorithm (avoidance) and the
detection algorithm for multiple-instance resources."""
from typing import List

from .errors import ValidationError
from .logger import get_logger
from .validators import validate_banker, validate_detection

logger = get_logger("deadlock")


def _need(max_mtx, alloc_mtx):
    return [[max_mtx[pi][rj] - alloc_mtx[pi][rj] for rj in range(len(max_mtx[0]))] for pi in range(len(max_mtx))]


def is_safe(free_vec: List[int], max_mtx, alloc_mtx):
    """Return (safe, safe_sequence, trace). Trace lists each pick with the work vector."""
    need_mtx = _need(max_mtx, alloc_mtx)
    proc_cnt, res_kinds = len(max_mtx), len(free_vec)
    work_vec, done_flags, safe_seq, pick_trace = list(free_vec), [False] * proc_cnt, [], []
    advanced = True
    while advanced:
        advanced = False
        for pi in range(proc_cnt):
            if not done_flags[pi] and all(need_mtx[pi][rj] <= work_vec[rj] for rj in range(res_kinds)):
                pick_trace.append({"process": f"P{pi}", "need": list(need_mtx[pi]), "work_before": list(work_vec)})
                for rj in range(res_kinds):
                    work_vec[rj] += alloc_mtx[pi][rj]
                done_flags[pi] = True
                safe_seq.append(f"P{pi}")
                advanced = True
    return all(done_flags), safe_seq, pick_trace


def check_state(spec: dict) -> dict:
    validate_banker(spec)
    is_ok, safe_seq, pick_trace = is_safe(spec["available"], spec["max"], spec["allocation"])
    logger.info("Banker safety check: safe=%s sequence=%s", is_ok, safe_seq)
    return {"safe": is_ok, "sequence": safe_seq, "trace": pick_trace,
            "need": _need(spec["max"], spec["allocation"])}


def request_resources(spec: dict, proc_idx: int, req_vec: List[int]) -> dict:
    """Banker's resource-request algorithm. Does not mutate `data`."""
    validate_banker(spec)
    proc_cnt, res_kinds = len(spec["max"]), len(spec["available"])
    if not isinstance(proc_idx, int) or not 0 <= proc_idx < proc_cnt:
        raise ValidationError(f"Process id must be between 0 and {proc_cnt - 1}.")
    if len(req_vec) != res_kinds or any((not isinstance(val_chk, int)) or val_chk < 0 for val_chk in req_vec):
        raise ValidationError(f"Request must be {res_kinds} non-negative integers.")
    need_mtx = _need(spec["max"], spec["allocation"])[proc_idx]
    if any(req_vec[rj] > need_mtx[rj] for rj in range(res_kinds)):
        logger.error("P%d request %s exceeds declared need %s", proc_idx, req_vec, need_mtx)
        return {"granted": False, "reason": "Request exceeds the process's maximum claim."}
    if any(req_vec[rj] > spec["available"][rj] for rj in range(res_kinds)):
        logger.warning("P%d request %s must wait: not enough available", proc_idx, req_vec)
        return {"granted": False, "reason": "Resources not available - process must wait."}
    avail_vec = [spec["available"][rj] - req_vec[rj] for rj in range(res_kinds)]
    alloc_mtx = [row_copy[:] for row_copy in spec["allocation"]]
    alloc_mtx[proc_idx] = [alloc_mtx[proc_idx][rj] + req_vec[rj] for rj in range(res_kinds)]
    is_ok, safe_seq, _ = is_safe(avail_vec, spec["max"], alloc_mtx)
    if not is_ok:
        logger.warning("P%d request %s denied: would leave system unsafe", proc_idx, req_vec)
        return {"granted": False, "reason": "Granting would leave the system in an UNSAFE state."}
    logger.info("P%d request %s granted; safe sequence %s", proc_idx, req_vec, safe_seq)
    return {"granted": True, "reason": "Safe - request granted.", "sequence": safe_seq,
            "new_available": avail_vec, "new_allocation": alloc_mtx}


def detect_deadlock(spec: dict) -> dict:
    """Deadlock detection (multiple instances). Returns deadlocked process list."""
    validate_detection(spec)
    alloc_mtx, req_mtx, work_vec = spec["allocation"], spec["request"], list(spec["available"])
    proc_cnt, res_kinds = len(alloc_mtx), len(work_vec)
    done_flags = [all(val_chk == 0 for val_chk in alloc_mtx[pi]) for pi in range(proc_cnt)]   # holds nothing -> can't be in a cycle
    finish_order, advanced = [], True
    while advanced:
        advanced = False
        for pi in range(proc_cnt):
            if not done_flags[pi] and all(req_mtx[pi][rj] <= work_vec[rj] for rj in range(res_kinds)):
                for rj in range(res_kinds):
                    work_vec[rj] += alloc_mtx[pi][rj]
                done_flags[pi] = True
                finish_order.append(f"P{pi}")
                advanced = True
    stuck = [f"P{pi}" for pi in range(proc_cnt) if not done_flags[pi]]
    logger.info("Deadlock detection: deadlocked=%s", stuck)
    return {"deadlocked": stuck, "has_deadlock": bool(stuck), "completion_order": finish_order}
