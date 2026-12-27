import pytest

from zamsync.bundles import Bundle, bundle_cost, load_bundles

DAILY = Bundle("daily", 50, 3, 1)
MONTHLY = Bundle("monthly", 2000, 70, 30)


def test_expiry_can_matter_more_than_volume():
    # 5 MB fits in one daily bundle, but 14 days need 14 of them.
    assert bundle_cost(5, 14, [DAILY]) == (42, DAILY)


def test_volume_decides_when_usage_is_heavy():
    assert bundle_cost(120, 1, [DAILY]) == (9, DAILY)


def test_cheapest_bundle_changes_with_study_length():
    assert bundle_cost(5, 14, [DAILY, MONTHLY])[1] is DAILY
    assert bundle_cost(5, 30, [DAILY, MONTHLY])[1] is MONTHLY


def test_bad_bundles_are_rejected():
    with pytest.raises(ValueError):
        Bundle("empty", 0, 1, 1)
    with pytest.raises(ValueError):
        bundle_cost(1, 1, [])


def test_example_file_loads():
    currency, bundles = load_bundles("data/bundles.example.json")
    assert currency == "ZMW" and len(bundles) == 3
