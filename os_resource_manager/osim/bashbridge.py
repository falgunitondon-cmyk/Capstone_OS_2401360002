"""Python <-> Bash integration. Python calls the helper scripts in scripts/ with
subprocess, validates their output, and converts it into dictionaries."""
import os
import shutil
import subprocess
from typing import Dict

from .errors import BashToolError
from .logger import get_logger

logger = get_logger("bashbridge")
SCRIPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")


def run_script(script_name: str, script_args=(), limit_s: int = 15) -> str:
    if shutil.which("bash") is None:
        raise BashToolError("bash is not available on this system.")
    script_path = os.path.join(SCRIPTS_DIR, script_name)
    if not os.path.isfile(script_path):
        raise BashToolError(f"Helper script not found: {script_name}")
    try:
        done_proc = subprocess.run(["bash", script_path, *map(str, script_args)], capture_output=True,
                              text=True, timeout=limit_s)
    except subprocess.TimeoutExpired:
        logger.error("Bash script %s timed out", script_name)
        raise BashToolError(f"{script_name} timed out after {limit_s}s.")
    if done_proc.returncode != 0:
        fail_msg = (done_proc.stderr or done_proc.stdout).strip() or f"exit code {done_proc.returncode}"
        logger.error("Bash script %s failed: %s", script_name, fail_msg)
        raise BashToolError(f"{script_name} failed: {fail_msg}")
    logger.info("Bash script %s ok", script_name)
    return done_proc.stdout


def parse_kv(raw_text: str) -> Dict[str, str]:
    parsed = {}
    for kv_line in raw_text.splitlines():
        if "=" in kv_line:
            kv_key, _, kv_val = kv_line.partition("=")
            parsed[kv_key.strip()] = kv_val.strip()
    return parsed


def system_snapshot() -> Dict[str, str]:
    return parse_kv(run_script("sysinfo.sh"))


def log_summary(log_file: str = None) -> Dict[str, str]:
    return parse_kv(run_script("log_summary.sh", [log_file] if log_file else []))


def generate_workload(proc_total: int, rng_seed: int, target_file: str) -> str:
    run_script("generate_workload.sh", [proc_total, rng_seed, target_file])
    return target_file
