"""These are laboratory comparison gates, not calibration or an acceptance override."""
import math

def clean_source(row):
    return bool(row['hit'] and row['score'] >= .83)

def retained(row, source, *, floor=.20):
    return bool(clean_source(source) and row['hit'] and all(row['thirds'])
                and row['band_level'] >= floor * source['band_level'])

def echo_safe(residual, stock):
    return bool(all(math.isfinite(x) and x >= 0 for x in (residual,stock))
                and residual <= min(.10, max(.02, 2 * stock)))

def candidate(observed, required):
    return bool(required and observed.keys() >= required
                and all(observed[key] is True for key in required))
