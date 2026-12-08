"""Transparent 0-100 impact heuristic. Not a risk assessment and not a probability."""
from datetime import date

from app.parsing.text import number

DEFAULTS = {
    "weights": {"scale": 0.30, "commercial": 0.30, "severity": 0.25, "time": 0.15},
    "bands": {"critical": 80, "high": 60, "medium": 35},
    "provisional_below_confidence": 0.6,
}


def band(score: int, cfg: dict | None = None) -> str:
    b = (cfg or DEFAULTS)["bands"]
    return next((k for k in ("critical", "high", "medium") if score >= b[k]), "low")


def score(cat: dict, prev: str | None, new: str | None, effective: date | None, deadline: date | None, confidence: float,
          status: str, today: date, cfg: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **(cfg or {})}
    imp, w = cat.get("impact", {}), cfg["weights"]
    a, b = number(prev), number(new)
    if a and b:
        pct = abs(b - a) / a
        scale, why = min(100, round(25 + pct * 150)), f"stated value changes by {pct:.0%}"
    else:
        scale, why = imp.get("scale", 30), "category baseline (no before/after values stated)"
    when = min([d for d in (deadline, effective) if d and d >= today], default=None)
    if when:
        days = (when - today).days
        time = 100 if days <= 30 else 75 if days <= 90 else 50 if days <= 180 else 25
        twhy = f"next stated date is {days} days away"
    elif effective:
        ago = (today - effective).days
        time, twhy = (60 if ago <= 90 else 30), f"in effect for {ago} days"
    else:
        time, twhy = 20, "no date stated"
    raw = [("scale", "Scale of operational change", scale, why),
           ("commercial", "Commercial significance", imp.get("commercial", 30), f"{cat['label']} baseline"),
           ("severity", "Regulatory severity", imp.get("severity", 30), f"{cat['label']} baseline"),
           ("time", "Time sensitivity", time, twhy)]
    tw = sum(w.values()) or 1
    comps = [{"key": k, "label": lab, "value": v, "weight": round(w[k] / tw, 4), "contribution": round(v * w[k] / tw, 1), "reason": r}
             for k, lab, v, r in raw]
    total = max(0, min(100, round(sum(c["value"] * c["weight"] for c in comps))))
    provisional = status == "proposed" or confidence < cfg["provisional_below_confidence"]
    top = sorted(comps, key=lambda c: -c["contribution"])[:2]
    text = f"Scored {total} of 100, driven by {top[0]['label'].lower()} ({top[0]['reason']}) and {top[1]['label'].lower()} ({top[1]['reason']})."
    if provisional:
        text += " Provisional: " + ("the change is proposed, not final." if status == "proposed" else "evidence confidence is low.")
    return {"score": total, "band": band(total, cfg), "components": comps, "rationale": text, "provisional": provisional}
