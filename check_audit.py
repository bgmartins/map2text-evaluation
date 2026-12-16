"""Recompute the map judge's ordinal score from a version 2 evidence record."""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path


IMPORTANCE = {"essential": 2, "secondary": 1, "context": 0}
STATUSES = ("supported", "contradicted", "unsupported", "indeterminate")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def loss(pair):
    """Lost weight divided by available weight, with no intermediate rounding."""
    require(isinstance(pair, (list, tuple)) and len(pair) == 2, "Expected [lost, possible]")
    lost, possible = pair
    require(type(lost) is int and type(possible) is int and 0 <= lost <= possible
            and possible > 0, "Invalid loss or denominator")
    return Fraction(lost, possible)


def rating(E, C, F, critical=False):
    """Score nonempty evidence. E, C and F are (lost, possible) integer pairs."""
    require(type(critical) is bool, "Invalid critical flag")
    e, c, f = map(loss, (E, C, F))
    raw = 1 + 4 * (1 - e) * (1 - c) * (1 - f / 2)
    return min(2 if critical else 5, int(raw))


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def index_facts(items):
    facts = {}
    for item in items:
        require(isinstance(item, dict), "Expected an AMR edge")
        key, triple = item["id"], item["triple"]
        require(nonempty(key) and key not in facts, "Missing or duplicate fact ID")
        require(isinstance(triple, list) and len(triple) == 3 and all(map(nonempty, triple)),
                f"Expected a triple for {key}")
        require(isinstance(item["qualifiers"], dict), f"Invalid qualifiers for {key}")
        facts[key] = item
    return facts


def references(ids, valid, tid):
    require(isinstance(ids, list) and all(map(nonempty, ids))
            and len(ids) == len(set(ids)) and set(ids) <= valid, f"Bad links for {tid}")
    return set(ids)


def assess(audit, candidate=None):
    """Validate the record and derive all denominators from individual evidence."""
    require(set(audit) == {"purpose", "map", "text", "fluency", "direct_one", "review"},
            "Expected a v2 audit. See map-judge.txt for the fields")
    require(nonempty(audit["purpose"]), "Missing map purpose")
    for key in ("direct_one", "review"):
        require(type(audit[key]) is bool, f"Invalid {key} flag")
    require(not audit["review"], "Map evidence needs review before scoring")
    for key in ("map", "text", "fluency"):
        require(isinstance(audit[key], list), f"Invalid {key} list")
    if audit["direct_one"]:
        require(not (audit["text"] or audit["map"] or audit["fluency"]),
                "A direct 1 uses empty evidence arrays")
        return {"score": 1, "direct_one": True}

    m, t = index_facts(audit["map"]), index_facts(audit["text"])
    require(m.keys().isdisjoint(t), "Overlapping map and text IDs")
    weights = {}
    for mid, fact in m.items():
        require(set(fact) == {"id", "triple", "qualifiers", "anchor", "importance"},
                f"Bad map fields for {mid}")
        require(nonempty(fact["anchor"]) and fact["importance"] in IMPORTANCE,
                f"Invalid map evidence for {mid}")
        weights[mid] = IMPORTANCE[fact["importance"]]
    require(2 in weights.values(), "Select at least one essential map fact")
    targets = {mid for mid, weight in weights.items() if weight}

    bad = total = 0
    critical = False
    addressed = set()
    seen = set()
    for tid, claim in t.items():
        require(set(claim) == {"id", "triple", "qualifiers", "span", "status", "weight",
                               "map_ids", "addresses"}, f"Bad claim fields for {tid}")
        status, weight = claim["status"], claim["weight"]
        require(status in STATUSES, f"Invalid status for {tid}")
        require(type(weight) is int and 1 <= weight <= 3, f"Invalid weight for {tid}")
        require(nonempty(claim["span"]) and (candidate is None or claim["span"] in candidate),
                f"Missing or unmatched text span for {tid}")
        identity = (tuple(claim["triple"]), json.dumps(claim["qualifiers"], sort_keys=True))
        require(identity not in seen, f"Duplicate claim {tid}")
        seen.add(identity)
        links = references(claim["map_ids"], m.keys(), tid)
        if status in ("supported", "contradicted"):
            require(links, f"No evidence linked to {tid}")
        covers = references(claim["addresses"], targets & links, tid)
        if status == "indeterminate":
            require(not covers, "Indeterminate claims cannot establish coverage")
            continue
        addressed.update(covers)
        total += weight
        if status != "supported":
            bad += weight
            critical |= weight == 3
    require(total, "No assessable claims. Review the inputs or use the direct rule")
    omitted = sorted(targets - addressed)
    E = [bad, total]
    C = [sum(weights[mid] for mid in omitted), sum(weights.values())]

    units = audit["fluency"]
    require(units, "Missing fluency units")
    for unit in units:
        require(isinstance(unit, dict) and set(unit) == {"span", "points"}, "Bad fluency fields")
        require(nonempty(unit["span"]) and type(unit["points"]) is int
                and 0 <= unit["points"] <= 2, "Invalid fluency unit")
    if candidate is not None:
        # Keep punctuation and order, allowing line breaks between spans.
        parts = " ".join(unit["span"] for unit in units)
        require(parts.split() == candidate.split(), "Fluency units must cover the text in order")
    F = [sum(unit["points"] for unit in units), 2 * len(units)]
    return dict(E=E, C=C, F=F, critical=critical, omitted_map_ids=omitted,
                score=rating(E, C, F, critical))


def score(audit, candidate=None):
    """Return one integer for a consistent, assessable audit."""
    return assess(audit, candidate)["score"]


def score_map_description(candidate=None, /, **evidence):
    """Bind the host's candidate positionally, keeping model arguments separate."""
    return score(evidence, candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", help="Saved tool arguments, or - for JSON on stdin")
    parser.add_argument("--text", type=Path, help="Original candidate text for span checks")
    parser.add_argument("--details", action="store_true", help="Show derived loss pairs and score")
    args = parser.parse_args()
    try:
        record = (json.load(sys.stdin) if args.audit == "-" else
                  json.loads(Path(args.audit).read_text(encoding="utf-8")))
        text = args.text.read_text(encoding="utf-8") if args.text else None
        result = assess(record, text)
        print(json.dumps(result) if args.details else result["score"])
    except (KeyError, ValueError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
