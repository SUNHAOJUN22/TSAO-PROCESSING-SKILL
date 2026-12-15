# TSAO Process Intelligence OS

[简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Balance example](#balance-example) · [Verification](#verification) · [Equations](#equations) · [Diagram index](#diagram-index)

TSAO checks material and energy balances, runs polymer process reference models, and traces an engineering decision back to its inputs. Use it from Python or the command line when reviewing a flowsheet, comparing reactor assumptions, or preparing a process package.

A unit takes in **100 kg/h** and sends out **100 kg/h**. One component loses 1 kg/h while another gains 1 kg/h. The total closes. The [worked example](#balance-example) shows how to find both discrepancies and interpret the result.

> **Release status · 0.1.0-alpha.15**
>
> Use an authorized checkout of `main` for research and software verification. The [distribution policy](tsao/distribution_policy.py) blocks public wheels, source distributions and source snapshots while historical metadata remains controlled. The software does not operate plant equipment or grant engineering approval.

## Quick start

Run the following commands from the repository root. The [CI matrix](.github/workflows/ci.yml) covers Python 3.11–3.14 on Windows and Ubuntu. Use a standard virtual environment with **no inherited system site packages**. The examples run directly from the checkout.

**Linux · Bash**

```bash
python -m venv ../tsao-venv
source ../tsao-venv/bin/activate
```

**Windows · PowerShell**

```powershell
python -m venv ../tsao-venv
..\tsao-venv\Scripts\Activate.ps1
```

**Both platforms** · Verify and install the pinned dependencies, then run the first-order reactor example.

```bash
python scripts/verify_dependency_lock.py requirements.lock --pyproject pyproject.toml
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python -m tsao.cli poe reference-demo
```

At $k=0.2$ s⁻¹ and a total residence time of 5 s, the [ideal reactor models](skills/poe/reactors.py) return the following conversion fractions. The status is `CALCULATED_REFERENCE_ONLY`.

| Reactor | JSON field | Expected value |
|---|---|---:|
| One continuously stirred tank | `CSTR` | 0.500000 |
| Two equal stirred tanks in series | `reactors.two_cstr_conversion` | 0.555556 |
| Plug flow | `PFR` | 0.632121 |

These values compare ideal mixing assumptions at the same residence time. A plant prediction requires independently validated kinetics and operating data.

## Balance example

Assume a steady unit with no reaction or accumulation. Save the following synthetic data as `balance.csv` one directory above the repository. Keep the column order and use UTF-8.

```csv
component,quantity_basis,quantity_unit,time_unit,in,out,generation,consumption,accumulation,absolute_tolerance,relative_tolerance,reference_scale
ethylene,mass,kg,h,20,19,0,0,0,0.001,0.0001,20
solvent,mass,kg,h,80,81,0,0,0,0.001,0.0001,80
```

```bash
python skills/polymer-general/scripts/check_balance.py ../balance.csv
```

**Expected result** · Exit code `2` and `status=FAIL`. The output reports `total_balance_pass=true` and lists both `ethylene` and `solvent` in `failed_components`. In this CSV convention the residual is outlet minus inlet when reaction and accumulation vanish.

| Component | In → out (kg/h) | Residual (kg/s) | Allowed magnitude (kg/s) |
|---|---:|---:|---:|
| Ethylene | 20 → 19 | −2.778 × 10⁻⁴ | 8.333 × 10⁻⁷ |
| Solvent | 80 → 81 | +2.778 × 10⁻⁴ | 2.500 × 10⁻⁶ |

For a passing control, set the two `out` values to `20` and `80` in a copy of this example and rerun the command on that copy. Expect exit code `0` and `status=PASS`. For measured data, check the sampling period, component assignments, assay basis and omitted reaction or inventory terms before changing any records.

## Choose a workflow

| Task | Entry point | What to inspect |
|---|---|---|
| Review equipment and streams | [process-general](tsao/process_package.py) · [JSON structure](tsao/data/process_package.schema.json) | Connections, mass and enthalpy residuals, reaction basis, cited evidence |
| Check a polymer balance table | [polymer-general](skills/polymer-general/scripts/check_balance.py) | Units, per-component tolerances and total closure |
| Check a POE case or package | [Case API](skills/poe/qualification.py) · [v2 schema](skills/poe/schemas/process_case.schema.json) · [Package audit](skills/poe/package_audit.py) | Material balance, property domain, model validation and file digests |
| Study ethylene–propylene–diene rubber (EPDM) | [Input loader](skills/epdm/canonical_loader.py) · [Reaction network](skills/epdm/reaction_network.py) · [Integrator](skills/epdm/numerical_integration.py) | State identities, rate bindings, conservation and integration error |
| Fit a polyolefin elastomer (POE) model | [Kinetics](skills/poe/kinetics.py) · [Estimation](skills/poe/estimation.py) | RK4 trajectories, bounded rate fit, information and optimization gap |

<details>
<summary>Create a project and review a process package</summary>

```bash
python -m tsao.cli init --brief examples/generic-process/brief.yaml --out work/demo
python -m tsao.cli audit project --root work/demo
python -m tsao.cli package template --family generic
```

The [sample brief](examples/generic-process/brief.yaml) produces a project manifest and a governance directory. Choose an empty output location for each new project. Project audit checks the record structure. The last command prints a separate JSON template. Save that output as UTF-8 in `work/package.json` and run the following check.

```bash
python -m tsao.cli package audit --file work/package.json
```

An untouched template returns `HOLD` with exit code `2`. Its `METADATA_ONLY` profile leaves `balance_status=NOT_EVALUATED`. To audit a steady process, provide a design basis, connected equipment and streams, explicit incoming and outgoing boundaries, evidence and approvals, then select `STEADY_PROCESS`. Inspect `declared_status`, `evaluated_status`, `reason_codes` and `metrics`. The generic auditor returns `2` for both `FAIL` and `HOLD`.

</details>

<details>
<summary>Validate an EPDM input and run a separate integration check</summary>

```bash
python -m tsao.cli epdm validate-v2 --file skills/epdm/fixtures/v2_phase_a2_reference_project.json
python -m tsao.cli epdm canonicalize --file skills/epdm/fixtures/v2_phase_a2_reference_project.json --out work/canonical.json
python -m tsao.cli epdm qualify-acceptance --load-samples 7 --output work/epdm-check.json
```

The first two commands validate the A2 input and write its normalized manifest. The third uses the [A1 reference input](skills/epdm/fixtures/v2_phase_a1_reference_project.json) to run the [software acceptance calculation](skills/epdm/acceptance.py). It checks 20 states and 41 reaction bindings, then isolates one activation reaction for comparison with an analytical solution. Inspect `checks`, `metrics.analytic_absolute_error` and `integration.maximum_conservation_residual`. This test does not calibrate all 41 rates.

![EPDM process model and evidence flow](docs/assets/atlas-v2/architecture-en.svg)

For an experiment, derive liquid-phase ethylene, propylene and ENB concentrations from measured conditions and a component-specific phase-equilibrium or solubility model valid at that temperature. Feed fractions, dissolved concentrations and polymer incorporation are distinct quantities. Record pressure, fugacity or activity as applicable. For batch and semibatch runs, retain the time history or identify initial and final conditions. An unsupported correlation or missing measurement remains `HOLD`.

</details>

<details>
<summary>Check a POE process record and its evidence</summary>

Pass a [v2 case](skills/poe/schemas/process_case.schema.json) to `skills.poe.core.validate_process_case`. Read `metrics.material_balance` for per-component results. A complete package also requires a manifest, deliverables, record digests, evidence and model passports. The [end-to-end example](tests/test_process_release_regressions.py) tests both a valid package and a composition swap at equal throughput.

Use `property_query.composition` for fractions on the same basis as the method’s `composition_domain`. Omitted species count as zero. The fractions must sum to 1 within 10⁻⁹. Out-of-domain queries or process components outside the method’s scope give `HOLD`. Keep v2 `flow` separate from legacy `flow_kg_h`.

The [decision evaluator](skills/poe/acceptance_status.py) distinguishes software checks from engineering and HSE decisions. Each decision requires qualified evidence, `decision_use=true`, a named reviewer and an accessible relative artifact path with a matching SHA-256. A digest establishes file identity. Reviewers remain responsible for measurement validity and authorization.

</details>

## Verification

Check the source identity, inventory and regression suite from a clean checkout. The full test runner removes generated `build/`, `dist/`, `wheelhouse/` and top-level `*.egg-info` directories before starting.

```bash
python -m tsao.cli doctor --root . --profile core
python -m tsao.skillpacks --root .
python -m pytest tests/test_process_release_regressions.py
python scripts/run_ci.py
```

| Check | How to interpret it |
|---|---|
| `doctor` | Inspect `checks.provenance` if a file is missing or changed. Compare against the checkout before updating a manifest. |
| `skillpacks` | Expect `process-general`, `epdm`, `poe` and `polymer-general` in `subskills`. |
| [Full suite](scripts/run_ci.py) | See `reports/runtime/CI_RESULTS.json`. The combined statement and branch coverage threshold is 75% for `skills.poe`, `skills.epdm`, `tsao.process_package` and `tsao.skillpacks`, excluding the two specialist script directories. |
| `PASS_WITH_EXTERNAL_HOLDS` | Reference calculations passed. Check outstanding external model validations before using the result for engineering. |

A passing software check applies only to the tested revision and environment. Keep the Git commit and original reports. Plant model calibration, process safety, equipment design, operating approval and customer acceptance require independent evidence.

<details>
<summary>Check public distribution eligibility without building an artifact</summary>

```bash
python -m tsao.distribution_policy --registry-root skills/poe/data --surface wheel --surface sdist --surface source-snapshot --inventory-out work/distribution.json
```

The current check returns `BLOCKED_CONTROLLED_METADATA_CLASSIFICATION` with exit code `2`. The output is a classification summary. Public distribution remains blocked pending the owner’s legal, intellectual property and security review. See [distribution tests](tests/test_distribution_containment_v20.py) and [license notices](NOTICE.md).

</details>

## Equations

<details>
<summary>Stream composition, mass and energy balances</summary>

The [generic auditor](tsao/process_package.py) uses kg/h for mass flow and kW for enthalpy flow and duty. Stream endpoints must agree with equipment ports. Each connection appears once per applicable port. The mass fractions obey

$$
0\le w_i\le1,\qquad \left|\sum_iw_i-1\right|\le\varepsilon_w,
\qquad \dot m_i=\dot m\,w_i.
$$

At steady state the component source and sink terms require a declared reaction basis.

$$
r_m=\sum_{in}\dot m-\sum_{out}\dot m,
\qquad
r_i=\sum_{in}\dot m_i+G_i-\sum_{out}\dot m_i-C_i.
$$

$$
e_m=\frac{|r_m|}{\max(|\dot m_{in}|,|\dot m_{out}|,1)},
\qquad
e_i=\frac{|r_i|}{\max(\dot m_{i,in}+G_i,\dot m_{i,out}+C_i,1)}.
$$

$$
r_H=\sum_{in}\dot H+Q-\sum_{out}\dot H,
\qquad
e_H=\frac{|r_H|}{\max(|\dot H_{in}|+|Q|,|\dot H_{out}|,1)}.
$$

Positive duty adds heat. The scaling floors are 1 kg/h and 1 kW in the respective equations. The enthalpy convention omits kinetic and potential energy unless the supplied terms already include them.

</details>

<details>
<summary>POE mass and molar basis, reaction terms and tolerances</summary>

The [v2 balance](skills/poe/material_balance.py) requires `{value, unit, basis}`. Canonical rates use kg/s or mol/s. Conversion between bases requires each relevant molecular weight in g/mol.

$$
\dot n_i=\frac{1000\dot m_i}{M_i},\qquad
\dot m_i=\frac{M_i\dot n_i}{1000}.
$$

On the mass basis the first equation checks stoichiometry against the supplied molar masses. Elemental conservation requires a separate chemical check. The second equation gives the molar source rate.

$$
\sum_i\nu_{ij}M_i\approx0,
\qquad R_i=\sum_j\nu_{ij}\dot\xi_j.
$$

The CSV and v2 APIs use accumulation minus net input. Each component must meet its own limit. The absolute tolerance has flow units, the relative tolerance is dimensionless and the reference scale is positive. Steady cases must declare zero accumulation. Dynamic cases supply accumulation for every component.

$$
r_i=\dot N_{i,acc}-(F_{i,in}-F_{i,out}+G_i-C_i),
\qquad |r_i|\le a_i+r\,s_i.
$$

The [legacy case check](skills/poe/qualification.py) compares external mass flows. Excess residual gives `HOLD`. A nonrepresentable total or residual gives `FAIL`.

$$
e_{case}=\frac{|F_{external}-P_{external}-L_{declared}|}{F_{external}},
\qquad F_{external}>0.
$$

</details>

<details>
<summary>EPDM time stepping and POE rate fitting</summary>

EPDM uses a Dormand–Prince 5(4) pair. The largest scaled component error governs step acceptance together with state validity, nonnegativity and conservation. Exhausting a time or step budget may give `HOLD`.

$$
e=\max_i\frac{|y_i^{(5)}-y_i^{(4)}|}
{a+r\max(|y_{n,i}|,|y_i^{(5)}|)}\le1.
$$

The POE reference trajectory uses classical RK4.

$$
y_{n+1}=y_n+\frac{h}{6}(k_1+2k_2+2k_3+k_4).
$$

The single-rate fit takes time in seconds and rate in s⁻¹. Conversion is dimensionless.

$$
X(t;k)=1-e^{-kt}=-\operatorname{expm1}(-kt),\qquad
J(k)=\sum_i w_i[X(t_i;k)-X_i]^2,
\quad k_{min}\le k\le k_{max}.
$$

$$
J'(k)=2\sum_i w_i t_i e^{-kt_i}[X(t_i;k)-X_i]
$$

The objective can have several local minima. Golden-section search supplies a candidate. A sufficiently small gap to the zero lower bound certifies it directly. Otherwise, the branch-and-bound algorithm combines monotone prediction intervals with a Taylor bound. Defaults are a gap of 10⁻¹² times total weight and at most 96 splits. An unresolved gap produces `HOLD` and a provisional candidate. The bound includes floating-point padding. A formal interval proof would require additional analysis.

$$
S_i=t_i e^{-kt_i},\qquad I=\sum_iw_iS_i^2.
$$

Local information depends on observations, model and threshold. An unrepresentable information value gives `null` and holds identifiability. Even a converged fit needs independent validation to support a mechanism.

</details>

<details>
<summary>Numerical limits, reference calculations and input integrity</summary>

The [numeric checks](tsao/numeric_contract.py) reject overflow and nonzero flows lost to underflow. The [JSON reader](tsao/json_contract.py) rejects duplicate keys, nonfinite values and decimal underflow. Where a result cannot be represented, the audited path reports failure and direct numerical helpers raise `ValueError`.

$$
\operatorname{isfinite}(x_{input})\ \not\Rightarrow\
\operatorname{isfinite}\!\left(\sum_i x_i\right).
$$

The [reference functions](tsao/process_general.py) compute availability, stirred-tank conversion and Faradaic efficiency. Current, time and electron count must be positive. The efficiency check rejects values above $1+10^{-9}$.

$$
A=\frac{\mathrm{MTBF}}{\mathrm{MTBF}+\mathrm{MTTR}},\qquad
X_{CSTR}=\frac{k\tau}{1+k\tau},\qquad
\eta_F=\frac{n z F}{I t},\quad F=96485.33212\ \mathrm{C\,mol^{-1}}.
$$

The [MAPE helper](tsao/contracts_v17.py) excludes zero observations. It returns a fraction, so 0.1 means 10%. When every observation is zero it returns `None`.

$$
I=\{i:y_i\ne0\},\qquad
\mathrm{MAPE}_{fraction}=\frac{1}{|I|}\sum_{i\in I}\left|\frac{y_i-\hat y_i}{y_i}\right|.
$$

The compatibility balance floors remain 10⁻³⁰ for v16 and 1 for v17. [Source verification](tsao/provenance.py) rereads the files under the audited root, checks canonical byte counts and hashes, and rejects paths that escape the root. See [numerical tests](tests/test_public_numeric_boundaries.py) and [path tests](tests/test_provenance_path_equivalence.py).

</details>

<details>
<summary>Historical performance reference · alpha.11</summary>

This [archived comparison](reports/PERFORMANCE_COMPARISON_ALPHA11.json) applies only to the measured revisions. The current CI workflow compares its configured baselines on the same runner.

<!-- PERFORMANCE_RESULTS_START -->
| Workload | Baseline median | Optimized median | Ratio | Peak memory | Parity |
|---|---:|---:|---:|---:|---|
| EPDM three-level model, 64 site families | 129.96 µs | 131.24 µs | 0.99× | 37.23 KiB | exact |
| EPDM three-level model, 512 site families | 937.65 µs | 946.63 µs | 0.99× | 276.29 KiB | exact |
| EPDM semibatch material-energy step | 13.24 µs | 14.34 µs | 0.92× | 3.12 KiB | exact |
| EPDM semibatch trajectory, 10,000 public steps | 129.11 ms | 142.58 ms | 0.91× | 4.35 MiB | exact |
| EPDM screening, 1,000 scalar scenarios | 13.50 ms | 13.61 ms | 0.99× | 566.29 KiB | exact |
| POE RK4, 400 steps | 13.93 ms | 6.64 ms | 2.10× | 303.02 KiB | exact |
| POE RK4, 10,000 steps | 345.90 ms | 165.92 ms | 2.08× | 7.26 MiB | exact |
| POE finite-difference Jacobian, 8 × 200 | 503.52 µs | 493.41 µs | 1.02× | 33.92 KiB | exact |
| POE one-parameter fit, 401 points | 1.00 ms | 1.01 ms | 0.99× | 31.07 KiB | exact |
| POE dynamic response, 10,000 points | 241.69 µs | 241.34 µs | 1.00× | 569.67 KiB | exact |
| Universal process package, 500 equipment items | 4.43 ms | 4.38 ms | 1.01× | 179.53 KiB | exact |
| Universal process package, 5,000 equipment items | 44.28 ms | 44.12 ms | 1.00× | 1.95 MiB | exact |
| Source identity, 300 files build + verify | 25.91 ms | 24.80 ms | 1.04× | 424.10 KiB | exact |
| Source identity, 3,000 files build + verify | 228.88 ms | 229.13 ms | 1.00× | 1.68 MiB | exact |
| Repository Doctor, core profile | 126.28 ms | 129.83 ms | 0.97× | 1.29 MiB | tolerance / semantic |
| Four-Skill inventory | 5.95 ms | 6.35 ms | 0.94× | 137.26 KiB | tolerance / semantic |
| Wheel content verification | 2.93 ms | 3.13 ms | 0.94× | 593.27 KiB | tolerance / semantic |
| EPDM screening, 1,000 broadcast scenarios | 13.50 ms | 1.41 ms | 9.56× | 613.93 KiB | tolerance / semantic |
| EPDM semibatch trajectory, once-validated 10,000 steps | 129.11 ms | 47.21 ms | 2.73× | 4.35 MiB | exact |
| POE RK4 terminal-only, 10,000 steps | 345.90 ms | 143.77 ms | 2.41× | 5.59 KiB | tolerance / semantic |

| Scale pair | Normalized time ratio | Limit | Gate |
|---|---:|---:|---|
| EPDM three-level model, 64 site families → EPDM three-level model, 512 site families | 0.902 | 1.25 | PASS |
| Universal process package, 500 equipment items → Universal process package, 5,000 equipment items | 1.006 | 1.25 | PASS |
| Source identity, 300 files build + verify → Source identity, 3,000 files build + verify | 0.924 | 1.25 | PASS |
<!-- PERFORMANCE_RESULTS_END -->

</details>

## Diagram index

[Architecture](ARCHITECTURE.md) · [Capabilities](docs/CAPABILITY_MATRIX.md) · [Evidence policy](docs/EVIDENCE_POLICY.md) · [Visual guide](docs/README_VISUAL_SYSTEM.md) · [License](LICENSE)

The diagrams describe methods and design concepts. They do not report measurements or confirm external execution.

<details>
<summary>Process packages and equipment</summary>

![Process research concept illustration](docs/assets/vision-en.png)

![Tsao Process Intelligence Os](docs/assets/readme/tsao-process-intelligence-os.svg)

![Process Package Architecture](docs/assets/readme/process-package-architecture.svg)

![Process Package Data Model](docs/assets/readme/process-package-data-model.svg)

![Universal Process Package](docs/assets/readme/universal-process-package.svg)

![Recovery Recycle Risk Loop](docs/assets/readme/recovery-recycle-risk-loop.svg)

![Control Safety Cause Effect](docs/assets/readme/control-safety-cause-effect.svg)

![Simulation Integration Contract](docs/assets/readme/simulation-integration-contract.svg)

</details>

<details>
<summary>EPDM models and experiments</summary>

![EPDM Process Flowsheet](docs/assets/readme/epdm-process-flowsheet.svg)

![EPDM Reactor Mode Map](docs/assets/readme/epdm-reactor-mode-map.svg)

![EPDM Catalyst Kinetics Network](docs/assets/readme/epdm-catalyst-kinetics-network.svg)

![EPDM Three Level Models](docs/assets/readme/epdm-three-level-models.svg)

![EPDM Multiscale Chain](docs/assets/readme/epdm-multiscale-chain.svg)

![EPDM Identifiability Uncertainty](docs/assets/readme/epdm-identifiability-uncertainty.svg)

![EPDM Canonical Publication Pipeline](docs/assets/readme/epdm-canonical-publication-pipeline.svg)

![EPDM Product Customer Bridge](docs/assets/readme/epdm-product-customer-bridge.svg)

</details>

<details>
<summary>Research methods and design concepts</summary>

![AI Scientific Reasoning Loop](docs/assets/readme/ai-scientific-reasoning-loop.svg)

![Autonomous Experiment Loop](docs/assets/readme/autonomous-experiment-loop.svg)

![Batch Parameter Scan](docs/assets/readme/batch-parameter-scan.svg)

![Governed Math Stack](docs/assets/readme/governed-math-stack.svg)

![Law To Grade Inverse Design](docs/assets/readme/law-to-grade-inverse-design.svg)

![Multiscale Digital Thread](docs/assets/readme/multiscale-digital-thread.svg)

![Process Knowledge Graph](docs/assets/readme/process-knowledge-graph.svg)

![Uncertainty Decision Landscape](docs/assets/readme/uncertainty-decision-landscape.svg)

</details>

<details>
<summary>Evidence, verification and distribution</summary>

![Evidence Gate System](docs/assets/readme/evidence-gate-system.svg)

![Model Risk Governance](docs/assets/readme/model-risk-governance.svg)

![Acceptance Readiness Map](docs/assets/readme/acceptance-readiness-map.svg)

![Agentic Qualification Orchestrator](docs/assets/readme/agentic-qualification-orchestrator.svg)

![Dependency Lock Supply Chain](docs/assets/readme/dependency-lock-supply-chain.svg)

![Performance Regression Gate](docs/assets/readme/performance-regression-gate.svg)

![Verification Pipeline](docs/assets/readme/verification-pipeline.svg)

![Source Snapshot Self Validation](docs/assets/readme/source-snapshot-self-validation.svg)

![Main Only Delivery Lifecycle](docs/assets/readme/main-only-delivery-lifecycle.svg)

</details>
