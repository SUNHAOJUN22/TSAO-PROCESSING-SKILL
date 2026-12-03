from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from .kinetics import (
    GAS_CONSTANT_J_MOL_K,
    EpdmActivationEnergies,
    EpdmKineticParameters,
    _positive_temperature,
)

ArrayInput = float | Sequence[float] | np.ndarray


def _finite_array(value: ArrayInput, label: str) -> np.ndarray:
    array = np.asarray(value, dtype=float)
    if array.size == 0 or not np.isfinite(array).all():
        raise ValueError(f"{label} must contain finite numeric values")
    return array


def _arrhenius_array(
    rate: float, activation: float, inverse_delta: np.ndarray, multiplier: np.ndarray
) -> np.ndarray:
    if rate == 0.0:
        return np.zeros_like(inverse_delta)
    active = multiplier > 0.0
    with np.errstate(over="ignore", under="ignore", invalid="ignore", divide="ignore"):
        exponent = (
            np.zeros_like(inverse_delta)
            if activation == 0.0
            else -(activation / GAS_CONSTANT_J_MOL_K) * inverse_delta
        )
        if np.any(active & ~np.isfinite(exponent)):
            raise ValueError("batch Arrhenius exponent became non-finite")
        values = rate * multiplier * np.exp(exponent)
        # Only the complete rate determines representability. This also
        # handles a multiplier product that over/underflows before exp rescales it.
        recover = active & (
            (exponent < -700.0) | (exponent > 700.0) | ~np.isfinite(values) | (values == 0.0)
        )
        if np.any(recover):
            values = np.array(values, copy=True)
            values[recover] = np.exp(np.log(rate) + np.log(multiplier[recover]) + exponent[recover])
        values = np.where(active, values, 0.0)
    if not np.isfinite(values).all():
        raise ValueError("batch Arrhenius-scaled rate became non-finite")
    if np.any(active & (values == 0.0)):
        raise ValueError(
            "positive batch Arrhenius-scaled rate underflows the nonzero floating-point range"
        )
    return values


def batch_pseudo_first_order_screening(
    parameters: EpdmKineticParameters,
    activation_energies: EpdmActivationEnergies,
    *,
    temperatures_K: ArrayInput,
    residence_times_s: ArrayInput,
    active_site_mol_L: ArrayInput,
    propagation_multipliers: ArrayInput = 1.0,
    reference_temperature_K: float = 298.15,
) -> dict[str, Any]:
    """Broadcast a reference EPDM screening model over independent scenarios.

    Every input array follows NumPy broadcasting rules. The returned numerical
    fields are ndarrays with the common broadcast shape. This is a transparent
    screening calculation, not calibrated kinetics or an industrial setpoint.
    """

    validated_parameters = parameters.validated()
    validated_energies = activation_energies.validated()
    reference_temperature = _positive_temperature(reference_temperature_K, "reference temperature")
    temperature = _finite_array(temperatures_K, "temperatures_K")
    residence = _finite_array(residence_times_s, "residence_times_s")
    active_site = _finite_array(active_site_mol_L, "active_site_mol_L")
    multiplier = _finite_array(propagation_multipliers, "propagation_multipliers")
    try:
        temperature, residence, active_site, multiplier = np.broadcast_arrays(
            temperature, residence, active_site, multiplier
        )
    except ValueError as exc:
        raise ValueError("batch scenario inputs are not broadcast-compatible") from exc
    if np.any(temperature <= 0):
        raise ValueError("temperatures_K must be positive")
    if np.any(residence < 0):
        raise ValueError("residence_times_s must be non-negative")
    if np.any(active_site < 0):
        raise ValueError("active_site_mol_L must be non-negative")
    if np.any(multiplier < 0):
        raise ValueError("propagation_multipliers must be non-negative")

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        inverse_delta = np.where(
            temperature == reference_temperature,
            0.0,
            1.0 / temperature - 1.0 / reference_temperature,
        )
    try:
        with np.errstate(over="raise", invalid="raise"):
            kp_e = _arrhenius_array(
                validated_parameters.kp_e_L_mol_s,
                validated_energies.kp_e_J_mol,
                inverse_delta,
                multiplier,
            )
            kp_p = _arrhenius_array(
                validated_parameters.kp_p_L_mol_s,
                validated_energies.kp_p_J_mol,
                inverse_delta,
                multiplier,
            )
            kp_d = _arrhenius_array(
                validated_parameters.kp_d_L_mol_s,
                validated_energies.kp_d_J_mol,
                inverse_delta,
                multiplier,
            )
            exposure = active_site * residence
            conversion_e = -np.expm1(-kp_e * exposure)
            conversion_p = -np.expm1(-kp_p * exposure)
            conversion_d = -np.expm1(-kp_d * exposure)
    except FloatingPointError as exc:
        raise ValueError("batch Arrhenius screening overflowed or became invalid") from exc

    return {
        "status": "CALCULATED_REFERENCE_ONLY",
        "shape": list(temperature.shape),
        "scenario_count": int(temperature.size),
        "temperature_K": temperature,
        "residence_time_s": residence,
        "active_site_mol_L": active_site,
        "propagation_multiplier": multiplier,
        "adjusted_propagation_rate_constants_L_mol_s": {
            "ethylene": kp_e,
            "propylene": kp_p,
            "diene": kp_d,
        },
        "conversions": {
            "ethylene": conversion_e,
            "propylene": conversion_p,
            "diene": conversion_d,
        },
        "scientific_technical_approval": "NOT_EVALUATED",
        "engineering_design_approval": "NOT_EVALUATED",
        "industrial_performance_guarantee": "NOT_EVALUATED",
    }
