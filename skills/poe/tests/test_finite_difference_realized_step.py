from __future__ import annotations

import numpy as np
import pytest

from skills.poe.estimation import assess_identifiability, finite_difference_jacobian


@pytest.mark.parametrize("parameter", [0.0, 1.0, 1.5, 3.0, 10.0, -1.5])
@pytest.mark.parametrize("relative_step", [np.finfo(float).eps, 1e-8, 1e-6])
def test_identity_derivative_uses_the_realized_float_displacement(parameter, relative_step):
    # Copying the input introduces no model rounding. Its exact derivative is
    # one, including when rounding makes p+h or p-h differ from nominal h.
    actual = finite_difference_jacobian(
        lambda values: values.copy(), [parameter], relative_step=relative_step
    )
    np.testing.assert_array_equal(actual, [[1.0]])


@pytest.mark.parametrize("parameter", [1.5e-200, 1.5e150])
def test_explicit_parameter_scales_use_the_realized_float_displacement(parameter):
    actual = finite_difference_jacobian(
        lambda values: values.copy(),
        [parameter],
        parameter_scales=[abs(parameter)],
        relative_step=np.finfo(float).eps,
    )
    np.testing.assert_array_equal(actual, [[1.0]])


def test_step_rounding_does_not_make_an_identity_model_ill_conditioned():
    jacobian = finite_difference_jacobian(
        lambda values: values.copy(), [1.5, 10.0], relative_step=np.finfo(float).eps
    )
    result = assess_identifiability(jacobian, condition_limit=1.2)
    assert result["status"] == "PASS"
    assert result["rank"] == 2
    assert result["condition_number"] == 1.0
