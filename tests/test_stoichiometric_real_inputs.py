"""A stoichiometric rank must never describe a coerced real projection."""

from __future__ import annotations

import warnings

import numpy as np
import pytest

from tsao.science import stoichiometric_rank


@pytest.mark.parametrize(
    "matrix",
    [
        np.diag([1.0, 1j]).astype(np.complex64),
        np.diag([1.0, 1j]).astype(np.complex128),
        np.eye(2, dtype=complex),
        np.array([[complex(1.0, float("nan"))]]),
        np.array([[complex(1.0, float("inf"))]]),
        np.array([[np.complex64(1 + 1j)]], dtype=object),
        np.array([[1 + 0j]], dtype=object),
        [[1.0, 0.0], [0.0, 1j]],
    ],
)
def test_complex_stoichiometry_is_rejected_before_float_conversion(matrix) -> None:
    original = np.asarray(matrix).copy()
    with warnings.catch_warnings(record=True) as observed:
        warnings.simplefilter("always")
        with pytest.raises(ValueError):
            stoichiometric_rank(matrix)
    assert not observed
    np.testing.assert_equal(np.asarray(matrix), original)


@pytest.mark.parametrize("dtype", [np.int64, np.float32, np.float64, object])
def test_real_matrix_rank_and_input_identity_are_preserved(dtype) -> None:
    matrix = np.array([[1, 2, -1], [2, 4, -2]], dtype=dtype)
    original = matrix.copy()
    assert stoichiometric_rank(matrix) == 1
    np.testing.assert_equal(matrix, original)
    assert matrix.dtype == original.dtype


def test_unrepresentable_integer_stoichiometry_is_a_validation_error() -> None:
    with pytest.raises(ValueError, match="numeric"):
        stoichiometric_rank([[10**400]])
