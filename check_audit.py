"""Check an evidence record and recompute its rating. No network or dependencies."""
import argparse
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def score(audit, candidate=None):
    """Return one integer for a consistent, assessable audit."""
    for key in ["direct_one", "review"]:
        require(type(audit[key]) is bool, f"Invalid {key} flag")
    require(not audit["review"], "Map evidence needs review before scoring")
    for key, maximum in [("C", 3), ("F", 2)]:
        require(type(audit[key]) is int and 0 <= audit[key] <= maximum,
                f"Invalid {key} penalty")
    for key in ["map", "text", "errors", "omitted_map_ids", "fluency_spans"]:
        require(isinstance(audit[key], list), f"Invalid {key} list")
    for key in ["map", "text"]:
        for row in audit[key]:
            triple = row["triple"]
            require(isinstance(triple, list) and len(triple) == 3 and
                    all(isinstance(v, str) and v.strip() for v in triple),
                    "Expected three strings in each triple")
            require(isinstance(row["qualifiers"], dict), "Invalid qualifiers")
    m = {item["id"]: item for item in audit["map"]}
    t = {item["id"]: item for item in audit["text"]}
    require(len(m) == len(audit["map"]) and len(t) == len(audit["text"])
            and m.keys().isdisjoint(t), "Duplicate fact IDs")
    for fact in m.values():
        require(fact["importance"] in ["essential", "secondary", "context"]
                and fact["anchor"].strip(), "Missing or invalid map evidence")
    bad = set()
    for tid, claim in t.items():
        status = claim["status"]
        require(status in ["supported", "contradicted", "unsupported", "indeterminate"],
                f"Invalid status for {tid}")
        links = claim["map_ids"]
        require(isinstance(links, list) and set(links) <= m.keys(),
                f"Invalid map link for {tid}")
        if status in ["supported", "contradicted"]:
            require(links, f"No evidence linked to {tid}")
        if status in ["contradicted", "unsupported"]:
            bad.add(tid)
    spans = [claim["span"] for claim in t.values()] + audit["fluency_spans"]
    require(all(s and isinstance(s, str) for s in spans), "Invalid text evidence")
    if candidate is not None:
        require(all(s in candidate for s in spans), "Unmatched text evidence")
    omitted = audit["omitted_map_ids"]
    require(all(i in m and m[i]["importance"] != "context" for i in omitted),
            "Invalid omission")
    require(bool(omitted) == bool(audit["C"]), "Check the coverage deduction")
    require(bool(audit["fluency_spans"]) == bool(audit["F"]), "Check fluency evidence")
    if audit["direct_one"]:
        require(not (audit["errors"] or audit["C"] or audit["F"]),
                "A direct 1 does not use deductions")
        return 1
    penalties = 0
    for group in audit["errors"]:
        ids, points = group["text_ids"], group["points"]
        require(isinstance(ids, list) and ids and len(ids) == len(set(ids)) and
                set(ids) <= bad, "Misclassified or repeated error")
        require(type(points) is int and 1 <= points <= 3, "Invalid factual penalty")
        bad.difference_update(ids)
        penalties += points
    require(not bad, "Ungrouped factual error")
    return max(1, 5 - penalties - audit["C"] - audit["F"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path, help="JSON file returned by the auditor")
    parser.add_argument("--text", type=Path, help="Optional original candidate text file")
    args = parser.parse_args()
    try:
        record = json.loads(args.audit.read_text(encoding="utf-8"))
        text = args.text.read_text(encoding="utf-8") if args.text else None
        print(score(record, text))
    except (KeyError, ValueError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
