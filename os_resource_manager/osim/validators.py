"""Input loading + validation. All file/user input passes through here so the
rest of the code can assume clean data. Raises ValidationError on bad input."""
import csv
import json
import os
from typing import List

from .errors import ValidationError
from .models import Process

PROC_LIMIT = 10_000


def _require_file(file_path: str) -> None:
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValidationError("File path must be a non-empty string.")
    if not os.path.isfile(file_path):
        raise ValidationError(f"File not found: {file_path}")


def parse_int(raw_value, field_name: str, lo_bound=None, hi_bound=None) -> int:
    try:
        parsed_num = int(str(raw_value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{field_name} must be an integer, got {raw_value!r}.")
    if lo_bound is not None and parsed_num < lo_bound:
        raise ValidationError(f"{field_name} must be >= {lo_bound}, got {parsed_num}.")
    if hi_bound is not None and parsed_num > hi_bound:
        raise ValidationError(f"{field_name} must be <= {hi_bound}, got {parsed_num}.")
    return parsed_num


# ---------------------------------------------------------------- scheduling
def validate_processes(jobs: List[Process]) -> List[Process]:
    if not jobs:
        raise ValidationError("Workload is empty: at least one process is required.")
    if len(jobs) > PROC_LIMIT:
        raise ValidationError(f"Too many processes (max {PROC_LIMIT}).")
    seen_ids = set()
    for proc in jobs:
        if proc.pid in seen_ids:
            raise ValidationError(f"Duplicate process id {proc.pid!r}.")
        seen_ids.add(proc.pid)
        if proc.arrival < 0:
            raise ValidationError(f"{proc.pid}: arrival time cannot be negative.")
        if proc.burst < 1:
            raise ValidationError(f"{proc.pid}: burst time must be >= 1.")
        if proc.priority < 0:
            raise ValidationError(f"{proc.pid}: priority cannot be negative.")
    return jobs


def load_processes(file_path: str) -> List[Process]:
    """CSV columns: pid,arrival,burst[,priority]. '#' lines are comments."""
    _require_file(file_path)
    jobs: List[Process] = []
    with open(file_path, newline="", encoding="utf-8") as handle:
        data_lines = [ln_txt for ln_txt in handle if ln_txt.strip() and not ln_txt.lstrip().startswith("#")]
    if not data_lines:
        raise ValidationError(f"{file_path} contains no data.")
    csv_reader = csv.DictReader(data_lines)
    req_cols = {"pid", "arrival", "burst"}
    if csv_reader.fieldnames is None or not req_cols.issubset({field_hdr.strip() for field_hdr in csv_reader.fieldnames}):
        raise ValidationError(f"{file_path}: header must contain {sorted(req_cols)} (priority optional).")
    for proc_cnt, rec in enumerate(csv_reader, start=2):
        rec = {k_val.strip(): (cell_v or "").strip() for k_val, cell_v in rec.items() if k_val}
        if not rec.get("pid"):
            raise ValidationError(f"{file_path} row {proc_cnt}: missing pid.")
        jobs.append(Process(
            pid=rec["pid"],
            arrival=parse_int(rec["arrival"], f"{rec['pid']} arrival"),
            burst=parse_int(rec["burst"], f"{rec['pid']} burst"),
            priority=parse_int(rec.get("priority") or 0, f"{rec['pid']} priority"),
        ))
    return validate_processes(jobs)


def validate_quantum(quant) -> int:
    return parse_int(quant, "Time quantum", lo_bound=1, hi_bound=1000)


# -------------------------------------------------------------------- memory
def parse_reference_string(content: str) -> List[int]:
    tok_list = content.replace(",", " ").split()
    if not tok_list:
        raise ValidationError("Reference string is empty.")
    return [parse_int(tok, "page number", lo_bound=0, hi_bound=10**6) for tok in tok_list]


def load_reference_string(file_path: str) -> List[int]:
    _require_file(file_path)
    with open(file_path, encoding="utf-8") as handle:
        joined = " ".join(ln_txt for ln_txt in handle if ln_txt.strip() and not ln_txt.lstrip().startswith("#"))
    return parse_reference_string(joined)


def validate_frames(slot_n) -> int:
    return parse_int(slot_n, "Number of frames", lo_bound=1, hi_bound=1024)


def load_alloc_ops(file_path: str):
    """Text format:  'memory <size>' then lines 'alloc <name> <size>' / 'free <name>'."""
    _require_file(file_path)
    mem_total, op_list = None, []
    with open(file_path, encoding="utf-8") as handle:
        for proc_cnt, row_text in enumerate(handle, start=1):
            row_text = row_text.strip()
            if not row_text or row_text.startswith("#"):
                continue
            fields = row_text.split()
            verb = fields[0].lower()
            if verb == "memory" and len(fields) == 2:
                mem_total = parse_int(fields[1], "memory size", lo_bound=1)
            elif verb == "alloc" and len(fields) == 3:
                op_list.append(("alloc", fields[1], parse_int(fields[2], f"{fields[1]} size", lo_bound=1)))
            elif verb == "free" and len(fields) == 2:
                op_list.append(("free", fields[1], 0))
            else:
                raise ValidationError(f"{file_path} line {proc_cnt}: cannot parse {row_text!r}.")
    if mem_total is None:
        raise ValidationError(f"{file_path}: missing 'memory <size>' line.")
    if not op_list:
        raise ValidationError(f"{file_path}: no alloc/free operations found.")
    return mem_total, op_list


# ----------------------------------------------------------------- deadlock
def _check_matrix(field_name, mtx, exp_rows=None, exp_cols=None):
    if not isinstance(mtx, list) or not mtx or not all(isinstance(mrow, list) and mrow for mrow in mtx):
        raise ValidationError(f"'{field_name}' must be a non-empty 2-D list.")
    row_w = len(mtx[0])
    for mrow in mtx:
        if len(mrow) != row_w:
            raise ValidationError(f"'{field_name}' rows have different lengths.")
        for cell_v in mrow:
            if not isinstance(cell_v, int) or isinstance(cell_v, bool) or cell_v < 0:
                raise ValidationError(f"'{field_name}' must contain non-negative integers.")
    if exp_rows is not None and len(mtx) != exp_rows:
        raise ValidationError(f"'{field_name}' must have {exp_rows} rows, found {len(mtx)}.")
    if exp_cols is not None and row_w != exp_cols:
        raise ValidationError(f"'{field_name}' must have {exp_cols} columns, found {row_w}.")


def validate_banker(spec: dict) -> dict:
    for req_key in ("available", "max", "allocation"):
        if req_key not in spec:
            raise ValidationError(f"Banker data missing '{req_key}'.")
    avail_list = spec["available"]
    if (not isinstance(avail_list, list) or not avail_list or
            any((not isinstance(cell_v, int)) or isinstance(cell_v, bool) or cell_v < 0 for cell_v in avail_list)):
        raise ValidationError("'available' must be a non-empty list of non-negative integers.")
    res_kinds = len(avail_list)
    _check_matrix("max", spec["max"], exp_cols=res_kinds)
    proc_cnt = len(spec["max"])
    _check_matrix("allocation", spec["allocation"], exp_rows=proc_cnt, exp_cols=res_kinds)
    for pi in range(proc_cnt):
        for rj in range(res_kinds):
            if spec["allocation"][pi][rj] > spec["max"][pi][rj]:
                raise ValidationError(f"P{pi}: allocation exceeds declared max for resource {rj}.")
    for req_item in spec.get("requests", []):
        if "pid" not in req_item or "request" not in req_item:
            raise ValidationError("Each request needs 'pid' and 'request'.")
    return spec


def validate_detection(spec: dict) -> dict:
    for req_key in ("available", "allocation", "request"):
        if req_key not in spec:
            raise ValidationError(f"Detection data missing '{req_key}'.")
    res_kinds = len(spec["available"])
    _check_matrix("allocation", spec["allocation"], exp_cols=res_kinds)
    _check_matrix("request", spec["request"], exp_rows=len(spec["allocation"]), exp_cols=res_kinds)
    return spec


def load_json(file_path: str) -> dict:
    _require_file(file_path)
    try:
        with open(file_path, encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError as err:
        raise ValidationError(f"{file_path} is not valid JSON: {err}")


def validate_disk(spec: dict) -> dict:
    for req_key in ("cylinders", "head", "requests"):
        if req_key not in spec:
            raise ValidationError(f"Disk data missing '{req_key}'.")
    cyl_n = parse_int(spec["cylinders"], "cylinders", lo_bound=2, hi_bound=10**7)
    parse_int(spec["head"], "head position", lo_bound=0, hi_bound=cyl_n - 1)
    req_queue = spec["requests"]
    if not isinstance(req_queue, list) or not req_queue:
        raise ValidationError("'requests' must be a non-empty list.")
    for row_item in req_queue:
        parse_int(row_item, "disk request", lo_bound=0, hi_bound=cyl_n - 1)
    if spec.get("direction", "up") not in ("up", "down"):
        raise ValidationError("'direction' must be 'up' or 'down'.")
    return spec
