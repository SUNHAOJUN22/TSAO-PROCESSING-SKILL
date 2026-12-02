from __future__ import annotations

import json

import numpy as np
import pytest

from skills.poe.estimation import assess_identifiability


@pytest.mark.parametrize("multiplier", [1.0, 2.0, 3.0])
@pytest.mark.parametrize("condition_limit, status", [(1e8, "HOLD"), (1e17, "PASS")])
def test_nonzero_subnormal_singular_values_preserve_relative_rank(
    multiplier: float, condition_limit: float, status: str
) -> None:
    # Use the actual submitted binary64 values for the reference. Comparing
    # against an ideal pre-rounding value would conceal subnormal quantization.
    smallest_positive = np.nextafter(0.0, 1.0)
    matrix = np.diag([multiplier * 1e-308, multiplier * smallest_positive])
    original = matrix.copy()
    normalized = matrix / np.max(np.abs(matrix))
    reference = assess_identifiability(normalized, condition_limit=condition_limit)

    result = assess_identifiability(matrix, condition_limit=condition_limit)

    assert result["rank"] == reference["rank"] == 2
    assert result["condition_status"] == reference["condition_status"] == "DEFINED"
    assert result["condition_number"] == pytest.approx(matrix[0, 0] / matrix[1, 1], rel=1e-14)
    assert result["condition_number"] == pytest.approx(reference["condition_number"], rel=1e-14)
    assert result["status"] == reference["status"] == status
    assert result["scientific_approval"] == "NOT_EVALUATED"
    json.dumps(result, allow_nan=False)
    np.testing.assert_array_equal(matrix, original)


def test_global_scaling_keeps_a_truly_deficient_subnormal_matrix_on_hold() -> None:
    matrix = np.diag([1e-308, 0.0])
    result = assess_identifiability(matrix, condition_limit=1e17)

    assert result["rank"] == 1
    assert result["condition_status"] == "RANK_DEFICIENT"
    assert result["condition_number"] is None
    assert result["status"] == "HOLD"
