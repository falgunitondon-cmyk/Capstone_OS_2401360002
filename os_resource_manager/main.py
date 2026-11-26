#!/usr/bin/env python3
"""OS Resource Manager Simulator - interactive menu and demo runner.

Usage:
    python3 main.py          interactive menu
    python3 main.py --demo   run every module on the bundled datasets (no input needed)
"""
import argparse
import os
import sys

from osim import (analysis, bashbridge, deadlock, memory, reporting, scheduler, storage)
from osim.errors import OSSimError
from osim.logger import get_logger
from osim.validators import (load_alloc_ops, load_json, load_processes, load_reference_string,
                             parse_int, parse_reference_string, validate_banker, validate_disk,
                             validate_frames, validate_quantum)

logger = get_logger("main")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

# ------------------------------------------------------------------ menu screen
MENU_ITEMS = [
    ("1", "CPU Scheduling",     "FCFS  SJF  SRTF  Priority  RR"),
    ("2", "Page Replacement",   "FIFO  LRU  OPT  Clock"),
    ("3", "Memory Allocation",  "First / Best / Worst fit"),
    ("4", "Deadlock Handling",  "Banker's algorithm + detection"),
    ("5", "Disk Scheduling",    "FCFS SSTF SCAN C-SCAN LOOK C-LOOK"),
    ("6", "Full Analysis",      "tables, charts, CSV, traces"),
    ("7", "Bash Tools",         "snapshot / log summary / workload"),
    ("0", "Exit",               ""),
]


def build_menu(width=66):
    """Build the boxed main-menu screen (plain ASCII so it works in any terminal)."""
    inner = width - 4
    border = "+" + "-" * (width - 2) + "+"

    def row(text=""):
        return "| " + text.ljust(inner) + " |"

    def center(text):
        return "| " + text.center(inner) + " |"

    lines = ["", border,
             center("OS  RESOURCE  MANAGER  SIMULATOR"),
             center("Python + Bash  |  Operating Systems Lab"),
             border,
             row(),
             row("  SELECT A MODULE"),
             row("  " + "-" * 15),
             row()]
    for key, title, detail in MENU_ITEMS:
        lines.append(row(f"  [{key}]  {title:<19}{detail}"))
    lines += [row(), border, ""]
    return "\n".join(lines)


MENU_TEXT = build_menu()


def ask(question, fallback=None):
    content = input(f"{question}" + (f" [{fallback}]" if fallback is not None else "") + ": ").strip()
    return content if content else (fallback if fallback is not None else "")


def pick_file(question, fallback_name):
    file_path = ask(question, os.path.join("data", fallback_name))
    return file_path if os.path.isabs(file_path) else os.path.join(BASE_DIR, file_path)


# ------------------------------------------------------------------ menus
def menu_scheduling():
    jobs = load_processes(pick_file("Workload CSV", "workload_textbook.csv"))
    selection = ask("Algorithm (FCFS/SJF/SRTF/PRIORITY/RR/ALL)", "ALL").upper()
    time_slice = validate_quantum(ask("Time quantum (for RR)", 4))
    algo_list = scheduler.ALGORITHMS if selection == "ALL" else [selection]
    for entry in algo_list:
        print("\n" + reporting.render_schedule(scheduler.run(jobs, entry, time_slice)))


def menu_paging():
    source = ask("Reference string (numbers) or 'file'", "file")
    page_seq = (load_reference_string(pick_file("Reference file", "pages_textbook.txt"))
            if source.lower() == "file" else parse_reference_string(source))
    slots = validate_frames(ask("Number of frames", 3))
    policy = ask("Algorithm (FIFO/LRU/OPT/CLOCK/ALL)", "ALL").upper()
    for alg in (memory.PAGE_ALGOS if policy == "ALL" else [policy]):
        print("\n" + reporting.render_pages(memory.simulate_pages(page_seq, slots, alg)))


def menu_allocation():
    capacity, op_list = load_alloc_ops(pick_file("Allocation ops file", "alloc_ops.txt"))
    fit_pick = ask("Strategy (first/best/worst/all)", "all").lower()
    for fit_kind in (memory.Allocator.STRATEGIES if fit_pick == "all" else [fit_pick]):
        print("\n" + reporting.render_allocation(memory.run_allocation(capacity, op_list, fit_kind)))


def menu_deadlock():
    sub_mode = ask("1) Banker safety + requests  2) Deadlock detection", "1")
    if sub_mode == "2":
        info = deadlock.detect_deadlock(load_json(pick_file("Detection JSON", "deadlock_present.json")))
        print("Deadlocked processes:", info["deadlocked"] or "none")
        print("Completion order:", " -> ".join(info["completion_order"]) or "n/a")
        return
    spec = validate_banker(load_json(pick_file("Banker JSON", "banker_safe.json")))
    safety = deadlock.check_state(spec)
    print(f"Safe state: {safety['safe']}   Sequence: {' -> '.join(safety['sequence']) or 'none'}")
    if ask("Make a custom request? (y/n)", "n").lower() == "y":
        proc_no = parse_int(ask("Process number"), "Process number")
        req_vec = [parse_int(num_val, "request value", lo_bound=0) for num_val in ask("Request vector, e.g. 1 0 2").split()]
        outcome = deadlock.request_resources(spec, proc_no, req_vec)
        print(("GRANTED: " if outcome["granted"] else "DENIED: ") + outcome["reason"])
    else:
        for req_item in spec.get("requests", []):
            outcome = deadlock.request_resources(spec, req_item["pid"], req_item["request"])
            print(f"P{req_item['pid']} {req_item['request']}: {'GRANTED' if outcome['granted'] else 'DENIED'} - {outcome['reason']}")


def menu_disk():
    info = validate_disk(load_json(pick_file("Disk JSON", "disk_textbook.json")))
    policy = ask("Algorithm (FCFS/SSTF/SCAN/C-SCAN/LOOK/C-LOOK/ALL)", "ALL").upper()
    for alg in (storage.DISK_ALGOS if policy == "ALL" else [policy]):
        disk_out = storage.run(alg, info["head"], info["requests"], info["cylinders"], info.get("direction", "up"))
        print("\n" + reporting.render_disk(disk_out, info["head"]))


def menu_full():
    time_slice = validate_quantum(ask("Round-robin quantum", 4))
    run_result = analysis.run_everything(time_slice)
    print(run_result["summary_text"])
    print("\nCharts  -> outputs/charts/\nTraces  -> outputs/traces/\nCSV     -> outputs/results_*.csv")


def menu_bash():
    pick = ask("1) System snapshot  2) Log summary  3) Generate workload", "1")
    if pick == "1":
        for key_name, val_name in bashbridge.system_snapshot().items():
            print(f"{key_name:20s} {val_name}")
    elif pick == "2":
        for key_name, val_name in bashbridge.log_summary().items():
            print(f"{key_name:20s} {val_name}")
    elif pick == "3":
        entry = parse_int(ask("Number of processes", 8), "Number of processes", 1, 500)
        rng_seed = parse_int(ask("Seed", 42), "Seed", 0)
        out_dir = bashbridge.generate_workload(entry, rng_seed, os.path.join(DATA_DIR, "workload_generated.csv"))
        print("Generated:", out_dir)
        print(reporting.render_schedule(scheduler.run(load_processes(out_dir), "SRTF")))
    else:
        print("Invalid choice.")


HANDLERS = {"1": menu_scheduling, "2": menu_paging, "3": menu_allocation, "4": menu_deadlock,
           "5": menu_disk, "6": menu_full, "7": menu_bash}


def interactive():
    logger.info("Interactive session started")
    while True:
        print(MENU_TEXT)
        try:
            selection = ask("Enter your choice").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed - exiting.")
            break
        if selection == "0":
            print("Goodbye.")
            break
        handler = HANDLERS.get(selection)
        if handler is None:
            print(f"Invalid option {selection!r}. Please enter 0-7.")
            logger.warning("Invalid menu option %r", selection)
            continue
        try:
            handler()
            logger.info("Menu option %s completed", selection)
        except OSSimError as err:                  # expected, user-fixable errors
            print(f"\n[ERROR] {err}")
            logger.error("Menu option %s: %s", selection, err)
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.")
            break
        except Exception as err:                   # unexpected: log, keep the app alive
            print(f"\n[UNEXPECTED ERROR] {type(err).__name__}: {err}")
            logger.exception("Unexpected failure in option %s", selection)
    logger.info("Interactive session ended")


def main(cli_argv=None):
    parser = argparse.ArgumentParser(description="OS Resource Manager Simulator")
    parser.add_argument("--demo", action="store_true", help="run all modules on bundled datasets")
    parser.add_argument("--quantum", type=int, default=4, help="round-robin quantum for --demo")
    opts = parser.parse_args(cli_argv)
    if opts.demo:
        try:
            print(analysis.run_everything(validate_quantum(opts.quantum))["summary_text"])
            return 0
        except OSSimError as err:
            print(f"[ERROR] {err}", file=sys.stderr)
            return 1
    interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())