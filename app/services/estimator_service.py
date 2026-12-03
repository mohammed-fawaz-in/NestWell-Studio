from ..models import PricingRule, get_setting

DISCLAIMER = (
    "This is an indicative range based on typical project costs. It is not a quotation. "
    "The final price depends on site conditions, specification and a detailed design brief."
)


class EstimateError(Exception):
    pass


def _rules():
    rows = PricingRule.query.filter_by(is_active=True).order_by(PricingRule.group, PricingRule.sort_order).all()
    grouped = {}
    for r in rows:
        grouped.setdefault(r.group, {})[r.key] = r
    return grouped


def form_options():
    """What the form needs to render its selects. Prices stay on the server."""
    out = {}
    for group, items in _rules().items():
        if group == "extra":
            continue
        out[group] = [{"key": r.key, "label": r.label} for r in items.values()]
    return out


def _round_to(value, step=5000):
    return int(round(value / step) * step)


def estimate(property_type, size_sqft, bedrooms, kitchen, quality, design):
    rules = _rules()
    try:
        rate = float(rules["rate"][property_type].value)
        q_mult = float(rules["quality"][quality].value)
        d_mult = float(rules["design"][design].value)
        kitchen_cost = float(rules["kitchen"][kitchen].value)
        per_bedroom = float(rules.get("extra", {}).get("bedroom").value) if rules.get("extra", {}).get("bedroom") else 0
    except KeyError:
        raise EstimateError("That combination isn't priced yet. Please contact the studio for a quote.")

    base = rate * size_sqft
    styled = base * q_mult * d_mult
    bedrooms_cost = bedrooms * per_bedroom * q_mult
    total = styled + bedrooms_cost + kitchen_cost

    return {
        "low": _round_to(total * 0.9),
        "high": _round_to(total * 1.15),
        "currency": get_setting("currency_symbol", "₹"),
        "breakdown": {
            "base_interiors": _round_to(styled),
            "bedrooms": _round_to(bedrooms_cost),
            "kitchen": _round_to(kitchen_cost),
        },
        "disclaimer": DISCLAIMER,
    }
