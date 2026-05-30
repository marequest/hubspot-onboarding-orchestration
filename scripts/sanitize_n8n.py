#!/usr/bin/env python3
"""
Sanitize n8n workflow exports for safe public sharing.

Replaces agency identifiers, client IDs, HubSpot/ClickUp/Drive resource
IDs, and webhook paths with placeholders. Preserves workflow logic and
in-workflow documentation.

Credentials in n8n exports are stored as references (`credentials.{id, name}`)
that point to the importer's own n8n credential store — no secrets in JSON.

Usage:
    python sanitize_n8n.py <input_dir> <output_dir>
"""
import json
import sys
from pathlib import Path

# Replacements are applied in declaration order. Longer / more specific
# strings come first so they win over substrings.
REPLACEMENTS = [
    # ── Agency identity ──
    ("8 Figure Agency",      "Your Agency"),
    ("8figureagency.co",     "youragency.com"),
    ("8FA TEST",             "YourAgency Shared Drive"),
    ("8FA",                  "YOUR_AGENCY"),
    ("ai@youragency.com",    "ai@youragency.com"),         # after the .co→.com
    ("matt@youragency.com",  "team@youragency.com"),

    # ── Webhook path & legacy client tokens ──
    ("hubspot-digialtics-onboarding", "hubspot-deal-closed-won"),
    ("digilatics", "client"),
    ("digialtics", "client"),

    # ── Google Shared Drive ──
    ("0AA4luCbuXVHtUk9PVA", "YOUR_SHARED_DRIVE_ID"),

    # ── ClickUp resource IDs ──
    ("25658037",     "YOUR_CLICKUP_TEAM_ID"),
    ("90050306407",  "YOUR_CLICKUP_SPACE_ID"),
    ("900501628492", "YOUR_CLICKUP_ALL_CLIENTS_LIST_ID"),
    ("901812765499", "YOUR_CLICKUP_TEMPLATE_ID"),
    ("rf0nn-86338",  "YOUR_CLICKUP_ONBOARDING_CHANNEL_ID"),

    # ── HubSpot portal / sample webhook payload ──
    # These appear as bare JSON numbers — placeholders must remain valid
    # numeric literals (no leading zeros allowed by JSON spec).
    ("46377927",     "10000001"),    # portal ID
    ("6512167",      "10000002"),    # subscription ID
    ("3568892893",   "9999999991"),  # sample eventId
    ("39872290704",  "99999999992"), # sample quote ID (quoted string)
    ("60271632282",  "99999999993"), # sample deal objectId
]


def sanitize_text(text: str) -> tuple[str, dict]:
    counts = {}
    for old, new in REPLACEMENTS:
        c = text.count(old)
        if c:
            text = text.replace(old, new)
            counts[old] = c
    return text, counts


def sanitize_file(in_path: Path, out_path: Path) -> dict:
    text = in_path.read_text(encoding="utf-8")
    new_text, counts = sanitize_text(text)
    json.loads(new_text)  # validate
    out_path.write_text(new_text, encoding="utf-8")
    return counts


def main():
    if len(sys.argv) != 3:
        print("Usage: sanitize_n8n.py <input_dir> <output_dir>")
        sys.exit(1)
    in_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)

    grand_total = {}
    for f in sorted(in_dir.glob("*.json")):
        out_f = out_dir / f.name
        counts = sanitize_file(f, out_f)
        print(f"✓ {f.name}")
        for k, v in counts.items():
            new = dict(REPLACEMENTS)[k]
            print(f"    {k[:35]:35s} → {new[:35]:35s} ({v}x)")
            grand_total[k] = grand_total.get(k, 0) + v

    print("\n=== Grand total ===")
    for k, v in sorted(grand_total.items(), key=lambda x: -x[1]):
        print(f"  {k[:35]:35s} {v:>3}x")


if __name__ == "__main__":
    main()
