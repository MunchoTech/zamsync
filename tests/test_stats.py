import pytest

from zamsync.stats import bootstrap_ci, paired_differences


def test_interval_contains_median_and_is_reproducible():
    values = [1, 2, 3, 4, 100]
    low, high = bootstrap_ci(values, seed=3)
    assert 1 <= low <= 3 <= high <= 100
    assert bootstrap_ci(values, seed=3) == (low, high)


def test_identical_values_have_no_uncertainty():
    assert bootstrap_ci([7, 7, 7]) == (7, 7)


def test_bad_input_is_rejected():
    with pytest.raises(ValueError):
        bootstrap_ci([])
    with pytest.raises(ValueError):
        bootstrap_ci([1], confidence=95)


def test_differences_are_matched_by_seed():
    def row(seed, sched, risk):
        return {"source": "urban", "method": "delta", "scheduler": sched, "seed": seed, "risk": risk}
    rows = [row(1, "forecast", 5), row(2, "forecast", 50), row(2, "periodic", 60),
            row(1, "periodic", 9), row(3, "periodic", 1)]
    assert paired_differences(rows, "urban", "delta", "forecast", "periodic", "risk") == [-4, -10]
