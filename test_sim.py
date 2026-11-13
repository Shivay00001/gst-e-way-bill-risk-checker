#!/usr/bin/env python3
"""Sim tests for gst-e-way-bill-risk-checker (no server, no LLM).

Run: python3 test_sim.py
"""
import sys

import gst_e_way_bill_risk_checker as E

PASSED = 0
FAILED = []


def check(name, cond, extra=""):
    global PASSED
    if cond:
        PASSED += 1
    else:
        FAILED.append("%s %s" % (name, extra))


def base(**kw):
    p = {"value": 75000, "distance_km": 450, "vehicle": "MH01AB1234",
         "start_datetime": "2026-11-10T10:00:00",
         "now": "2026-11-10T12:00:00", "transporter_id": "27ABCDE1234F1Z5",
         "supply_type": "inter", "over_dimensional": False}
    p.update(kw)
    return p


def main():
    # (a) 450 km -> 3 days validity (200+200+50); generated 10 Nov 10:00
    # -> each day ends midnight of the following day: expiry 13 Nov 23:59:59
    r = E.build(E.parse_inputs(base()))
    check("a: validity 3 days", r["validity_days"] == 3, str(r["validity_days"]))
    check("a: expiry 2026-11-13 23:59:59", r["expiry_datetime"] == "2026-11-13T23:59:59",
          r["expiry_datetime"])
    check("a: required", r["required"] is True)
    check("a: not expired", r["expired"] is False)
    # (b) 150 km -> 1 day; generated 5 Nov 10:00 -> expiry 6 Nov 23:59:59
    r = E.build(E.parse_inputs(base(distance_km=150,
        start_datetime="2026-11-05T10:00:00", now="2026-11-05T12:00:00")))
    check("b: validity 1 day", r["validity_days"] == 1)
    check("b: expiry 2026-11-06 23:59:59", r["expiry_datetime"] == "2026-11-06T23:59:59",
          r["expiry_datetime"])
    # (c) exactly 200 km -> 1 day; 201 km -> 2 days
    check("c: 200km = 1 day", E.build(E.parse_inputs(base(distance_km=200)))["validity_days"] == 1)
    check("c: 201km = 2 days", E.build(E.parse_inputs(base(distance_km=201)))["validity_days"] == 2)
    check("c: 400km = 2 days", E.build(E.parse_inputs(base(distance_km=400)))["validity_days"] == 2)
    check("c: 401km = 3 days", E.build(E.parse_inputs(base(distance_km=401)))["validity_days"] == 3)
    # (d) threshold: 50000 exactly -> NOT required; 50001 -> required
    check("d: 50000 not required",
          E.build(E.parse_inputs(base(value=50000)))["required"] is False)
    check("d: 50001 required",
          E.build(E.parse_inputs(base(value=50001)))["required"] is True)
    check("d: 0 not required",
          E.build(E.parse_inputs(base(value=0)))["required"] is False)
    # (e) expired: now after expiry
    r = E.build(E.parse_inputs(base(now="2026-11-14T09:00:00")))
    check("e: expired", r["expired"] is True)
    check("e: risk HIGH", r["risk"] == "HIGH", r["risk"])
    check("e: EXPIRED flag", any("EXPIRED" in f for f in r["flags"]), str(r["flags"]))
    # (f) near threshold: 45000 -> near-threshold flag, not required
    r = E.build(E.parse_inputs(base(value=45000)))
    check("f: near threshold flagged", any("near the Rs 50,000" in f for f in r["flags"]),
          str(r["flags"]))
    check("f: not required", r["required"] is False)
    # (g) missing transporter ID flagged when required
    r = E.build(E.parse_inputs(base(transporter_id="")))
    check("g: missing transporter flagged",
          any("transporter ID" in f for f in r["flags"]), str(r["flags"]))
    check("g: risk MEDIUM", r["risk"] == "MEDIUM", r["risk"])
    # (h) missing vehicle flagged
    r = E.build(E.parse_inputs(base(vehicle="")))
    check("h: missing vehicle flagged", any("vehicle number" in f for f in r["flags"]),
          str(r["flags"]))
    # (i) declared validity mismatch: 450 km allows 3, declares 2
    r = E.build(E.parse_inputs(base(declared_validity_days=2)))
    check("i: mismatch flagged", any("mismatch" in f for f in r["flags"]),
          str(r["flags"]))
    # (j) declared validity matching -> no mismatch flag
    r = E.build(E.parse_inputs(base(declared_validity_days=3)))
    check("j: matching declared ok", not any("mismatch" in f for f in r["flags"]),
          str(r["flags"]))
    # (k) over-dimensional: 60 km -> 3 days (20 km/day)
    r = E.build(E.parse_inputs(base(distance_km=60, over_dimensional=True)))
    check("k: ODC 60km = 3 days", r["validity_days"] == 3, str(r["validity_days"]))
    check("k: ODC 20km = 1 day",
          E.build(E.parse_inputs(base(distance_km=20, over_dimensional=True)))["validity_days"] == 1)
    # (l) intra-state adds state-notification flag
    r = E.build(E.parse_inputs(base(supply_type="intra")))
    check("l: intra flag", any("state notification" in f for f in r["flags"]),
          str(r["flags"]))
    # (m) zero distance -> 1 day minimum
    check("m: 0 km = 1 day", E.build(E.parse_inputs(base(distance_km=0)))["validity_days"] == 1)
    # (n) validation
    for bad, why in [
            (base(value=-1), "negative value"),
            (base(distance_km=-10), "negative distance"),
            (base(supply_type="moon"), "bad supply type"),
            (base(start_datetime="10 Nov 2026"), "bad start datetime"),
            ("not a dict", "non-dict payload"),
    ]:
        try:
            E.parse_inputs(bad)
            check("reject: " + why, False, "no ValueError")
        except ValueError:
            check("reject: " + why, True)
    md = E.export_text(r, "md")
    check("export md has E-way bill", "E-way bill" in md)
    check("export mentions Rule 138", "Rule 138" in md)

    print("%d passed, %d failed" % (PASSED, len(FAILED)))
    for f in FAILED:
        print("FAIL:", f)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
