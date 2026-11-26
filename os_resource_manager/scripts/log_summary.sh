#!/usr/bin/env bash
# Summarise logs/activity.log with grep/awk: counts per level and per module.
# Usage: log_summary.sh [path-to-log]
LOG_PATH="${1:-$(dirname "$0")/../logs/activity.log}"

if [[ ! -s "$LOG_PATH" ]]; then
    echo "No log entries found at $LOG_PATH" >&2
    exit 2
fi

echo "total_entries=$(wc -l < "$LOG_PATH" | tr -d ' ')"
for sev in INFO WARNING ERROR; do
    echo "level_${sev}=$(grep -c "| ${sev} |" "$LOG_PATH")"
done
awk -F' \\| ' '{ gsub("osim\\.","",$3); cnt[$3]++ } END { for (mod in cnt) print "module_" mod "=" cnt[mod] }' "$LOG_PATH" | sort
echo "first_entry=$(head -1 "$LOG_PATH" | cut -d'|' -f1 | xargs)"
echo "last_entry=$(tail -1 "$LOG_PATH" | cut -d'|' -f1 | xargs)"
