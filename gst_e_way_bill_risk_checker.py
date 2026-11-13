#!/usr/bin/env python3
"""GST E-Way Bill Risk Checker — 270 item #10.

Rules (CGST Rules 138–138E; verify on ewaybill.gst.gov.in / with a CA):
- E-way bill is required when the value of a consignment exceeds
  Rs 50,000 (i.e. Rs 50,000 and below: not required; above Rs 50,000:
  required) before movement of goods.
- Validity (Rule 138(10)): one day for every 200 km or part thereof
  for normal cargo; one day for every 20 km or part thereof for
  over-dimensional cargo. Validity is counted from the date and
  time of generation (in practice from the first Part B entry for
  road movement) and each day ends at midnight of the day
  immediately following the date of generation (Explanation to
  Rule 138(10)) — so 1 day's validity on a bill generated on the
  5th runs to 23:59:59 on the 6th. (The 100 km/day rule in older
  versions was superseded — 200 km/day is the current rule.)
- An expired e-way bill cannot be used; the goods must not move
  after expiry — a fresh e-way bill is needed (the portal allows
  extension within 8 hours before/after expiry in Form GST EWB-01
  terms; this tool flags expiry and leaves extension to the portal).
- Transporter ID (15-digit TRANSID) is required when goods move by
  road through a transporter; missing transporter details are a
  risk flag. Vehicle number is required for road movement.
- Inter-state vs intra-state: e-way bill rules apply to both, but
  several states exempt intra-state movement below state-notified
  thresholds — this tool applies the central Rs 50,000 rule and
  labels state exemptions as "check state notification".
"""
import datetime
import math

THRESHOLD = 50000.0


def _num(v, field):
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s must be a number" % field)
    if n < 0:
        raise ValueError("%s cannot be negative" % field)
    return round(n, 2)


def parse_inputs(payload):
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    value = _num(payload.get("value", 0), "value")
    distance = _num(payload.get("distance_km", 0), "distance_km")
    start = payload.get("start_datetime")
    if start:
        try:
            start = datetime.datetime.fromisoformat(str(start).strip())
        except ValueError:
            raise ValueError("start_datetime must be ISO date-time")
    else:
        start = datetime.datetime.now()
    now = payload.get("now")
    if now:
        try:
            now = datetime.datetime.fromisoformat(str(now).strip())
        except ValueError:
            raise ValueError("now must be ISO date-time")
    else:
        now = datetime.datetime.now()
    declared = payload.get("declared_validity_days")
    if declared is not None:
        try:
            declared = int(declared)
        except (TypeError, ValueError):
            raise ValueError("declared_validity_days must be an integer")
        if declared < 0:
            raise ValueError("declared_validity_days cannot be negative")
    supply = str(payload.get("supply_type", "inter")).strip().lower()
    if supply not in ("intra", "inter"):
        raise ValueError("supply_type must be intra or inter")
    return {
        "value": value, "distance_km": distance,
        "start_datetime": start, "now": now,
        "declared_validity_days": declared,
        "transporter_id": str(payload.get("transporter_id", "") or "").strip(),
        "vehicle_no": str(payload.get("vehicle_no", "") or "").strip(),
        "supply_type": supply,
        "over_dimensional": bool(payload.get("over_dimensional", False)),
    }


def build(inp):
    required = inp["value"] > THRESHOLD
    per_km = 20 if inp["over_dimensional"] else 200
    validity_days = max(1, math.ceil(inp["distance_km"] / per_km)) \
        if inp["distance_km"] > 0 else 1
    start = inp["start_datetime"]
    # Explanation to Rule 138(10): each day ends at midnight of the
    # day immediately following generation, so N days' validity
    # expires 23:59:59 on (generation date + N days).
    expiry = datetime.datetime.combine(
        (start + datetime.timedelta(days=validity_days)).date(),
        datetime.time(23, 59, 59))
    now = inp["now"]
    expired = now > expiry
    remaining = expiry - now
    remaining_text = ("expired %s ago" % _td(-remaining)) if expired else \
        ("%s remaining" % _td(remaining))
    flags = []
    if required:
        flags.append("E-way bill REQUIRED (value Rs %.2f exceeds Rs 50,000)"
                     % inp["value"])
    else:
        flags.append("E-way bill NOT required (value Rs %.2f is Rs 50,000 or below)"
                     % inp["value"])
    if expired:
        flags.append("EXPIRED — e-way bill expired at %s; goods must not "
                     "move on it; generate a fresh one" % expiry.isoformat())
    if 40000 <= inp["value"] <= THRESHOLD:
        flags.append("Value near the Rs 50,000 threshold — a small addition "
                     "to the consignment makes an e-way bill mandatory")
    if inp["value"] > THRESHOLD and not inp["transporter_id"]:
        flags.append("Missing transporter ID — required when goods move by "
                     "road through a transporter")
    if inp["value"] > THRESHOLD and not inp["vehicle_no"]:
        flags.append("Missing vehicle number — required for road movement")
    if inp["declared_validity_days"] is not None and \
            inp["declared_validity_days"] != validity_days:
        flags.append("Distance/validity mismatch: %d km allows %d day(s) "
                     "but the bill declares %d day(s)"
                     % (inp["distance_km"], validity_days,
                        inp["declared_validity_days"]))
    if inp["supply_type"] == "intra":
        flags.append("Intra-state movement — central Rs 50,000 rule applied; "
                     "check the state notification for any intra-state exemption")
    risk = "HIGH" if expired else ("MEDIUM" if required and
                                    (not inp["transporter_id"] or not inp["vehicle_no"]
                                     or inp["declared_validity_days"] is not None
                                     and inp["declared_validity_days"] != validity_days)
                                    else ("LOW" if required else "NONE"))
    return {
        "title": "GST e-way bill risk check",
        "required": required,
        "threshold": THRESHOLD,
        "value": inp["value"],
        "distance_km": inp["distance_km"],
        "validity_days": validity_days,
        "validity_basis": "1 day per %d km%s"
                          % (per_km, " (over-dimensional cargo)" if inp["over_dimensional"] else ""),
        "start_datetime": start.isoformat(),
        "expiry_datetime": expiry.isoformat(),
        "now": now.isoformat(),
        "expired": expired,
        "time_remaining": remaining_text,
        "supply_type": inp["supply_type"],
        "transporter_id": inp["transporter_id"],
        "vehicle_no": inp["vehicle_no"],
        "declared_validity_days": inp["declared_validity_days"],
        "flags": flags,
        "risk": risk,
        "rules": [
            "E-way bill required when consignment value exceeds Rs 50,000 "
            "(Rule 138).",
            "Validity: 1 day per 200 km or part thereof (1 day per 20 km "
            "for over-dimensional cargo), each day ending at midnight of "
            "the day after generation (Rule 138(10)).",
            "An expired e-way bill must not be used for movement.",
        ],
    }


def _td(delta):
    secs = int(delta.total_seconds())
    days, secs = divmod(secs, 86400)
    hours, secs = divmod(secs, 3600)
    mins, _ = divmod(secs, 60)
    parts = []
    if days:
        parts.append("%d day(s)" % days)
    if hours:
        parts.append("%d hour(s)" % hours)
    if mins or not parts:
        parts.append("%d minute(s)" % mins)
    return " ".join(parts)


def export_text(result, fmt):
    lines = []
    if fmt == "md":
        lines.append("# " + result["title"])
        lines.append("")
        lines.append("**E-way bill required:** %s | **Risk:** %s"
                     % ("YES" if result["required"] else "NO", result["risk"]))
        lines.append("Value: Rs %.2f | Distance: %.0f km | Validity: %d day(s) (%s)"
                     % (result["value"], result["distance_km"],
                        result["validity_days"], result["validity_basis"]))
        lines.append("Generated: %s | Expiry: %s | %s"
                     % (result["start_datetime"], result["expiry_datetime"],
                        result["time_remaining"]))
        lines.append("")
        for f in result["flags"]:
            lines.append("- " + f)
        for r in result["rules"]:
            lines.append("- " + r)
    else:
        lines.append(result["title"])
        lines.append("Required: %s Risk: %s"
                     % ("YES" if result["required"] else "NO", result["risk"]))
        lines.append("Validity: %d day(s), expiry %s"
                     % (result["validity_days"], result["expiry_datetime"]))
        for f in result["flags"]:
            lines.append("- " + f)
    return "\n".join(lines) + "\n"
