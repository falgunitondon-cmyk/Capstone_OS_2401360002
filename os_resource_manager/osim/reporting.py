"""Module 5 - Reporting: text tables, Gantt strips, CSV export and charts."""
import csv
import os
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")                      # headless: never needs a display
import matplotlib.pyplot as plt            # noqa: E402

from .logger import get_logger

logger = get_logger("reporting")
COLOR_SET = ["#2563eb", "#16a34a", "#dc2626", "#d97706", "#7c3aed", "#0891b2"]


# ---------------------------------------------------------------- text output
def table(col_heads: List[str], row_list: List[list], heading: str = "") -> str:
    cell_txt = [[str(cell) for cell in rec] for rec in row_list]
    col_w = [max(len(str(h_val)), *(len(rec[idx]) for rec in cell_txt)) if cell_txt else len(str(h_val))
              for idx, h_val in enumerate(col_heads)]
    sep_line = "+" + "+".join("-" * (col_wd + 2) for col_wd in col_w) + "+"
    fmt_row = lambda rec: "| " + " | ".join(str(cell).ljust(col_wd) for cell, col_wd in zip(rec, col_w)) + " |"
    lines_out = ([heading] if heading else []) + [sep_line, fmt_row(col_heads), sep_line] + [fmt_row(rec) for rec in cell_txt] + [sep_line]
    return "\n".join(lines_out)


def gantt_text(timeline) -> str:
    top_strip, mark_list = "|", [(0, str(timeline[0][1]))]
    for proc_id, s_t, t_stop in timeline:
        slice_label = proc_id if proc_id else "idle"
        slot_w = max(len(slice_label) + 2, len(str(t_stop)) + 1)
        top_strip += slice_label.center(slot_w) + "|"
        mark_list.append((len(top_strip) - 1, str(t_stop)))
    axis_chars = [" "] * (len(top_strip) + 6)
    for mark_pos, content in mark_list:
        for k_idx, char in enumerate(content):
            axis_chars[mark_pos + k_idx] = char
    return top_strip + "\n" + "".join(axis_chars).rstrip()


def render_schedule(sched_res) -> str:
    row_list = [[rec["pid"], rec["arrival"], rec["burst"], rec["priority"], rec["start"], rec["completion"],
             rec["waiting"], rec["turnaround"], rec["response"]] for rec in sched_res.rows]
    sm = sched_res.summary
    blocks = [table(["PID", "Arr", "Burst", "Prio", "Start", "Done", "Wait", "TAT", "Resp"], row_list,
                   f"== {sched_res.algorithm} =="),
             "Gantt: " + gantt_text(sched_res.gantt).replace("\n", "\n       "),
             f"Avg waiting={sm['avg_waiting']}  Avg turnaround={sm['avg_turnaround']}  "
             f"Avg response={sm['avg_response']}  CPU util={sm['cpu_utilization']}%  "
             f"Throughput={sm['throughput']}/unit  Context switches={sm['context_switches']}"]
    return "\n".join(blocks)


def render_pages(page_res, with_steps: bool = True) -> str:
    lines_out = [f"== Page replacement: {page_res.algorithm}, {page_res.frames} frames =="]
    if with_steps:
        row_list = [[step["ref"], " ".join(map(str, step["frames"])) or "-", "FAULT" if step["fault"] else "hit",
                 "" if step["evicted"] is None else step["evicted"]] for step in page_res.steps]
        lines_out.append(table(["Ref", "Frames", "Result", "Evicted"], row_list))
    lines_out.append(f"Faults={page_res.faults}  Hits={page_res.hits}  Hit ratio={page_res.hit_ratio:.2%}")
    return "\n".join(lines_out)


def render_allocation(alloc_stats: dict) -> str:
    return (f"== {alloc_stats['strategy']}-fit ==\n"
            f"Used={alloc_stats['used']}  Free={alloc_stats['free']}  Utilization={alloc_stats['utilization_pct']}%  "
            f"Holes={alloc_stats['holes']}  Largest hole={alloc_stats['largest_hole']}  "
            f"External fragmentation={alloc_stats['external_fragmentation_pct']}%\n"
            f"Failed allocations: {', '.join(alloc_stats['failed']) or 'none'}\n"
            f"Layout (start,size,name): {alloc_stats['layout']}\n"
            f"Free holes (start,size): {alloc_stats['holes_list']}")


def render_disk(disk_res, head_pos) -> str:
    file_path = " -> ".join(map(str, [head_pos] + disk_res.order))
    return f"== {disk_res.algorithm} ==\nPath: {file_path}\nTotal head movement={disk_res.movement}  Avg seek per request={disk_res.avg_seek}"


# ------------------------------------------------------------------- exports
def write_csv(file_path: str, col_heads: List[str], row_list: List[list]) -> None:
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        col_wd = csv.writer(handle)
        col_wd.writerow(col_heads)
        col_wd.writerows(row_list)
    logger.info("Wrote %s", file_path)


def write_text(file_path: str, content: str) -> None:
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as handle:
        handle.write(content if content.endswith("\n") else content + "\n")
    logger.info("Wrote %s", file_path)


# -------------------------------------------------------------------- charts
def _save(figure, file_path):
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    figure.tight_layout()
    figure.savefig(file_path, dpi=130)
    plt.close(figure)
    logger.info("Chart saved %s", file_path)
    return file_path


def chart_scheduling(per_dataset: Dict[str, dict], file_path: str):
    """by_dataset: {dataset: {algo_key: ScheduleResult}} -> grouped bars per dataset."""
    ds_count = len(per_dataset)
    figure, axis_list = plt.subplots(1, ds_count, figsize=(5.6 * ds_count, 4.4), squeeze=False)
    for axis, (ds_name, outcomes) in zip(axis_list[0], per_dataset.items()):
        alg_labels = [rec.algorithm for rec in outcomes.values()]
        x_vals = range(len(alg_labels))
        for k_idx, (metric_key, slice_label) in enumerate([("avg_waiting", "Waiting"), ("avg_turnaround", "Turnaround"),
                                             ("avg_response", "Response")]):
            axis.bar([idx + (k_idx - 1) * 0.27 for idx in x_vals], [rec.summary[metric_key] for rec in outcomes.values()],
                   0.27, label=slice_label, color=COLOR_SET[k_idx])
        axis.set_xticks(list(x_vals))
        axis.set_xticklabels(alg_labels, rotation=20, fontsize=8)
        axis.set_title(ds_name, fontsize=10)
        axis.set_ylabel("Time units")
        axis.grid(axis="y", alpha=0.3)
        axis.legend(fontsize=8)
    figure.suptitle("CPU scheduling - average waiting / turnaround / response time", fontweight="bold")
    return _save(figure, file_path)


def chart_gantt(outcomes: dict, heading: str, file_path: str):
    figure, axis_list = plt.subplots(len(outcomes), 1, figsize=(10, 1.25 * len(outcomes) + 1), sharex=True)
    axis_list = axis_list if len(outcomes) > 1 else [axis_list]
    pid_list = sorted({slice_item[0] for rec in outcomes.values() for slice_item in rec.gantt if slice_item[0]})
    color_map = {p_val: COLOR_SET[idx % len(COLOR_SET)] for idx, p_val in enumerate(pid_list)}
    for axis, sched_res in zip(axis_list, outcomes.values()):
        for proc_id, s_t, t_stop in sched_res.gantt:
            axis.broken_barh([(s_t, t_stop - s_t)], (0, 1), facecolors="#e5e7eb" if proc_id is None else color_map[proc_id],
                           edgecolor="white")
            if proc_id:
                axis.text((s_t + t_stop) / 2, 0.5, proc_id, ha="center", va="center", color="white", fontsize=7)
        axis.set_yticks([])
        axis.set_ylabel(sched_res.algorithm, rotation=0, ha="right", va="center", fontsize=8)
    axis_list[-1].set_xlabel("Time")
    figure.suptitle(heading, fontweight="bold")
    return _save(figure, file_path)


def chart_page_faults(sweep_data: Dict[str, List[int]], heading: str, file_path: str):
    figure, axis = plt.subplots(figsize=(6.4, 4.2))
    for idx, (alg_key, fault_cnt) in enumerate(sweep_data.items()):
        axis.plot(range(1, len(fault_cnt) + 1), fault_cnt, marker="o", label=alg_key, color=COLOR_SET[idx])
    axis.set_xlabel("Number of frames")
    axis.set_ylabel("Page faults")
    axis.set_title(heading, fontweight="bold", fontsize=10)
    axis.grid(alpha=0.3)
    axis.legend()
    return _save(figure, file_path)


def chart_belady(fault_cnt: List[int], file_path: str):
    figure, axis = plt.subplots(figsize=(6.4, 4.2))
    x_vals = list(range(1, len(fault_cnt) + 1))
    axis.plot(x_vals, fault_cnt, marker="o", color=COLOR_SET[2])
    for idx in range(1, len(fault_cnt)):
        if fault_cnt[idx] > fault_cnt[idx - 1]:
            axis.annotate(f"anomaly: {fault_cnt[idx-1]}->{fault_cnt[idx]}", (x_vals[idx], fault_cnt[idx]),
                        textcoords="offset points", xytext=(10, 8), fontsize=8, color=COLOR_SET[2])
    axis.set_xlabel("Number of frames")
    axis.set_ylabel("FIFO page faults")
    axis.set_title("Belady's anomaly under FIFO", fontweight="bold", fontsize=10)
    axis.grid(alpha=0.3)
    return _save(figure, file_path)


def chart_disk(per_dataset: Dict[str, dict], file_path: str):
    ds_count = len(per_dataset)
    figure, axis_list = plt.subplots(1, ds_count, figsize=(5.6 * ds_count, 4.2), squeeze=False)
    for axis, (ds_name, outcomes) in zip(axis_list[0], per_dataset.items()):
        alg_list, val_list = list(outcomes), [rec.movement for rec in outcomes.values()]
        bar_set = axis.bar(alg_list, val_list, color=COLOR_SET[:len(alg_list)])
        for bar, val_item in zip(bar_set, val_list):
            axis.text(bar.get_x() + bar.get_width() / 2, val_item, str(val_item), ha="center", va="bottom", fontsize=8)
        axis.set_title(ds_name, fontsize=10)
        axis.set_ylabel("Total head movement (cylinders)")
        axis.tick_params(axis="x", labelsize=8)
        axis.grid(axis="y", alpha=0.3)
    figure.suptitle("Disk scheduling - total head movement", fontweight="bold")
    return _save(figure, file_path)


def chart_allocation(alloc_stats: Dict[str, dict], file_path: str):
    figure, (left_ax, right_ax) = plt.subplots(1, 2, figsize=(9, 4))
    name_list = [f"{k_idx}-fit" for k_idx in alloc_stats]
    left_ax.bar(name_list, [s_t["external_fragmentation_pct"] for s_t in alloc_stats.values()], color=COLOR_SET[:3])
    left_ax.set_title("External fragmentation (%)", fontsize=10)
    right_ax.bar(name_list, [len(s_t["failed"]) for s_t in alloc_stats.values()], color=COLOR_SET[:3])
    right_ax.set_title("Failed allocations", fontsize=10)
    right_ax.set_yticks(range(0, max(max(len(s_t["failed"]) for s_t in alloc_stats.values()), 1) + 2))
    for alg_key2 in (left_ax, right_ax):
        alg_key2.grid(axis="y", alpha=0.3)
    figure.suptitle("Contiguous allocation strategies", fontweight="bold")
    return _save(figure, file_path)
