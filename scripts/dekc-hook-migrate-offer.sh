#!/usr/bin/env bash
# SessionStart hook: offer the OKF v0.3 migration when the DEKC bundle in
# this repo still needs it (planning-board #391). Same contract as
# second-brain-core's sbc-hook-migrate-offer.sh:
#
# Silence is the contract. This prints nothing, and exits 0, unless a DEKC
# bundle is found AND `dekc_migrate.py detect` says it needs work, or an
# interrupted run left a journal. It never migrates anything itself.
#
# Off switches:
#   DEKC_MIGRATE_OFFER=0 or SBC_MIGRATE_OFFER=0   no offer at all
#   <bundle>/.okf-migrate-snooze                  a date (YYYY-MM-DD); no offer
#                                                 until that date has passed
set -uo pipefail

[[ "${DEKC_MIGRATE_OFFER:-1}" == "0" || "${SBC_MIGRATE_OFFER:-1}" == "0" ]] && exit 0

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

CWD=""
if [[ ! -t 0 ]]; then
  CWD="$(python3 -c '
import json, sys
try:
    print(json.load(sys.stdin).get("cwd") or "")
except Exception:
    pass
' 2>/dev/null || true)"
fi
[[ -n "$CWD" && -d "$CWD" ]] || CWD="$(pwd)"

find_bundle() {
  local root
  if [[ -n "${SECOND_BRAIN_ROOT:-}" ]]; then
    root="$SECOND_BRAIN_ROOT"; [[ "$root" != /* ]] && root="$CWD/$root"
    [[ -f "$root/index.md" ]] && { echo "$root"; return 0; }
    return 1
  fi
  for name in knowledge sample-knowledge .okf; do
    root="$CWD/$name"
    # A DEKC bundle: the root index names DEKC, or DEKC's own catalogs exist.
    if [[ -f "$root/index.md" ]] && { grep -q "Data Engineering Knowledge" "$root/index.md" 2>/dev/null || [[ -d "$root/lineage" && -d "$root/tables" ]]; }; then
      echo "$root"; return 0
    fi
  done
  return 1
}

BUNDLE="$(find_bundle)" || exit 0

SNOOZE="$BUNDLE/.okf-migrate-snooze"
if [[ -f "$SNOOZE" ]]; then
  until_date="$(head -c 10 "$SNOOZE" 2>/dev/null || true)"
  today="$(date -u +%Y-%m-%d)"
  if [[ "$until_date" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && ! "$today" > "$until_date" ]]; then
    exit 0
  fi
fi

emit() {
  python3 -c '
import json, sys
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                         "additionalContext": sys.argv[1]}}))
' "$1"
  exit 0
}

if [[ -d "$BUNDLE/.okf-migrate-journal" ]]; then
  emit "Data Engineering Knowledge Capture: an OKF migration in ${BUNDLE} was interrupted. Tell the user and offer /dekc-migrate, which asks before it recovers the run. Do not edit files in that bundle until it is recovered."
fi

TIMEOUT_BIN="$(command -v timeout || true)"
if [[ -n "$TIMEOUT_BIN" ]]; then
  OUT="$("$TIMEOUT_BIN" 25 python3 "$SCRIPT_DIR/dekc_migrate.py" detect --bundle "$BUNDLE" 2>/dev/null)"
else
  OUT="$(python3 "$SCRIPT_DIR/dekc_migrate.py" detect --bundle "$BUNDLE" 2>/dev/null)"
fi
RC=$?
[[ $RC -eq 10 ]] || exit 0
[[ "$OUT" == *'"needs_migration"'* ]] || exit 0

emit "Data Engineering Knowledge Capture: the DEKC bundle at ${BUNDLE} uses the legacy OKF v0.2 layout. At a natural pause, offer the user /dekc-migrate (prefer it to /sbc-migrate for this bundle: it also moves DEKC catalog pages and run records). Nothing changes until they say yes. The shared step checks every file and rolls back on any problem; the DEKC step writes each page whole and holds any page it cannot convert safely. If they decline, offer to snooze the reminder for 7 days. Do not migrate without consent."
