from __future__ import annotations

from fractions import Fraction

import numpy as np
import pytest

from skills.epdm.contracts import ContractValidationError, GateDecision
from skills.epdm.executable_rhs import (
    build_calculated_reference_rate_package,
    execute_structural_rhs,
)
from skills.epdm.reaction_network import build_reaction_network
from skills.epdm.state_generator import generate_state_definition


@pytest.fixture
def system():
    state = generate_state_definition(
        source_state_definition_id="TEMPERATURE-SCALAR-COMPATIBILITY",
        model_level=2,
        site_family_ids=("SITE-A",),
    )
    network = build_reaction_network(state)
    return state, network, build_calculated_reference_rate_package(network)


TEMPERATURES = (
    np.float16(300.0),
    np.float32(303.15),
    np.float64(303.15),
    np.int32(300),
    np.int64(300),
    np.uint64(300),
    Fraction(300, 1),
)


@pytest.mark.parametrize("temperature", TEMPERATURES)
def test_real_scalar_rate_constant_matches_float_converted_temperature(system, temperature):
    parameter = system[2].parameter_sets[0]
    assert parameter.rate_constant(temperature) == parameter.rate_constant(float(temperature))


@pytest.mark.parametrize("temperature", TEMPERATURES)
def test_real_scalar_keeps_structural_rhs_executable(system, temperature):
    state, network, package = system
    vector = state.pack({"N_SITE_POTENTIAL:SITE-A": 0.1}, fill_missing=0.0)
    actual = execute_structural_rhs(
        network,
        state,
        package,
        vector,
        temperature_k=temperature,
        volume_m3=1.0,
    )
    control = execute_structural_rhs(
        network,
        state,
        package,
        vector,
        temperature_k=float(temperature),
        volume_m3=1.0,
    )
    assert actual.decision == control.decision == GateDecision.PASS
    assert actual.reason_code == "A3_RHS_SOFTWARE_VERIFIED"
    assert actual.rhs == control.rhs
    assert actual.rates == control.rates


@pytest.mark.parametrize(
    "temperature", [True, np.bool_(True), "300", 300 + 0j, np.float32("nan"), np.float32("inf")]
)
def test_nonreal_or_nonfinite_temperature_still_fails_closed(system, temperature):
    parameter = system[2].parameter_sets[0]
    with pytest.raises(ContractValidationError):
        parameter.rate_constant(temperature)
