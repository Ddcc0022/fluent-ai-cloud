"""Small, deterministic numeric primitives for synthetic tests and adapter integration.

The DTW and GOP conversions work on adapter-supplied features only. They are not an
acoustic model, a force aligner, or evidence of pronunciation accuracy.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray


def _finite_1d(
    values: ArrayLike, name: str, *, allow_unvoiced: bool = False
) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or not array.size:
        raise ValueError(f"{name} must be a non-empty one-dimensional sequence")
    if np.any(np.isinf(array)):
        raise ValueError(f"{name} must not contain infinite values")
    finite = np.isfinite(array)
    if allow_unvoiced and np.any(~finite & ~np.isnan(array)):
        raise ValueError(f"{name} must use null/NaN only for unvoiced values")
    if not allow_unvoiced and not finite.all():
        raise ValueError(f"{name} must only contain finite values")
    return array


def dtw_path(
    reference: ArrayLike, student: ArrayLike, *, band_ratio: float = 0.25
) -> tuple[list[tuple[int, int]], float]:
    """Return a monotone path and local Euclidean alignment cost.

    ``None``/``NaN`` marks an unvoiced F0 frame and incurs no pitch cost. It still
    participates in DTW transitions (ordinary DTW, without duration discount). A
    ``band_ratio`` of zero disables pruning.
    """
    ref = _finite_1d(reference, "reference", allow_unvoiced=True)
    user = _finite_1d(student, "student", allow_unvoiced=True)
    if not 0 <= band_ratio <= 0.75:
        raise ValueError("band_ratio must be between 0 and 0.75")
    n, m = len(ref), len(user)
    limits = [0 if j == 0 else max(0, math.floor(j - band_ratio * m)) for j in range(m)]
    previous = np.full(m, np.inf, dtype=np.float64)
    backpoints: list[NDArray[np.int8]] = []
    for i in range(n):
        current = np.full(m, np.inf, dtype=np.float64)
        direction = np.full(m, 3, dtype=np.int8)
        for j in range(limits[i], m):
            voiced = np.isfinite(ref[i]) and np.isfinite(user[j])
            local = abs(ref[i] - user[j]) if voiced else 0.0
            if i == 0 and j == 0:
                current[j] = local
                direction[j] = 0
            else:
                options = [previous[j], current[j - 1], previous[j - 1]]
                ordered = [2, 0, 1]  # same-cost diagonal first on a tie
                choice = min(
                    ordered,
                    key=lambda step: options[step] if np.isfinite(options[step]) else math.inf,
                )
                if np.isfinite(options[choice]):
                    current[j] = options[choice] + local
                    direction[j] = choice
                else:
                    direction[j] = 3
        previous = current
        backpoints.append(direction)
    if not np.isfinite(previous[-1]):
        raise ValueError("DTW band does not connect the two sequences")
    path: list[tuple[int, int]] = []
    i, j = n - 1, m - 1
    while i > 0 or j > 0:
        path.append((i, j))
        direction = int(backpoints[i][j])
        if direction == 2:
            i, j = i - 1, j - 1
        elif direction == 0:
            i -= 1
        elif direction == 1:
            j -= 1
        else:
            raise RuntimeError("broken DTW backpointer")
    path.append((0, 0))
    path.reverse()
    return path, float(previous[-1])


def dtw_pitch_similarity(
    reference: ArrayLike, student: ArrayLike, *, band_ratio: float = 0.25
) -> float:
    """A bounded ``0..100`` similarity for positive F0 in Hz.

    The local cost is an absolute log-Hz (12-semitone-style) difference; a cumulative
    cost of 12 corresponds to a score of 50. This is deliberately not learner-calibrated.
    """
    ref = _finite_1d(reference, "reference")
    user = _finite_1d(student, "student")
    if np.any(ref <= 0) or np.any(user <= 0):
        raise ValueError("DTW requires a positive F0 in Hz")
    if np.any(ref >= 2000) or np.any(user >= 2000):
        raise ValueError("DTW pitch must be at most 2000 Hz (linear F0)")
    if np.max(ref) < 15 or np.max(user) < 15:
        raise ValueError("DTW units must be linear F0 (Hz), not log(Hz)")
    _, local_cost = dtw_path(np.log(ref), np.log(user), band_ratio=band_ratio)
    semitone_cost = local_cost * (12 / math.log(2))
    return 100.0 / (1.0 + semitone_cost / 12.0)


def dtw_intensity_similarity(
    reference: ArrayLike, student: ArrayLike, *, band_ratio: float = 0.25
) -> float:
    """Bounded similarity for non-negative intensity in dB relative to each mean."""
    ref = _finite_1d(reference, "reference")
    user = _finite_1d(student, "student")
    if np.any(ref < 0) or np.any(user < 0):
        raise ValueError("intensity must be non-negative and finite")
    ref_center = ref - ref.mean()
    user_center = user - user.mean()
    _, cost = dtw_path(ref_center, user_center, band_ratio=band_ratio)
    return 100.0 / (1.0 + cost / 6.0)


def gop_to_score(
    gop_pllr: float,
    *,
    threshold: float = 0.0,
    temperature: float = 2.0,
    min_score: float = 5.0,
    max_score: float = 98.0,
) -> float:
    """Map an adapter's warm-started PLLR to a 0–100 scale.

    This documented sigmoid is a formula, not a calibrated mapping from experts. Values
    stay within the interior so schema-valid scores do not imply certainty.
    """
    if not math.isfinite(gop_pllr):
        raise ValueError("gop_pllr must be finite")
    if temperature <= 0 or not math.isfinite(temperature):
        raise ValueError("temperature must be positive and finite")
    if not (0 <= min_score < max_score <= 100):
        raise ValueError("score bounds must be ordered inside 0..100")
    z = (gop_pllr - threshold) / temperature
    sigmoid = 1.0 / (1.0 + math.exp(-min(50.0, max(-50.0, z))))
    return min_score + (max_score - min_score) * sigmoid


def min_max_normalize_voiced(values: Sequence[float | None]) -> list[float | None]:
    """Normalize only finite voiced F0; preserve unvoiced gaps and flat tracks."""
    voiced = [value for value in values if value is not None]
    if any(not math.isfinite(value) or value <= 0 for value in voiced):
        raise ValueError("voiced F0 must be positive and finite")
    if not voiced:
        return [None for _ in values]
    lowest, highest = min(voiced), max(voiced)
    if math.isclose(lowest, highest):
        return [0.5 if value is not None else None for value in values]
    return [None if value is None else (value - lowest) / (highest - lowest) for value in values]
