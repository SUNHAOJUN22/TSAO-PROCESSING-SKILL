from __future__ import annotations

import math
from dataclasses import replace
from decimal import Decimal, localcontext

import numpy as np
import pytest

from skills.epdm.batch import batch_pseudo_first_order_screening
from skills.epdm.contracts import ContractValidationError, GateDecision
from skills.epdm.executable_rhs import (
    build_calculated_reference_rate_package,
    execute_structural_rhs,
)
from skills.epdm.kinetics import (
    GAS_CONSTANT_J_MOL_K,
    EpdmActivationEnergies,
    EpdmKineticParameters,
    arrhenius_rate_constant,
    temperature_adjusted_parameters,
)
from skills.epdm.reaction_network import build_reaction_network
from skills.epdm.state_generator import generate_state_definition

ACTIVATION = 800.0 * GAS_CONSTANT_J_MOL_K * 600.0


def _system():
    state = generate_state_definition(
        source_state_definition_id="ARRHENIUS-RANGE-REFERENCE",
        model_level=2,
        site_family_ids=("SITE-A",),
    )
    network = build_reaction_network(state)
    return state, network, build_calculated_reference_rate_package(network)


def _oracle(rate, activation, temperature, reference):
    with localcontext() as context:
        context.prec = 100
        exponent = (
            -Decimal.from_float(activation)
            / Decimal.from_float(GAS_CONSTANT_J_MOL_K)
            * (1 / Decimal.from_float(temperature) - 1 / Decimal.from_float(reference))
        )
        return float(Decimal.from_float(rate) * exponent.exp())


def _rate(route, rate, activation, temperature, reference):
    parameters = EpdmKineticParameters(*(rate,) * 6)
    energies = EpdmActivationEnergies(*(activation,) * 6)
    if route == "scalar":
        return arrhenius_rate_constant(rate, activation, temperature, reference)
    if route == "bundle":
        return temperature_adjusted_parameters(
            parameters, energies, temperature, reference
        ).kp_e_L_mol_s
    if route == "structural":
        parameter = _system()[2].parameter_sets[0]
        return replace(
            parameter,
            k_ref_value=rate,
            activation_energy_j_mol=activation,
            reference_temperature_k=reference,
        ).rate_constant(temperature)
    return float(
        batch_pseudo_first_order_screening(
            parameters,
            energies,
            temperatures_K=temperature,
            residence_times_s=0.0,
            active_site_mol_L=0.0,
            reference_temperature_K=reference,
        )["adjusted_propagation_rate_constants_L_mol_s"]["ethylene"]
    )


@pytest.mark.parametrize("route", ["scalar", "bundle", "structural", "batch"])
@pytest.mark.parametrize(
    "rate,temperature,reference",
    [
        (1.0e-300, 600.0, 300.0),
        (1.0e300, 300.0, 600.0),
    ],
)
def test_representable_product_survives_exponential_range_limits(
    route, rate, temperature, reference
):
    expected = _oracle(rate, ACTIVATION, temperature, reference)
    actual = _rate(route, rate, ACTIVATION, temperature, reference)
    assert math.isfinite(actual) and actual > 0.0
    assert actual == pytest.approx(expected, rel=5.0e-13, abs=0.0)


@pytest.mark.parametrize("route", ["scalar", "bundle", "structural", "batch"])
def test_unrepresentable_positive_rate_is_rejected_instead_of_stopped(route):
    with pytest.raises(ValueError, match="underflow"):
        _rate(route, 1.0, ACTIVATION, 300.0, 600.0)


@pytest.mark.parametrize("route", ["scalar", "bundle", "structural", "batch"])
def test_exact_zero_rate_remains_zero_at_large_positive_exponent(route):
    assert _rate(route, 0.0, ACTIVATION, 600.0, 300.0) == 0.0


@pytest.mark.parametrize("route", ["scalar", "bundle", "structural", "batch"])
def test_ordinary_temperature_scaling_matches_independent_oracle(route):
    expected = _oracle(2.5, 35000.0, 330.0, 300.0)
    assert _rate(route, 2.5, 35000.0, 330.0, 300.0) == pytest.approx(expected, rel=5.0e-15)


@pytest.mark.parametrize("route", ["scalar", "bundle", "structural", "batch"])
def test_representable_subnormal_product_is_preserved(route):
    activation = 30.0 * GAS_CONSTANT_J_MOL_K * 600.0
    expected = _oracle(1.0e-300, activation, 300.0, 600.0)
    actual = _rate(route, 1.0e-300, activation, 300.0, 600.0)
    assert actual > 0.0
    assert abs(actual - expected) <= math.ulp(expected)


def test_batch_recovery_preserves_broadcast_shape_and_zero_multipliers():
    rate = 1.0e300
    result = batch_pseudo_first_order_screening(
        EpdmKineticParameters(*(rate,) * 6),
        EpdmActivationEnergies(*(ACTIVATION,) * 6),
        temperatures_K=np.array([[300.0], [600.0]]),
        residence_times_s=0.0,
        active_site_mol_L=0.0,
        propagation_multipliers=np.array([0.0, 0.5, 1.0]),
        reference_temperature_K=600.0,
    )
    values = result["adjusted_propagation_rate_constants_L_mol_s"]["ethylene"]
    assert values.shape == (2, 3)
    assert np.array_equal(values[:, 0], np.zeros(2))
    expected = _oracle(rate, ACTIVATION, 300.0, 600.0)
    assert values[0, 1:] == pytest.approx([expected / 2.0, expected], rel=5.0e-13, abs=0.0)
    assert np.array_equal(values[1, 1:], np.array([rate / 2.0, rate]))


@pytest.mark.parametrize("recoverable", [False, True])
def test_structural_rhs_reports_rate_failure_or_keeps_the_recovered_reaction(recoverable):
    state, network, package = _system()
    reaction_id = "ACT_SPON:SITE-A"
    binding = package.binding(reaction_id)
    assert binding is not None
    rate = 1.0e300 if recoverable else 1.0
    package = replace(
        package,
        bindings=tuple(
            replace(item, enabled=item.reaction_id == reaction_id) for item in package.bindings
        ),
        parameter_sets=tuple(
            replace(
                item,
                k_ref_value=rate,
                activation_energy_j_mol=ACTIVATION,
                reference_temperature_k=600.0,
            )
            if item.parameter_set_id == binding.parameter_set_id
            else item
            for item in package.parameter_sets
        ),
    )
    vector = state.pack({"N_SITE_POTENTIAL:SITE-A": 1.0}, fill_missing=0.0)
    result = execute_structural_rhs(
        network,
        state,
        package,
        vector,
        temperature_k=300.0,
        volume_m3=1.0,
    )
    if recoverable:
        expected = _oracle(rate, ACTIVATION, 300.0, 600.0)
        assert result.decision == GateDecision.PASS
        assert result.rhs[state.index_of("N_SITE_POTENTIAL:SITE-A")] == pytest.approx(
            -expected,
            rel=5.0e-13,
            abs=0.0,
        )
    else:
        assert result.decision == GateDecision.FAIL
        assert result.reason_code == "A3_RATE_EVALUATION_FAIL"
        assert result.rhs is None
        assert any("underflow" in error for error in result.errors)


def test_structural_overflow_stays_inside_the_domain_error_contract():
    with pytest.raises(ContractValidationError, match="non-finite|overflow"):
        _rate("structural", 1.0e308, ACTIVATION, 600.0, 300.0)


@pytest.mark.parametrize(
    "rate,multiplier,temperature,reference",
    [
        (1.0e-300, 1.0e-300, 600.0, 300.0),
        (1.0e300, 1.0e300, 300.0, 600.0),
    ],
)
def test_batch_combines_multiplier_with_the_exponential_before_range_checks(
    rate, multiplier, temperature, reference
):
    result = batch_pseudo_first_order_screening(
        EpdmKineticParameters(*(rate,) * 6),
        EpdmActivationEnergies(*(ACTIVATION,) * 6),
        temperatures_K=temperature,
        residence_times_s=0.0,
        active_site_mol_L=0.0,
        propagation_multipliers=multiplier,
        reference_temperature_K=reference,
    )
    actual = float(result["adjusted_propagation_rate_constants_L_mol_s"]["ethylene"])
    with localcontext() as context:
        context.prec = 100
        exponent = (
            -Decimal.from_float(ACTIVATION)
            / Decimal.from_float(GAS_CONSTANT_J_MOL_K)
            * (1 / Decimal.from_float(temperature) - 1 / Decimal.from_float(reference))
        )
        expected = float(Decimal.from_float(rate) * Decimal.from_float(multiplier) * exponent.exp())
    assert actual > 0.0
    assert actual == pytest.approx(expected, rel=5.0e-13, abs=0.0)


@pytest.mark.parametrize("value", [True, "300", math.inf, math.nan, 0.0, -1.0, 10**1000])
def test_structural_temperature_errors_remain_domain_errors(value):
    parameter = _system()[2].parameter_sets[0]
    with pytest.raises(ContractValidationError):
        parameter.rate_constant(value)
