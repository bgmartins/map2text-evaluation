import unittest

from check_audit import rating, score


class RatingTests(unittest.TestCase):
    def test_scale_and_boundaries(self):
        clean = (0, 1)
        self.assertEqual(rating(clean, clean, clean), 5)
        self.assertEqual(rating((1, 10**18), clean, clean), 4)
        self.assertEqual(rating(clean, clean, (1, 2)), 4)
        self.assertEqual(rating(clean, clean, (2, 2)), 3)
        self.assertEqual(rating((1, 2), (1, 2), clean), 2)
        self.assertEqual(rating((1, 1), clean, clean), 1)
        self.assertEqual(rating(clean, (1, 1), clean), 1)

    def test_rates_survive_scaling_past_five_defects_per_dimension(self):
        for n in (1, 6, 100):
            rates = (n, 10 * n), (n, 10 * n), (n, 20 * n)
            self.assertEqual(rating(*rates), 4)
            self.assertEqual(rating(*rates, critical=True), 2)
        self.assertEqual(rating((9, 10), (0, 1), (0, 1), critical=True), 1)

    def test_invalid_rates(self):
        for bad in ((0, 0), (-1, 1), (2, 1), (True, 1), (0, 1.5)):
            for axis in range(3):
                args = [(0, 1)] * 3
                args[axis] = bad
                with self.subTest(axis=axis, bad=bad), self.assertRaises(ValueError):
                    rating(*args)
        with self.assertRaises(ValueError):
            rating((0, 1), (0, 1), (0, 1), critical=1)


def walk():
    facts, claims, fluency = [], [], []
    for i, (relation, value, priority, weight) in enumerate([
        ("starts at", "Mill", "essential", 2),
        ("turns", "right", "essential", 3),
        ("passes", "Park", "secondary", 1),
    ], 1):
        mid = f"M{i}"
        span = f"The route {relation} {value}."
        triple = ["route", relation, value]
        facts.append(dict(id=mid, triple=triple, qualifiers={}, anchor=value,
                          importance=priority))
        claims.append(dict(id=f"T{i}", triple=triple, qualifiers={}, span=span,
                           status="supported", map_ids=[mid], addresses=[mid], weight=weight))
        fluency.append(dict(span=span, points=0))
    return dict(purpose="Describe the walk", map=facts, text=claims, fluency=fluency,
                direct_one=False, review=False)


class AuditTests(unittest.TestCase):
    def test_coverage_uses_addresses_and_map_priorities(self):
        for index, expected in ((1, 3), (2, 4)):
            record = walk()
            record["text"][index]["addresses"] = []
            self.assertEqual(score(record), expected)
            record["map"][index]["importance"] = "context"
            self.assertEqual(score(record), 5)

    def test_wrong_claim_is_addressed_and_critical_error_caps_score(self):
        for status in ("unsupported", "contradicted"):
            record = walk()
            record["text"][2]["status"] = status
            self.assertEqual(score(record), 4)  # 1/6 factual loss, no omission
            record = walk()
            record["text"][1]["status"] = status
            self.assertEqual(score(record), 2)  # 3/6 would otherwise give 3

    def test_indeterminate_is_excluded_from_both_sides_of_error_rate(self):
        record = walk()
        record["text"][0]["status"] = "contradicted"
        extra = dict(record["text"][2], id="T4", status="indeterminate",
                     triple=["route", "ends at", "Lake"], span="Finish at Lake.",
                     weight=3, addresses=[], map_ids=[])
        record["text"].append(extra)
        record["fluency"].append(dict(span=extra["span"], points=0))
        self.assertEqual(score(record), 3)  # 2/6, not 2/9

    def test_padding_with_duplicate_claims_is_rejected(self):
        record = walk()
        record["text"].append(dict(record["text"][0], id="T4"))
        with self.assertRaises(ValueError):
            score(record)

    def test_candidate_evidence_and_fluency(self):
        record = walk()
        candidate = " ".join(unit["span"] for unit in record["fluency"])
        self.assertEqual(score(record, candidate), 5)
        record["fluency"][0]["points"] = 2
        self.assertEqual(score(record, candidate), 4)
        with self.assertRaises(ValueError):
            score(record, candidate + " An unexamined sentence.")
        record["text"][0]["span"] = "Wrong quotation."
        with self.assertRaises(ValueError):
            score(record, candidate)

    def test_direct_and_review(self):
        record = dict(walk(), direct_one=True, map=[], text=[], fluency=[])
        self.assertEqual(score(record, ""), 1)
        with self.assertRaises(ValueError):
            score(dict(walk(), review=True))

    def test_zero_denominators(self):
        for key in ("text", "fluency", "map"):
            record = walk()
            if key == "map":
                for fact, claim in zip(record["map"], record["text"]):
                    fact["importance"] = "context"
                    claim["addresses"] = []
            else:
                record[key] = []
            with self.subTest(key=key), self.assertRaises(ValueError):
                score(record)

    def test_invalid_evidence(self):
        for key, update in [
            ("map", dict(id="M2")), ("text", dict(id="T2")),
            ("text", dict(weight=0)), ("text", dict(weight=4)),
            ("text", dict(status="indeterminate")), ("text", dict(map_ids=["M9"], addresses=[])),
            ("text", dict(addresses=["M2"])), ("map", dict(importance="context")),
            ("fluency", dict(points=3)),
        ]:
            record = walk()
            record[key][0].update(update)
            with self.subTest(key=key, update=update), self.assertRaises(ValueError):
                score(record)
