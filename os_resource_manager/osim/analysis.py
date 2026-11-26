"""Orchestrates all modules over the common datasets, writes traces / CSV /
charts / summary report. Used by the menu (option 6) and by `--demo`."""
import os
from typing import Dict

from . import bashbridge, deadlock, memory, reporting, scheduler, storage
from .errors import BashToolError
from .logger import get_logger
from .validators import (load_alloc_ops, load_json, load_processes, load_reference_string,
                         validate_disk)

logger = get_logger("analysis")
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUT_DIR = os.path.join(BASE_DIR, "outputs")

WORKLOAD_FILES = ["workload_textbook", "workload_mixed", "workload_convoy"]
PAGE_FILES = ["pages_textbook", "pages_belady", "pages_locality"]
DISK_FILES = ["disk_textbook", "disk_heavy"]


def detect_belady(page_seq, policy="FIFO", frame_limit=8):
    fault_cnt = [memory.simulate_pages(page_seq, slot_n, policy).faults for slot_n in range(1, frame_limit + 1)]
    return any(next_f > prev_f for prev_f, next_f in zip(fault_cnt, fault_cnt[1:])), fault_cnt


def run_scheduling(time_slice=4, out_dir=OUT_DIR) -> dict:
    per_set, trace_lines, tbl_rows, notes = {}, [], [], []
    for set_name in WORKLOAD_FILES:
        jobs = load_processes(os.path.join(DATA_DIR, set_name + ".csv"))
        outcomes = scheduler.compare_all(jobs, time_slice)
        per_set[set_name] = outcomes
        trace_lines.append(f"##### Dataset: {set_name} ({len(jobs)} processes) #####")
        for rr in outcomes.values():
            trace_lines.append(reporting.render_schedule(rr))
            stat = rr.summary
            tbl_rows.append([set_name, stat["algorithm"], stat["avg_waiting"], stat["avg_turnaround"], stat["avg_response"],
                             stat["cpu_utilization"], stat["throughput"], stat["context_switches"]])
        top_algs = min(outcomes.values(), key=lambda rr: rr.summary["avg_waiting"])
        fastest = min(outcomes.values(), key=lambda rr: rr.summary["avg_response"])
        notes.append(f"{set_name}: lowest average waiting = {top_algs.algorithm} ({top_algs.summary['avg_waiting']}); "
                   f"best response = {fastest.algorithm} ({fastest.summary['avg_response']}); "
                   f"FCFS waiting = {outcomes['FCFS'].summary['avg_waiting']}.")
    reporting.write_text(os.path.join(out_dir, "traces", "scheduling_trace.txt"), "\n\n".join(trace_lines))
    reporting.write_csv(os.path.join(out_dir, "results_scheduling.csv"),
                        ["dataset", "algorithm", "avg_waiting", "avg_turnaround", "avg_response",
                         "cpu_util_pct", "throughput", "context_switches"], tbl_rows)
    reporting.chart_scheduling(per_set, os.path.join(out_dir, "charts", "scheduling_comparison.png"))
    reporting.chart_gantt(per_set["workload_textbook"], "Gantt charts - textbook workload",
                          os.path.join(out_dir, "charts", "gantt_textbook.png"))
    reporting.chart_gantt(per_set["workload_mixed"], "Gantt charts - mixed workload (note idle gap)",
                          os.path.join(out_dir, "charts", "gantt_mixed.png"))
    return {"results": per_set, "observations": notes}


def run_memory(out_dir=OUT_DIR) -> dict:
    trace_lines, tbl_rows, notes = [], [], []
    for set_name in PAGE_FILES:
        page_seq = load_reference_string(os.path.join(DATA_DIR, set_name + ".txt"))
        slot_count = 3
        trace_lines.append(f"##### Dataset: {set_name} ({len(page_seq)} references) #####")
        outcomes = {}
        for alg in memory.PAGE_ALGOS:
            rr = memory.simulate_pages(page_seq, slot_count, alg)
            outcomes[alg] = rr
            trace_lines.append(reporting.render_pages(rr))
            tbl_rows.append([set_name, alg, slot_count, rr.faults, rr.hits, round(rr.hit_ratio, 4)])
        min_faults = min(rr.faults for rr in outcomes.values())
        top_algs = [alg for alg, rr in outcomes.items() if rr.faults == min_faults]
        notes.append(f"{set_name} @3 frames: " + ", ".join(f"{alg}={rr.faults}" for alg, rr in outcomes.items()) +
                   f"; fewest faults = {' / '.join(top_algs)}.")
        sweep_data = memory.sweep_frames(page_seq, 8)
        reporting.chart_page_faults(sweep_data, f"Page faults vs frames - {set_name}",
                                    os.path.join(out_dir, "charts", f"page_faults_{set_name}.png"))
    belady_seq = load_reference_string(os.path.join(DATA_DIR, "pages_belady.txt"))
    has_anomaly, fault_cnt = detect_belady(belady_seq, "FIFO", 7)
    reporting.chart_belady(fault_cnt, os.path.join(out_dir, "charts", "belady_anomaly.png"))
    notes.append(f"Belady's anomaly detected under FIFO = {has_anomaly}; faults for 1..7 frames = {fault_cnt}.")

    mem_size, op_list = load_alloc_ops(os.path.join(DATA_DIR, "alloc_ops.txt"))
    alloc_runs = {stat: memory.run_allocation(mem_size, op_list, stat) for stat in memory.Allocator.STRATEGIES}
    trace_lines.append("##### Contiguous allocation (data/alloc_ops.txt) #####")
    for stat in alloc_runs.values():
        trace_lines.append(reporting.render_allocation(stat))
    for key_name, stat in alloc_runs.items():
        tbl_rows.append(["alloc_ops", f"{key_name}-fit", mem_size, len(stat["failed"]), stat["holes"],
                         stat["external_fragmentation_pct"]])
    notes.append("Allocation: " + "; ".join(
        f"{key_name}-fit failed={len(stat['failed'])} frag={stat['external_fragmentation_pct']}%" for key_name, stat in alloc_runs.items()))
    reporting.chart_allocation(alloc_runs, os.path.join(out_dir, "charts", "allocation_strategies.png"))
    reporting.write_text(os.path.join(out_dir, "traces", "memory_trace.txt"), "\n\n".join(trace_lines))
    reporting.write_csv(os.path.join(out_dir, "results_memory.csv"),
                        ["dataset", "algorithm", "frames_or_total", "faults_or_failed", "hits_or_holes",
                         "hit_ratio_or_frag_pct"], tbl_rows)
    return {"alloc": alloc_runs, "belady": (has_anomaly, fault_cnt), "observations": notes}


def run_deadlock(out_dir=OUT_DIR) -> dict:
    trace_lines, notes = [], []
    spec = load_json(os.path.join(DATA_DIR, "banker_safe.json"))
    safety_state = deadlock.check_state(spec)
    trace_lines.append("== Banker's safety check: banker_safe.json ==")
    trace_lines.append(reporting.table(["Step", "Process", "Need", "Work before"],
                                [[idx + 1, entry["process"], entry["need"], entry["work_before"]]
                                 for idx, entry in enumerate(safety_state["trace"])]))
    trace_lines.append(f"Safe = {safety_state['safe']}   Safe sequence = {' -> '.join(safety_state['sequence'])}")
    trace_lines.append("Requests are processed in order; a granted request changes the system state.")
    for req_item in spec["requests"]:
        step_res = deadlock.request_resources(spec, req_item["pid"], req_item["request"])
        row_text = f"P{req_item['pid']} requests {req_item['request']}: {'GRANTED' if step_res['granted'] else 'DENIED'} - {step_res['reason']}"
        if step_res["granted"]:
            spec = dict(spec, available=step_res["new_available"], allocation=step_res["new_allocation"])
            row_text += f" (safe sequence: {' -> '.join(step_res['sequence'])})"
        trace_lines.append(row_text)
        notes.append(row_text)
    unsafe_state = deadlock.check_state(load_json(os.path.join(DATA_DIR, "banker_unsafe.json")))
    trace_lines.append(f"\n== banker_unsafe.json ==\nSafe = {unsafe_state['safe']}")
    notes.append(f"banker_unsafe.json safe = {unsafe_state['safe']}")
    for set_name in ("deadlock_none", "deadlock_present"):
        cfg = deadlock.detect_deadlock(load_json(os.path.join(DATA_DIR, set_name + ".json")))
        summary_msg = (f"Detection {set_name}: deadlocked = {cfg['deadlocked'] or 'none'}; "
               f"completion order = {' -> '.join(cfg['completion_order']) or 'n/a'}")
        trace_lines.append(summary_msg)
        notes.append(summary_msg)
    reporting.write_text(os.path.join(out_dir, "traces", "deadlock_trace.txt"), "\n".join(trace_lines))
    return {"state": safety_state, "observations": notes}


def run_storage(out_dir=OUT_DIR) -> dict:
    per_set, trace_lines, tbl_rows, notes = {}, [], [], []
    for set_name in DISK_FILES:
        cfg = validate_disk(load_json(os.path.join(DATA_DIR, set_name + ".json")))
        step_res = storage.compare_all(cfg["head"], cfg["requests"], cfg["cylinders"], cfg.get("direction", "up"))
        per_set[set_name] = step_res
        trace_lines.append(f"##### Dataset: {set_name} (head={cfg['head']}, cylinders={cfg['cylinders']}, "
                    f"direction={cfg.get('direction', 'up')}) #####")
        for rr in step_res.values():
            trace_lines.append(reporting.render_disk(rr, cfg["head"]))
            tbl_rows.append([set_name, rr.algorithm, rr.movement, rr.avg_seek])
        min_faults = min(rr.movement for rr in step_res.values())
        top_algs = [alg for alg, rr in step_res.items() if rr.movement == min_faults]
        notes.append(f"{set_name}: " + ", ".join(f"{alg}={rr.movement}" for alg, rr in step_res.items()) +
                   f"; lowest movement = {' / '.join(top_algs)}.")
    reporting.write_text(os.path.join(out_dir, "traces", "storage_trace.txt"), "\n\n".join(trace_lines))
    reporting.write_csv(os.path.join(out_dir, "results_storage.csv"),
                        ["dataset", "algorithm", "total_movement", "avg_seek"], tbl_rows)
    reporting.chart_disk(per_set, os.path.join(out_dir, "charts", "disk_head_movement.png"))
    return {"results": per_set, "observations": notes}


def host_context() -> Dict[str, str]:
    try:
        snapshot_info = bashbridge.system_snapshot()
    except BashToolError as err:
        logger.warning("System snapshot unavailable: %s", err)
        snapshot_info = {"note": f"unavailable ({err})"}
    try:
        log_info = bashbridge.log_summary()
    except BashToolError as err:
        log_info = {"note": f"unavailable ({err})"}
    return {"snapshot": snapshot_info, "logs": log_info}


def run_everything(time_slice=4, out_dir=OUT_DIR) -> dict:
    logger.info("Full analysis started (quantum=%s)", time_slice)
    sched_out, mem_out = run_scheduling(time_slice, out_dir), run_memory(out_dir)
    dead_out, disk_out = run_deadlock(out_dir), run_storage(out_dir)
    host_info = host_context()
    summary_lines = ["OS Resource Manager - summary of observations", "=" * 48, "", "[CPU scheduling]"]
    summary_lines += sched_out["observations"] + ["", "[Memory]"] + mem_out["observations"]
    summary_lines += ["", "[Deadlock]"] + dead_out["observations"] + ["", "[Storage]"] + disk_out["observations"]
    summary_lines += ["", "[Host snapshot collected by Bash (sysinfo.sh)]"]
    summary_lines += [f"{key_name} = {val_name}" for key_name, val_name in host_info["snapshot"].items()]
    summary_lines += ["", "[Activity-log summary computed by Bash (log_summary.sh)]"]
    summary_lines += [f"{key_name} = {val_name}" for key_name, val_name in host_info["logs"].items()]
    reporting.write_text(os.path.join(out_dir, "traces", "summary_observations.txt"), "\n".join(summary_lines))
    logger.info("Full analysis finished")
    return {"scheduling": sched_out, "memory": mem_out, "deadlock": dead_out, "storage": disk_out, "context": host_info,
            "summary_text": "\n".join(summary_lines)}
