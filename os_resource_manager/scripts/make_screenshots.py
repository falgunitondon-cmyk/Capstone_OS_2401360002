#!/usr/bin/env python3
"""Render real program output into terminal-style PNG captures (outputs/screenshots)."""
import os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def shell(command, feed=None):
    proc = subprocess.run(command, shell=True, cwd=BASE_DIR, input=feed, capture_output=True, text=True, executable="/bin/bash")
    return (proc.stdout + proc.stderr).rstrip("\n")


def render(caption, body, img_path, line_cap=46):
    line_list = body.splitlines()
    if len(line_list) > line_cap:
        line_list = line_list[:line_cap] + [f"... ({len(body.splitlines()) - line_cap} more lines)"]
    fnt = ImageFont.truetype(MONO_FONT, 15)
    img_w = max(len(ln) for ln in line_list + [caption]) * 9 + 40
    img_h = len(line_list) * 20 + 80
    canvas = Image.new("RGB", (max(img_w, 700), img_h), "#0f172a")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, canvas.width, 32], fill="#1e293b")
    for idx, dot_col in enumerate(("#ef4444", "#f59e0b", "#22c55e")):
        draw.ellipse([12 + idx * 20, 10, 24 + idx * 20, 22], fill=dot_col)
    draw.text((90, 7), caption, font=fnt, fill="#94a3b8")
    ypos = 48
    for ln in line_list:
        txt_col = "#e2e8f0"
        if "FAULT" in ln or "DENIED" in ln or "[ERROR]" in ln: txt_col = "#fca5a5"
        elif "GRANTED" in ln or ln.startswith("OK") or " ok" in ln[-4:]: txt_col = "#86efac"
        elif ln.startswith("==") or ln.startswith("#####"): txt_col = "#93c5fd"
        draw.text((20, ypos), ln, font=fnt, fill=txt_col)
        ypos += 20
    canvas.save(img_path)
    print("saved", img_path)


SHOT_DIR = os.path.join(BASE_DIR, "outputs", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)
render("$ ./run.sh menu", shell("python3 main.py", "0\n"), f"{SHOT_DIR}/01_main_menu.png")
render("Menu > 1 CPU scheduling (SRTF, textbook workload)", shell("python3 main.py", "1\n\nSRTF\n4\n0\n").split("Select an option:")[1], f"{SHOT_DIR}/02_cpu_scheduling.png")
render("Menu > 2 Page replacement (LRU, 3 frames)", shell("python3 main.py", "2\nfile\n\n3\nLRU\n0\n").split("Select an option:")[1], f"{SHOT_DIR}/03_page_replacement.png")
render("Menu > 4 Deadlock handling (Banker's requests)", shell("python3 main.py", "4\n1\n\nn\n0\n").split("Select an option:")[1], f"{SHOT_DIR}/04_deadlock_banker.png")
render("Menu > 5 Disk scheduling (all algorithms)", shell("python3 main.py", "5\n\nALL\n0\n").split("Select an option:")[1], f"{SHOT_DIR}/05_disk_scheduling.png", 60)
render("Menu > invalid input / missing file handling", shell("python3 main.py", "9\n1\ndata/missing.csv\n\n\n0\n").replace("\n\n", "\n"), f"{SHOT_DIR}/06_error_handling.png", 60)
render("$ bash scripts/sysinfo.sh ; bash scripts/log_summary.sh", shell("bash scripts/sysinfo.sh; echo ---; bash scripts/log_summary.sh"), f"{SHOT_DIR}/07_bash_integration.png")
render("$ ./run.sh tests", shell("python3 -m unittest discover -s tests 2>&1 | tail -8"), f"{SHOT_DIR}/08_test_results.png")
