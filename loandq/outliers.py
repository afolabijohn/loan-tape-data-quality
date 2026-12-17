"""Outlier scores for property value, from naive to the method A01 uses.

The methods form a ladder; each step changes one ingredient, so the study
can say which ingredient matters:

  global_z_raw       (x - mean) / sd over the whole tape       (v1, dissertation)
  global_z_log       same on log(value)                        + log scale
  global_robust_log  median / MAD on log(value)                + robust centre and spread
  segment_z_log      mean / sd on log(value) per segment       + segments, not robust
  segment_robust_log median / MAD on log(value) per segment    = A01

Why each ingredient might matter:
  log scale   house prices are right-skewed; on the raw scale a value 10x too
              LOW is only a few standard deviations below the mean at most,
              so it cannot be flagged. On the log scale x10 and /10 are
              symmetric.
  robust      the mean and sd are pulled by the very errors we hunt (one
              9,999,999 placeholder inflates the sd for everyone): masking.
              The median and MAD are not moved by a few extreme values.
  segments    a £1.2m detached house is normal in London and extreme in the
              North East. Comparing like with like stops legitimate expensive
              homes being flagged and lets cheap-area errors stand out.

A segment is region x property type. MAD is scaled by 1 / 0.6745 so that for
normal data it estimates the standard deviation, which keeps the scores on a
comparable footing with the z-scores.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEGMENT = ["region", "property_type"]

METHODS = {
    # name: (log, robust, segmented, conventional threshold)
    "global_z_raw": (False, False, False, 3.0),
    "global_z_log": (True, False, False, 3.0),
    "global_robust_log": (True, True, False, 3.5),
    "segment_z_log": (True, False, True, 3.0),
    "segment_robust_log": (True, True, True, 3.5),
}


def score(tape: pd.DataFrame, method: str, column: str = "property_value") -> pd.Series:
    """Signed outlier score per row (NaN where it cannot be computed)."""
    log, robust, segmented, _ = METHODS[method]
    v = tape[column].where(tape[column] > 0)
    if log:
        v = np.log(v)
    if segmented:
        keys = [tape[c] for c in SEGMENT]
    else:
        keys = pd.Series(0, index=tape.index)
    grouped = v.groupby(keys)
    if robust:
        centre = grouped.transform("median")
        spread = (v - centre).abs().groupby(keys).transform("median") / 0.6745
    else:
        centre = grouped.transform("mean")
        spread = grouped.transform("std")
    return ((v - centre) / spread.where(spread > 0)).rename(method)


def flagged(tape: pd.DataFrame, method: str, threshold: float | None = None) -> set:
    t = METHODS[method][3] if threshold is None else threshold
    s = score(tape, method)
    return set(tape.loc[s.abs() > t, "row_id"])
