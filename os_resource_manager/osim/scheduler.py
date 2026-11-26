"""Module 1 - CPU / process scheduling.

Algorithms: FCFS, SJF (non-preemptive), SRTF (preemptive SJF),
Priority (non-preemptive, lower number = higher priority), Round Robin.
"""
from collections import deque
from typing import Callable, Dict, List

from .errors import SimulationError
from .logger import get_logger
from .models import Process, ScheduleResult
from .validators import validate_processes, validate_quantum

logger = get_logger("scheduler")

ALGORITHMS = ["FCFS", "SJF", "SRTF", "PRIORITY", "RR"]


def _add(timeline, proc_id, t_begin, t_end):
    """Append a Gantt slice, merging with the previous one if contiguous."""
    if t_end <= t_begin:
        return
    if timeline and timeline[-1][0] == proc_id and timeline[-1][2] == t_begin:
        timeline[-1] = (proc_id, timeline[-1][1], t_end)
    else:
        timeline.append((proc_id, t_begin, t_end))


def _non_preemptive(jobs: List[Process], sort_key: Callable[[Process], tuple]):
    pending, clock, timeline = list(jobs), min(proc.arrival for proc in jobs), []
    while pending:
        ready_list = [proc for proc in pending if proc.arrival <= clock]
        if not ready_list:
            next_arr = min(proc.arrival for proc in pending)
            _add(timeline, None, clock, next_arr)
            clock = next_arr
            continue
        proc = min(ready_list, key=sort_key)
        _add(timeline, proc.pid, clock, clock + proc.burst)
        clock += proc.burst
        pending.remove(proc)
    return timeline


def _srtf(jobs: List[Process]):
    left_over = {proc.pid: proc.burst for proc in jobs}
    clock, timeline = min(proc.arrival for proc in jobs), []
    while any(rem_t > 0 for rem_t in left_over.values()):
        ready_list = [proc for proc in jobs if proc.arrival <= clock and left_over[proc.pid] > 0]
        if not ready_list:
            next_arr = min(proc.arrival for proc in jobs if left_over[proc.pid] > 0)
            _add(timeline, None, clock, next_arr)
            clock = next_arr
            continue
        proc = min(ready_list, key=lambda cand: (left_over[cand.pid], cand.arrival, cand.pid))
        upcoming = [other.arrival for other in jobs if other.arrival > clock and left_over[other.pid] > 0]
        slice_len = left_over[proc.pid] if not upcoming else min(left_over[proc.pid], min(upcoming) - clock)
        _add(timeline, proc.pid, clock, clock + slice_len)
        clock += slice_len
        left_over[proc.pid] -= slice_len
    return timeline


def _round_robin(jobs: List[Process], time_slice: int):
    visit_order = sorted(jobs, key=lambda proc: (proc.arrival, proc.pid))
    left_over = {proc.pid: proc.burst for proc in visit_order}
    ready_q, timeline, arr_idx, clock = deque(), [], 0, visit_order[0].arrival

    def admit(limit):
        nonlocal arr_idx
        while arr_idx < len(visit_order) and visit_order[arr_idx].arrival <= limit:
            ready_q.append(visit_order[arr_idx].pid)
            arr_idx += 1

    admit(clock)
    while ready_q or arr_idx < len(visit_order):
        if not ready_q:
            next_arr = visit_order[arr_idx].arrival
            _add(timeline, None, clock, next_arr)
            clock = next_arr
            admit(clock)
            continue
        proc_id = ready_q.popleft()
        slice_len = min(time_slice, left_over[proc_id])
        _add(timeline, proc_id, clock, clock + slice_len)
        clock += slice_len
        left_over[proc_id] -= slice_len
        admit(clock)                      # arrivals during the slice enter first
        if left_over[proc_id] > 0:
            ready_q.append(proc_id)
    return timeline


def _metrics(label_name: str, jobs: List[Process], timeline) -> ScheduleResult:
    first_start, finish_at = {}, {}
    for proc_id, seg_s, seg_e in timeline:
        if proc_id is None:
            continue
        first_start.setdefault(proc_id, seg_s)
        finish_at[proc_id] = seg_e
    row_list = []
    for proc in sorted(jobs, key=lambda cand: cand.pid):
        if proc.pid not in finish_at:
            raise SimulationError(f"Process {proc.pid} never completed (internal error).")
        turn_t = finish_at[proc.pid] - proc.arrival
        row_list.append({"pid": proc.pid, "arrival": proc.arrival, "burst": proc.burst,
                     "priority": proc.priority, "start": first_start[proc.pid],
                     "completion": finish_at[proc.pid], "turnaround": turn_t,
                     "waiting": turn_t - proc.burst, "response": first_start[proc.pid] - proc.arrival})
    job_cnt = len(row_list)
    busy_time = sum(seg_e - seg_s for proc_id, seg_s, seg_e in timeline if proc_id is not None)
    total_span = max(finish_at.values()) - min(proc.arrival for proc in jobs)
    run_seq = [timeline_res[0] for timeline_res in timeline if timeline_res[0] is not None]
    switch_cnt = sum(1 for prev_p, next_p in zip(run_seq, run_seq[1:]) if prev_p != next_p)
    agg = {
        "algorithm": label_name,
        "avg_waiting": round(sum(row["waiting"] for row in row_list) / job_cnt, 2),
        "avg_turnaround": round(sum(row["turnaround"] for row in row_list) / job_cnt, 2),
        "avg_response": round(sum(row["response"] for row in row_list) / job_cnt, 2),
        "cpu_utilization": round(100.0 * busy_time / total_span, 2) if total_span else 100.0,
        "throughput": round(job_cnt / total_span, 4) if total_span else float(job_cnt),
        "context_switches": switch_cnt,
        "makespan": total_span,
    }
    return ScheduleResult(label_name, timeline, row_list, agg)


def run(jobs: List[Process], policy_name: str, time_slice: int = 4) -> ScheduleResult:
    validate_processes(jobs)
    policy = policy_name.upper()
    if policy not in ALGORITHMS:
        raise SimulationError(f"Unknown scheduling algorithm {policy_name!r}. Choose from {ALGORITHMS}.")
    if policy == "FCFS":
        timeline_res, label_name = _non_preemptive(jobs, lambda proc: (proc.arrival, proc.pid)), "FCFS"
    elif policy == "SJF":
        timeline_res, label_name = _non_preemptive(jobs, lambda proc: (proc.burst, proc.arrival, proc.pid)), "SJF"
    elif policy == "PRIORITY":
        timeline_res, label_name = _non_preemptive(jobs, lambda proc: (proc.priority, proc.arrival, proc.pid)), "Priority"
    elif policy == "SRTF":
        timeline_res, label_name = _srtf(jobs), "SRTF"
    else:
        slice_val = validate_quantum(time_slice)
        timeline_res, label_name = _round_robin(jobs, slice_val), f"RR(q={slice_val})"
    sched_res = _metrics(label_name, jobs, timeline_res)
    logger.info("%s on %d processes: avg_wait=%.2f avg_tat=%.2f util=%.1f%%", label_name, len(jobs),
             sched_res.summary["avg_waiting"], sched_res.summary["avg_turnaround"],
             sched_res.summary["cpu_utilization"])
    return sched_res


def compare_all(jobs: List[Process], time_slice: int = 4) -> Dict[str, ScheduleResult]:
    return {alg_name: run(jobs, alg_name, time_slice) for alg_name in ALGORITHMS}
