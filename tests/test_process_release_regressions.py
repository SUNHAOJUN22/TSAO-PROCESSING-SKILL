"""Regression cases for the public process and package audit paths."""

from __future__ import annotations

import json
import math
from fractions import Fraction

import pytest

from skills.poe.core import audit_process_package, qualify_property_method, validate_process_case
from skills.poe.material_balance import check_component_rows, evaluate_material_balance
from skills.poe.tests.test_material_balance_v2 import base_case, csv_rows, quantity
from skills.poe.tests.test_poe_alpha6_p0 import qualified_property, valid_case
from skills.poe.tests.test_poe_alpha6_package import build_manifested_package
from skills.poe.tests.test_property_runtime_contract import _write_record_with_current_integrity
from tests.test_process_arithmetic_performance_guards import unchanged_stream_package
from tsao.cli import main
from tsao.process_general import recycle_impurity_steady_state
from tsao.process_package import validate_process_package


def dimensioned_case():
    case = base_case()
    case.update(
        property_method=dict(
            qualified_property(), components=["A", "B"], composition_domain={"A": [0.0, 1.0]}
        ),
        convergence=True,
        source_asset_sha256=["a" * 64],
        acceptance_criteria=["component closure"],
    )
    return case


def test_dimensioned_balance_reaches_full_manifested_package(tmp_path):
    root = tmp_path / "package"
    build_manifested_package(root)
    case = dimensioned_case()
    _write_record_with_current_integrity(root, "property_method", case["property_method"])
    _write_record_with_current_integrity(root, "process_case", case)
    assert audit_process_package(root)["status"] == "PASS"
    assert validate_process_case(case)["metrics"]["material_balance"]["canonical_unit"] == "kg/s"
    case["streams"][1]["composition"] = {"B": 1.0}
    _write_record_with_current_integrity(root, "process_case", case)
    failed = audit_process_package(root)
    assert failed["status"] == "FAIL"
    assert any("COMPONENT_BALANCE_NOT_CLOSED" in err for err in failed["errors"])
    assert not any("mismatch" in err for err in failed["errors"])


@pytest.mark.parametrize(
    "damage", ["duplicate_units", "two_tolerances", "unknown_node", "reserved_id", "bypass"]
)
def test_invalid_v2_contracts_cannot_pass_via_either_entry(damage):
    case = dimensioned_case()
    if damage == "duplicate_units":
        case["streams"][0]["flow_kg_h"] = 0.0
    if damage == "two_tolerances":
        case["balance"]["absolute_tolerances"] = case["balance"]["reference_scales"]
    if damage == "unknown_node":
        case["streams"][0]["to"] = "UNKNOWN"
    if damage == "reserved_id":
        case["equipment"].append({"equipment_id": "EXTERNAL", "type": "tank"})
    if damage == "bypass":
        case["streams"] = [dict(case["streams"][0], to="LOSS")]
    for audit in (evaluate_material_balance, validate_process_case):
        result = audit(case)
        assert result["status"] == "FAIL" and not result["pass"]
        assert result["errors"]
        json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("mode", ["steady", "dynamic"])
def test_trace_component_survives_large_stream_cancellation(mode):
    case = dimensioned_case()
    case["mode"] = mode
    case["balance"].update(relative_tolerance=0.0, absolute_tolerance=quantity(0.0, "kg/s", "mass"))
    for stream in case["streams"]:
        stream["flow"] = quantity(1000.0, "kg/s", "mass")
    case["streams"].append(
        dict(case["streams"][0], stream_id="TRACE", flow=quantity(1e-14, "kg/s", "mass"))
    )
    for order in (case["streams"], case["streams"][::-1]):
        report = evaluate_material_balance(dict(case, streams=order))
        assert report["status"] == "FAIL"
        assert report["components"][0]["residual"] == -1e-14
        assert report["total"]["residual"] == -1e-14
    if mode == "dynamic":
        case["accumulation"]["A"] = quantity(1e-14, "kg/s", "mass")
        assert evaluate_material_balance(case)["status"] == "PASS"


def test_csv_total_cannot_round_away_component_error():
    rows = csv_rows()
    rows[0].update({"in": "1000", "out": "1000", "time_unit": "s"})
    rows[1].update(
        {
            "in": "1e-14",
            "out": "0",
            "quantity_unit": "kg",
            "absolute_tolerance": "0",
            "relative_tolerance": "0",
        }
    )
    result = check_component_rows(rows)
    assert result["total"]["residual"] == -1e-14


def test_generic_cli_uses_signed_streams_for_all_three_residuals(tmp_path, capsys):
    package = unchanged_stream_package()
    for stream in package["streams"]:
        stream.update(total_mass_kg_h=1000.0, enthalpy_kW=1000.0)
    package["streams"].append(
        dict(package["streams"][0], stream_id="TRACE", total_mass_kg_h=1e-14, enthalpy_kW=1e-14)
    )
    package["equipment"][0]["inlet_stream_ids"].append("TRACE")
    package["tolerances"] = {"mass_relative": 0.0, "energy_relative": 0.0}
    path = tmp_path / "process.json"
    path.write_text(json.dumps(package), encoding="utf-8")
    assert main(["package", "audit", "--file", str(path)]) == 2
    result = json.loads(capsys.readouterr().out)
    for term in ("mass", "component", "energy"):
        assert result["metrics"][f"max_{term}_balance_relative_error"] == 1e-14 / 1000
    assert result["status"] == "FAIL"


@pytest.mark.parametrize("status", ["RETRACTED", "SUPERSEDED", "HOLD", "REPORTED", "CALCULATED"])
def test_qualified_acceptance_cannot_mask_unqualified_stream_evidence(status):
    package = unchanged_stream_package()
    package["evidence_ledger"].append(
        dict(package["evidence_ledger"][0], evidence_id="ALT", status=status)
    )
    assert validate_process_package(package)["status"] == "PASS"
    package["streams"][0]["evidence_ids"] = ["ALT"]
    result = validate_process_package(package)
    assert result["status"] == ("FAIL" if status in ("RETRACTED", "SUPERSEDED") else "HOLD")
    assert "STREAM_EVIDENCE_NOT_QUALIFIED" in result["reason_codes"]


@pytest.mark.parametrize("bad", [False, 2, " ", []])
def test_design_basis_version_is_required_text(bad):
    package = unchanged_stream_package()
    package["design_basis"]["basis_version"] = bad
    assert validate_process_package(package)["status"] == "FAIL"


@pytest.mark.parametrize("target", ["EXTERNAL", "EMISSION", "LOSS", [], {}])
def test_external_passthrough_and_malformed_endpoints_fail(target):
    case = valid_case()
    case["streams"] = [dict(case["streams"][0], to=target)]
    assert validate_process_case(case)["status"] == "FAIL"


def test_legacy_feed_trace_is_not_lost():
    case = valid_case()
    case["streams"].append(dict(case["streams"][0], stream_id="TRACE", flow_kg_h=1e-16))
    case["mass_balance_tolerance_fraction"] = 0.0
    result = validate_process_case(case)
    assert result["status"] == "HOLD"
    assert result["metrics"]["mass_balance_residual_fraction"] == 1e-16 / 100.0


def test_property_method_must_cover_case_even_if_query_omits_component():
    case = valid_case()
    case["components"].append("unqualified")
    case["streams"][0]["composition"] = {"unqualified": 0.2, "solvent": 0.8}
    assert validate_process_case(case)["status"] == "HOLD"


@pytest.mark.parametrize(
    ("composition", "expected"),
    [
        ({"ethylene": 0.9, "solvent": 0.1}, "HOLD"),
        ({"ethylene": 0.5, "solvent": 0.5}, "PASS"),
        ({"ethylene": 0.2, "solvent": 0.7}, "FAIL"),
        ({"ethylene": 0.2, "solvent": True}, "FAIL"),
        ({"ethylene": 0.2, "unknown": 0.8}, "HOLD"),
        ({}, "FAIL"),
    ],
)
def test_explicit_property_query_composition(composition, expected):
    result = qualify_property_method(qualified_property(), {"composition": composition})
    assert result["status"] == expected


@pytest.mark.parametrize("record", ["acceptance", "requirement_trace"])
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("FAIL", "FAIL"),
        ("HOLD", "HOLD"),
        ("NOT_EVALUATED", "HOLD"),
        ("UNKNOWN", "FAIL"),
        ([], "FAIL"),
    ],
)
def test_package_decisions_survive_matching_digests(tmp_path, record, status, expected):
    root = tmp_path / "case"
    build_manifested_package(root)
    data = json.loads((root / f"{record}.json").read_text(encoding="utf-8"))
    if record == "acceptance":
        data["result"] = status
    else:
        data["requirements"][0]["status"] = status
    _write_record_with_current_integrity(root, record, data)
    result = audit_process_package(root)
    assert result["status"] == expected
    assert not any("mismatch" in error for error in result["errors"])


def test_recycle_impurity_keeps_purge_at_high_recycle():
    recycle = math.nextafter(1.0, 0.0)
    purge = 2**-55
    exact = 1 / (1 - Fraction(recycle) * (1 - Fraction(purge)))
    assert recycle_impurity_steady_state(1.0, recycle, purge) == float(exact)


def test_molar_case_keeps_units_and_dynamic_case_includes_accumulation():
    case = dimensioned_case()
    case["balance_basis"] = "molar"
    case["accumulation"] = {key: quantity(0, "mol/s", "molar") for key in "AB"}
    case["balance"].update(
        absolute_tolerance=quantity(1e-10, "mol/s", "molar"),
        reference_scales={key: quantity(1, "mol/s", "molar") for key in "AB"},
    )
    for stream in case["streams"]:
        stream.update(flow=quantity(1, "mol/s", "molar"), composition_basis="mole_fraction")
    result = validate_process_case(case)
    assert result["status"] == "PASS"
    assert result["metrics"]["material_balance"]["canonical_unit"] == "mol/s"
    assert "external_feed_kg_h" not in result["metrics"]
    case.update(
        mode="dynamic",
        controllers=[{}],
        valves=[{}],
        volumes=[{"m3": 1.0}],
        initial_conditions={"R-1.temperature_K": 370.0},
        disturbances=[{"feed": 0.1}],
        dynamic_assets=["reference"],
    )
    case["balance"].pop("steady_state_declared")
    case["streams"][1]["flow"]["value"] = 0.75
    assert validate_process_case(case)["status"] == "FAIL"
    case["accumulation"]["A"]["value"] = 0.25
    assert validate_process_case(case)["status"] == "PASS"


@pytest.mark.parametrize("direction", [1.0, -1.0])
def test_reaction_order_cannot_erase_a_net_rate(direction):
    case = dimensioned_case()
    case["molecular_weights_g_mol"] = {"A": 1000.0, "B": 1000.0}
    case["reactions"] = [
        {
            "reaction_id": f"R{i}",
            "extent": quantity(abs(rate), "mol/s", "molar"),
            "stoichiometry": {"A": math.copysign(1.0, rate), "B": -math.copysign(1.0, rate)},
        }
        for i, rate in enumerate([2.0**54, direction, -(2.0**54)])
    ]
    for order in (case["reactions"], case["reactions"][::-1]):
        report = evaluate_material_balance(dict(case, reactions=order))
        assert report["status"] == "FAIL"
        assert report["components"][0]["residual"] == -direction
        assert report["components"][1]["residual"] == direction
        assert report["total"]["residual"] == 0.0


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"validation_status": "FAIL"}, "FAIL"),
        ({"validation_status": "HOLD"}, "HOLD"),
        ({"validation_status": "NOT_EVALUATED"}, "HOLD"),
        ({"validation_status": []}, "FAIL"),
        ({"execution_status": {}}, "FAIL"),
        ({"model_type": []}, "FAIL"),
        ({"approver": True}, "FAIL"),
        ({"approver": " "}, "FAIL"),
        ({"evidence_ids": ["MISSING"]}, "FAIL"),
        ({"evidence_ids": [False]}, "FAIL"),
        ({"source_path": "."}, "FAIL"),
        (None, "HOLD"),
    ],
)
def test_model_passport_reaches_package_decision(tmp_path, change, status):
    root = tmp_path / "case"
    build_manifested_package(root)
    passports = json.loads((root / "model_passports.json").read_text(encoding="utf-8"))
    if change is None:
        passports["models"].clear()
    else:
        passports["models"][0].update(change)
    _write_record_with_current_integrity(root, "model_passports", passports)
    result = audit_process_package(root)
    assert result["status"] == status
    assert not any("mismatch" in error for error in result["errors"])
