#!/usr/bin/env bash
# Prints a host snapshot as key=value lines. Parsed by osim/bashbridge.py.
# Uses only /proc and POSIX tools; degrades gracefully if something is missing.
set -u

cpu_count=$(nproc 2>/dev/null || grep -c '^processor' /proc/cpuinfo 2>/dev/null || echo 0)
ram_total_kb=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
ram_free_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
pg_size=$(getconf PAGESIZE 2>/dev/null || echo 4096)
load_avg1=$(awk '{print $1}' /proc/loadavg 2>/dev/null || echo 0)
proc_total=$(ps -e --no-headers 2>/dev/null | wc -l | tr -d ' ')
df_line=$(df -Pk . 2>/dev/null | awk 'NR==2 {print $2" "$3" "$5}')
fs_total_kb=$(echo "${df_line:-0 0 0%}" | awk '{print $1}')
fs_used_kb=$(echo "${df_line:-0 0 0%}" | awk '{print $2}')
fs_use_pct=$(echo "${df_line:-0 0 0%}" | awk '{gsub("%","",$3); print $3}')
kernel_name=$(uname -sr 2>/dev/null || echo unknown)

echo "cpus=${cpu_count}"
echo "mem_total_kb=${ram_total_kb}"
echo "mem_available_kb=${ram_free_kb}"
echo "page_size_bytes=${pg_size}"
echo "load_1min=${load_avg1}"
echo "running_processes=${proc_total}"
echo "disk_total_kb=${fs_total_kb}"
echo "disk_used_kb=${fs_used_kb}"
echo "disk_use_pct=${fs_use_pct}"
echo "kernel=${kernel_name}"
