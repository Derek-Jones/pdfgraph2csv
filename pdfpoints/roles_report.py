"""Summary of role files (pdfpoints/roles.py, PDFPOINTS_ROLES).

    python3 -m pdfpoints.roles_report ROLES.csv ...

Items by role and level; items claimed for two roles (by pair of roles,
with how many had both claims at "likely" or surer, and an example); points
written to the output on items firmly claimed as furniture; items nothing
claims (by kind, inside a graph or not).
"""

from __future__ import annotations

import csv
import os
import sys

from .roles import LEVELS, LIKELY, ROLES


def summarise(paths: list[str]) -> str:
    """Markdown summary of role files."""
    roles: dict[tuple[str, str], int] = {}
    unclaimed: dict[tuple[str, str], int] = {}
    pairs: dict[tuple[str, str], list[int]] = {}
    pair_ex: dict[tuple[str, str], str] = {}
    on_furniture: dict[str, int] = {}
    on_ex: dict[str, str] = {}
    files = pages = 0
    for path in paths:
        files += 1
        name = os.path.basename(path)
        seen_pages = set()
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                seen_pages.add(row["page"])
                if row["kind"] == "item":
                    items = row["items"]
                    a, _, b = items.partition("-")
                    n = int(b) - int(a) + 1 if b else 1
                    if row["sub"]:
                        sa, _, sb = row["sub"].partition("-")
                        n = int(sb) - int(sa) + 1 if sb else 1
                    roles[(row["role"], row["level"])] = roles.get((row["role"], row["level"]), 0) + n
                    if row["role"] == "unknown":
                        key = (row["item_kind"] + (" subpath" if row["sub"] else ""), row["note"] or "no box")
                        unclaimed[key] = unclaimed.get(key, 0) + n
                elif row["kind"] == "conflict" and row["role"]:
                    a2, b2 = sorted((row["role"], row["other_role"]))
                    pk = (a2, b2)
                    cnt = pairs.setdefault(pk, [0, 0])
                    cnt[0] += 1
                    lo = min(row["level"], row["other_level"], key=LEVELS.index)
                    if LEVELS.index(lo) >= LIKELY:
                        cnt[1] += 1
                    pair_ex.setdefault(pk, "%s p%s item %s (%s by %s / %s by %s)" % (
                        name, row["page"], row["items"], row["role"], row["by"], row["other_role"], row["other_by"]))
                elif row["kind"] == "data_on_furniture":
                    on_furniture[row["role"]] = on_furniture.get(row["role"], 0) + 1
                    on_ex.setdefault(row["role"], "%s p%s item %s: %s by %s, %s" % (
                        name, row["page"], row["items"], row["role"], row["by"], row["note"]))
        pages += len(seen_pages)
    out = ["# Roles", "", "%d files, %d pages." % (files, pages), "",
           "## Items by role and level", "", "| role | " + " | ".join(LEVELS[1:]) + " | all |",
           "|---|" + "---|" * len(LEVELS)]
    for role in ROLES:
        counts = [roles.get((role, lv), 0) for lv in LEVELS]
        if sum(counts):
            out.append("| %s | %s | %d |" % (role, " | ".join(str(c) for c in counts[1:]) if role != "unknown"
                                              else " | ".join("" for _ in counts[1:]), sum(counts)))
    out += ["", "## Items claimed for two roles", "",
            "Pairs of roles, how often, how often with both claims likely or surer, and one example "
            "(the record kept first).", "", "| roles | conflicts | both likely+ | example |", "|---|---|---|---|"]
    for pk2, cnt2 in sorted(pairs.items(), key=lambda kv: -kv[1][1]):
        out.append("| %s / %s | %d | %d | %s |" % (pk2[0], pk2[1], cnt2[0], cnt2[1], pair_ex[pk2]))
    out += ["", "## Points written to the output on firm furniture", "", "| furniture | points | example |",
            "|---|---|---|"]
    for k, v in sorted(on_furniture.items(), key=lambda kv: -kv[1]):
        out.append("| %s | %d | %s |" % (k, v, on_ex[k]))
    if not on_furniture:
        out.append("| (none) | 0 | |")
    out += ["", "## Items nothing claims", "", "| item kind | where | items |", "|---|---|---|"]
    for (kind, inside), v in sorted(unclaimed.items(), key=lambda kv: -kv[1]):
        out.append("| %s | %s | %d |" % (kind or "?", inside, v))
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: python3 -m pdfpoints.roles_report ROLES.csv ...", file=sys.stderr)
        return 2
    sys.stdout.write(summarise(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())

