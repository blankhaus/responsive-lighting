"""Brightness curve shaping."""

from math import tanh


def morning_progress(fraction: float) -> float:
    """Return the progress of the built-in morning curve."""
    return tanh(1.4 * fraction) / tanh(1.4)


def apply_curve_ratio(progress: float, ratio: float) -> float:
    """Move more of the change earlier for ratios above one."""
    if ratio == 1:
        return progress
    weighted = ratio * progress
    return weighted / (weighted + (1 - progress))


def curve_progress(fraction: float, shape: str) -> float:
    """Apply the selected shape to a transition's progress."""
    if shape == "tanh":
        return morning_progress(fraction)
    if shape == "reverse_tanh":
        return 1 - morning_progress(1 - fraction)
    if shape == "s_curve":
        return (tanh(4 * fraction - 2) + tanh(2)) / (2 * tanh(2))
    return fraction
