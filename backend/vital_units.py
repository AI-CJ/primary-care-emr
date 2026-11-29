"""Display units for structured vital measurements and synthetic chart text."""

CM_PER_INCH = 2.54
KG_PER_POUND = 0.45359237


def display_measurement(metric: float | None, metric_per_unit: float) -> str | None:
    if metric is None:
        return None
    value = metric / metric_per_unit
    if value < 0.01:
        return f"{value:.2g}"
    return f"{value:.2f}".rstrip("0").rstrip(".")
