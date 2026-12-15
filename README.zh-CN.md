# TSAO 工艺计算与审查工具集

[English](README.md) · [快速上手](#快速上手) · [物料衡算示例](#物料衡算示例) · [软件验收](#软件验收) · [计算依据](#计算依据) · [图解索引](#图解索引)

TSAO 面向工艺开发和聚合反应研究人员。通过命令行或 Python，可以核对物料与能量衡算、比较反应器模型、检查工艺包中的数据来源与审批记录。

某单元进、出料总流量均为 **100 kg/h**，但与进口相比，出口乙烯流量少了 1 kg/h，溶剂流量多了 1 kg/h。只检查总量会漏掉两处偏差。[下方算例](#物料衡算示例)演示如何定位偏差，并读懂程序给出的判定。

> **发布状态 · 0.1.0-alpha.15**
>
> 目前可在获授权的 `main` 源码副本上开展研究和软件验证。历史元数据仍受控，[分发规则](tsao/distribution_policy.py)阻止生成公开 wheel、源码发行包和源码快照。软件不直接控制生产装置，工程决策须独立审批。

## 快速上手

以下命令均在仓库根目录执行。[持续集成配置](.github/workflows/ci.yml)覆盖 Windows、Ubuntu 和 Python 3.11–3.14。使用标准虚拟环境，**不继承系统 site-packages**。安装依赖后可直接从源码运行。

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

**两个平台通用**　核验并安装锁定版本的依赖，然后用一级反应算例比较三种理想反应器配置。

```bash
python scripts/verify_dependency_lock.py requirements.lock --pyproject pyproject.toml
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python -m tsao.cli poe reference-demo
```

取速率常数 $k=0.2$ s⁻¹，总停留时间为 5 s。[理想反应器模型](skills/poe/reactors.py)给出以下转化率，结果状态为 `CALCULATED_REFERENCE_ONLY`。

| 反应器 | JSON 字段 | 预期转化率 |
|---|---|---:|
| 单台连续搅拌釜 | `CSTR` | 0.500000 |
| 两台等容搅拌釜串联 | `reactors.two_cstr_conversion` | 0.555556 |
| 平推流反应器 | `PFR` | 0.632121 |

该算例固定总停留时间，比较不同混合假设对转化率的影响。预测实际装置的转化率还需要经独立验证的动力学参数与运行数据。

## 物料衡算示例

假设单元处于稳态，内部无反应、无积累。将下列示例数据按原列序保存为 UTF-8 编码的 `balance.csv`，放在仓库的上一级目录。

```csv
component,quantity_basis,quantity_unit,time_unit,in,out,generation,consumption,accumulation,absolute_tolerance,relative_tolerance,reference_scale
ethylene,mass,kg,h,20,19,0,0,0,0.001,0.0001,20
solvent,mass,kg,h,80,81,0,0,0,0.001,0.0001,80
```

```bash
python skills/polymer-general/scripts/check_balance.py ../balance.csv
```

**预期结果**　程序返回退出码 `2` 和 `status=FAIL`。虽然 `total_balance_pass=true`，但 `failed_components` 同时列出 `ethylene` 和 `solvent`。在无反应、无积累的条件下，CSV 检查程序按出口减进口计算残差。

| 组分 | 进口 → 出口（kg/h） | 残差（kg/s） | 允许的残差绝对值（kg/s） |
|---|---:|---:|---:|
| 乙烯 | 20 → 19 | −2.778 × 10⁻⁴ | 8.333 × 10⁻⁷ |
| 溶剂 | 80 → 81 | +2.778 × 10⁻⁴ | 2.500 × 10⁻⁶ |

另存一份示例，将两行的 `out` 值分别改为 `20` 和 `80`，对该副本重新检查。预期退出码为 `0`，状态为 `PASS`。若实测数据出现同类偏差，应先核对采样时段、组分归属、分析基准，以及是否遗漏反应项或库存变化。

## 按任务选择入口

| 任务 | 入口 | 重点核对 |
|---|---|---|
| 审查设备与物流 | [通用工艺包](tsao/process_package.py) · [JSON 结构](tsao/data/process_package.schema.json) | 连接方向、质量与焓流残差、反应依据和引用证据 |
| 核对聚合过程物料表 | [CSV 检查程序](skills/polymer-general/scripts/check_balance.py) | 单位、逐组分容差、总量闭合 |
| 审查聚烯烃弹性体（POE）工况或工艺包 | [工况接口](skills/poe/qualification.py) · [v2 格式](skills/poe/schemas/process_case.schema.json) · [整包审查](skills/poe/package_audit.py) | 物料衡算、物性适用域、模型验证状态和文件摘要 |
| 研究三元乙丙橡胶（EPDM）聚合 | [输入读取](skills/epdm/canonical_loader.py) · [反应网络](skills/epdm/reaction_network.py) · [积分程序](skills/epdm/numerical_integration.py) | 状态标识、速率与反应对应关系、守恒和积分误差 |
| 拟合 POE 参考模型 | [动力学](skills/poe/kinetics.py) · [参数估计](skills/poe/estimation.py) | RK4 轨迹、速率常数拟合范围、信息量和优化误差界 |

<details>
<summary>建立项目并审查通用工艺包</summary>

```bash
python -m tsao.cli init --brief examples/generic-process/brief.yaml --out work/demo
python -m tsao.cli audit project --root work/demo
python -m tsao.cli package template --family generic
```

[项目简报](examples/generic-process/brief.yaml)用于生成项目清单和管理目录。每个新项目请使用空目录。项目审查检查的是记录结构。最后一条命令另行输出工艺包模板。将该 JSON 按 UTF-8 编码保存为 `work/package.json` 后执行下列检查。

```bash
python -m tsao.cli package audit --file work/package.json
```

空模板会返回 `HOLD` 和退出码 `2`。其 `METADATA_ONLY` 模式保留 `balance_status=NOT_EVALUATED`。审查稳态工艺时，填写设计依据、设备与物流、进出边界、证据和审批记录，并选用 `STEADY_PROCESS`。对照 `declared_status` 与 `evaluated_status`，再查看 `reason_codes` 和 `metrics`。通用工艺包的 `FAIL` 和 `HOLD` 均返回退出码 `2`。

</details>

<details>
<summary>验证 EPDM 输入并独立复核积分程序</summary>

```bash
python -m tsao.cli epdm validate-v2 --file skills/epdm/fixtures/v2_phase_a2_reference_project.json
python -m tsao.cli epdm canonicalize --file skills/epdm/fixtures/v2_phase_a2_reference_project.json --out work/canonical.json
python -m tsao.cli epdm qualify-acceptance --load-samples 7 --output work/epdm-check.json
```

前两条命令验证 A2 输入并输出规范化清单。第三条命令独立使用 [A1 参考输入](skills/epdm/fixtures/v2_phase_a1_reference_project.json) 进行[软件验算](skills/epdm/acceptance.py)。程序核对 20 个状态和 41 个反应与速率的对应关系，随后单独启用一个活化反应，与解析解进行比较。查看 `checks`、`metrics.analytic_absolute_error` 与 `integration.maximum_conservation_residual`。这项验算不涉及全部 41 个反应速率的实验标定。

![EPDM 工艺模型与证据流程](docs/assets/atlas-v2/architecture-zh.svg)

分析实际试验时，应根据实测工况、温度适用范围以及各单体的相平衡或溶解度模型，计算乙烯、丙烯和 ENB 的液相浓度。投料比例、液相浓度与聚合物中的掺入比例必须区分。按模型要求记录分压、逸度或活度。间歇与半连续试验需保存时序数据或注明初始、终止条件。缺少适用关联式或测量依据时保留 `HOLD`。

</details>

<details>
<summary>审查 POE 工况与证据</summary>

将 [v2 工况](skills/poe/schemas/process_case.schema.json)传给 `skills.poe.core.validate_process_case`，逐组分查看 `metrics.material_balance`。整包审查还需清单、交付文件、记录摘要、证据与模型档案。[端到端示例](tests/test_process_release_regressions.py)覆盖有效工艺包及总流量不变、组成发生变化的情况。

`property_query.composition` 采用与物性方法 `composition_domain` 一致的组成基准。未列组分按零计，分数总和与 1 的偏差不得超过 10⁻⁹。查询超出适用域或工况组分超出方法范围时，返回 `HOLD`。v2 的 `flow` 与旧版 `flow_kg_h` 不得混用。

[判定程序](skills/poe/acceptance_status.py)分别评价软件、工程和 HSE 状态。工程和 HSE 决策需要 `QUALIFIED` 证据、`decision_use=true`、具名审阅者、可访问的文件相对路径及匹配的 SHA-256。摘要只能核对文件身份，测量有效性与审核权限需另行确认。

</details>

## 软件验收

请在干净的源码副本中核验文件身份、模块清单和回归结果。全量测试启动时会清理自动生成的 `build/`、`dist/`、`wheelhouse/` 和顶层 `*.egg-info` 目录。

```bash
python -m tsao.cli doctor --root . --profile core
python -m tsao.skillpacks --root .
python -m pytest tests/test_process_release_regressions.py
python scripts/run_ci.py
```

| 检查项 | 结果解读 |
|---|---|
| `doctor` | 如文件缺失或变化，先核对 `checks.provenance` 和对应版本的源码，再决定是否需要更新清单。 |
| `skillpacks` | `subskills` 应列出 `process-general`、`epdm`、`poe`、`polymer-general`。 |
| [全量测试](scripts/run_ci.py) | 报告写入 `reports/runtime/CI_RESULTS.json`。语句与分支综合覆盖率门槛为 75%，统计 `skills.poe`、`skills.epdm`、`tsao.process_package`、`tsao.skillpacks`，排除两个专用模块的 scripts 目录。 |
| `PASS_WITH_EXTERNAL_HOLDS` | 参考计算通过，外部模型仍有待核事项。用于工程判断前应逐项复核。 |

软件检查只适用于实际受测的代码版本和环境，请保存提交编号及原始报告。装置模型标定、工艺安全、设备设计、运行批准和客户验收均须另有证据。

<details>
<summary>检查公开分发资格，无需生成发行包</summary>

```bash
python -m tsao.distribution_policy --registry-root skills/poe/data --surface wheel --surface sdist --surface source-snapshot --inventory-out work/distribution.json
```

当前预期结果为 `BLOCKED_CONTROLLED_METADATA_CLASSIFICATION`，退出码为 `2`。输出文件仅汇总分类情况。公开分发仍需权利人完成法律、知识产权与安全审查。参见[分发测试](tests/test_distribution_containment_v20.py)及[许可说明](NOTICE.md)。

</details>

## 计算依据

<details>
<summary>物流组成、质量与能量衡算</summary>

[通用工艺包](tsao/process_package.py)以 kg/h 表示质量流量，以 kW 表示焓流和热负荷。物流方向须与设备进出口一致，同一侧不能重复引用同一股物流。质量分数满足下式。

$$
0\le w_i\le1,\qquad \left|\sum_iw_i-1\right|\le\varepsilon_w,
\qquad \dot m_i=\dot m\,w_i.
$$

稳态组分衡算中的生成与消耗项须有明确的反应依据。

$$
r_m=\sum_{in}\dot m-\sum_{out}\dot m,
\qquad r_i=\sum_{in}\dot m_i+G_i-\sum_{out}\dot m_i-C_i.
$$

$$
e_m=\frac{|r_m|}{\max(|\dot m_{in}|,|\dot m_{out}|,1)},
\qquad e_i=\frac{|r_i|}{\max(\dot m_{i,in}+G_i,\dot m_{i,out}+C_i,1)}.
$$

$$
r_H=\sum_{in}\dot H+Q-\sum_{out}\dot H,
\qquad e_H=\frac{|r_H|}{\max(|\dot H_{in}|+|Q|,|\dot H_{out}|,1)}.
$$

热负荷取正表示向系统供热。质量和能量残差的归一化尺度下限分别是 1 kg/h 和 1 kW。除非输入焓流已统一计入动能、势能，否则本式忽略这两项。

</details>

<details>
<summary>POE 质量与摩尔基准、反应项和容差</summary>

[v2 物料衡算](skills/poe/material_balance.py)要求明确填写 `{value, unit, basis}`。流量统一换算至 kg/s 或 mol/s，跨基准换算需要对应组分的摩尔质量，单位为 g/mol。

$$
\dot n_i=\frac{1000\dot m_i}{M_i},\qquad
\dot m_i=\frac{M_i\dot n_i}{1000}.
$$

采用质量基准时，第一式依据给定的摩尔质量校验化学计量关系，元素守恒需另行核实。第二式给出摩尔生成速率。

$$
\sum_i\nu_{ij}M_i\approx0,\qquad R_i=\sum_j\nu_{ij}\dot\xi_j.
$$

CSV 与 v2 接口用积累速率减去净输入速率，逐组分检查残差。绝对容差与流量同量纲，相对容差无量纲，参考尺度为正。稳态须明确声明并将积累项设为零。动态工况须逐组分提供积累速率。

$$
r_i=\dot N_{i,acc}-(F_{i,in}-F_{i,out}+G_i-C_i),
\qquad |r_i|\le a_i+r\,s_i.
$$

[旧版工况](skills/poe/qualification.py)检查外部质量流量。残差超限返回 `HOLD`，总量或残差数值无法表示时返回 `FAIL`。

$$
e_{case}=\frac{|F_{external}-P_{external}-L_{declared}|}{F_{external}},
\qquad F_{external}>0.
$$

</details>

<details>
<summary>EPDM 积分与 POE 速率常数拟合</summary>

EPDM 采用 Dormand–Prince 5(4) 嵌入式积分。程序逐分量缩放误差并取最大值，结合状态有效性、非负性和守恒性决定是否接受该步。时间或步数预算耗尽时可能返回 `HOLD`。

$$
e=\max_i\frac{|y_i^{(5)}-y_i^{(4)}|}
{a+r\max(|y_{n,i}|,|y_i^{(5)}|)}\le1.
$$

POE 参考轨迹采用经典四阶 Runge–Kutta 法。

$$
y_{n+1}=y_n+\frac{h}{6}(k_1+2k_2+2k_3+k_4).
$$

单速率常数拟合中，时间以秒计，速率常数以 s⁻¹ 计，转化率无量纲。

$$
X(t;k)=1-e^{-kt}=-\operatorname{expm1}(-kt),\qquad
J(k)=\sum_iw_i[X(t_i;k)-X_i]^2,
\quad k_{min}\le k\le k_{max}.
$$

$$
J'(k)=2\sum_iw_it_ie^{-kt_i}[X(t_i;k)-X_i]
$$

目标函数可能存在多个局部极小值。黄金分割搜索先提供候选值。若候选值与零下界的差已满足容差，程序即可判定收敛。否则使用分支定界法，利用预测区间的单调性和 Taylor 下界缩小误差界。默认间隙容差为总权重的 10⁻¹² 倍，最多切分 96 次。未达到要求时返回 `HOLD`，速率常数仅作候选。下界考虑了浮点误差，属于数值估计。

$$
S_i=t_i e^{-kt_i},\qquad I=\sum_iw_iS_i^2.
$$

局部信息量取决于观测、模型和阈值。数值无法表示时返回 `null`，可辨识性保持待定。拟合收敛后仍需独立验证机理。

</details>

<details>
<summary>数值范围、参考计算与输入完整性</summary>

[数值检查](tsao/numeric_contract.py)拒绝溢出或因下溢而变成零的非零流量。[JSON 读取程序](tsao/json_contract.py)拒绝重复键、非有限值和十进制非零数下溢。受审计算无法表示时报告失败，直接数值函数抛出 `ValueError`。

$$
\operatorname{isfinite}(x_{input})\ \not\Rightarrow\
\operatorname{isfinite}\!\left(\sum_i x_i\right).
$$

[参考计算](tsao/process_general.py)包括可用率、搅拌釜转化率和法拉第效率。电流、时间和电子转移数须为正。效率超过 $1+10^{-9}$ 时拒绝该结果。

$$
A=\frac{\mathrm{MTBF}}{\mathrm{MTBF}+\mathrm{MTTR}},\qquad
X_{CSTR}=\frac{k\tau}{1+k\tau},\qquad
\eta_F=\frac{n z F}{I t},\quad F=96485.33212\ \mathrm{C\,mol^{-1}}.
$$

[平均绝对百分比误差函数](tsao/contracts_v17.py)排除零观测值，返回比例值，0.1 表示 10%。所有观测值均为零时返回 `None`。

$$
I=\{i:y_i\ne0\},\qquad
\mathrm{MAPE}_{fraction}=\frac{1}{|I|}\sum_{i\in I}\left|\frac{y_i-\hat y_i}{y_i}\right|.
$$

兼容接口的参考尺度下限在 v16 中为 10⁻³⁰，在 v17 中为 1。[源码核验](tsao/provenance.py)重读根目录内的文件，检查规范化字节数与摘要，并拒绝越出根目录的路径。参见[数值回归](tests/test_public_numeric_boundaries.py)和[路径回归](tests/test_provenance_path_equivalence.py)。

</details>

<details>
<summary>历史性能记录 · alpha.11</summary>

[历史对比](reports/PERFORMANCE_COMPARISON_ALPHA11.json)仅适用于表中所测版本。当前 CI 按配置在同一运行环境下对照基线测试。

<!-- PERFORMANCE_RESULTS_START -->
| 负载 | 基线中位耗时 | 优化后中位耗时 | 比率 | 峰值内存 | 等价合同 |
|---|---:|---:|---:|---:|---|
| EPDM 三级模型，64 个位点族 | 129.96 µs | 131.24 µs | 0.99× | 37.23 KiB | 精确一致 |
| EPDM 三级模型，512 个位点族 | 937.65 µs | 946.63 µs | 0.99× | 276.29 KiB | 精确一致 |
| EPDM 半连续物料—能量单步 | 13.24 µs | 14.34 µs | 0.92× | 3.12 KiB | 精确一致 |
| EPDM 半连续轨迹，10,000 次公共单步 | 129.11 ms | 142.58 ms | 0.91× | 4.35 MiB | 精确一致 |
| EPDM 筛选，1,000 组标量情景 | 13.50 ms | 13.61 ms | 0.99× | 566.29 KiB | 精确一致 |
| POE RK4，400 步 | 13.93 ms | 6.64 ms | 2.10× | 303.02 KiB | 精确一致 |
| POE RK4，10,000 步 | 345.90 ms | 165.92 ms | 2.08× | 7.26 MiB | 精确一致 |
| POE 有限差分 Jacobian，8 × 200 | 503.52 µs | 493.41 µs | 1.02× | 33.92 KiB | 精确一致 |
| POE 单参数拟合，401 点 | 1.00 ms | 1.01 ms | 0.99× | 31.07 KiB | 精确一致 |
| POE 动态响应，10,000 点 | 241.69 µs | 241.34 µs | 1.00× | 569.67 KiB | 精确一致 |
| 通用工艺包，500 台设备 | 4.43 ms | 4.38 ms | 1.01× | 179.53 KiB | 精确一致 |
| 通用工艺包，5,000 台设备 | 44.28 ms | 44.12 ms | 1.00× | 1.95 MiB | 精确一致 |
| 源身份，300 文件构建与核验 | 25.91 ms | 24.80 ms | 1.04× | 424.10 KiB | 精确一致 |
| 源身份，3,000 文件构建与核验 | 228.88 ms | 229.13 ms | 1.00× | 1.68 MiB | 精确一致 |
| 仓库 Doctor，core 配置 | 126.28 ms | 129.83 ms | 0.97× | 1.29 MiB | 容差 / 语义一致 |
| 四 Skill 库存 | 5.95 ms | 6.35 ms | 0.94× | 137.26 KiB | 容差 / 语义一致 |
| Wheel 内容核验 | 2.93 ms | 3.13 ms | 0.94× | 593.27 KiB | 容差 / 语义一致 |
| EPDM 筛选，1,000 组广播情景 | 13.50 ms | 1.41 ms | 9.56× | 613.93 KiB | 容差 / 语义一致 |
| EPDM 半连续轨迹，一次校验 10,000 步 | 129.11 ms | 47.21 ms | 2.73× | 4.35 MiB | 精确一致 |
| POE RK4 仅终态，10,000 步 | 345.90 ms | 143.77 ms | 2.41× | 5.59 KiB | 容差 / 语义一致 |

| 尺度对 | 归一化耗时比 | 上限 | Gate |
|---|---:|---:|---|
| EPDM 三级模型，64 个位点族 → EPDM 三级模型，512 个位点族 | 0.902 | 1.25 | 通过 |
| 通用工艺包，500 台设备 → 通用工艺包，5,000 台设备 | 1.006 | 1.25 | 通过 |
| 源身份，300 文件构建与核验 → 源身份，3,000 文件构建与核验 | 0.924 | 1.25 | 通过 |
<!-- PERFORMANCE_RESULTS_END -->

</details>

## 图解索引

[架构](ARCHITECTURE.md) · [能力矩阵](docs/CAPABILITY_MATRIX.md) · [证据规则](docs/EVIDENCE_POLICY.md) · [图形说明](docs/README_VISUAL_SYSTEM.md) · [许可](LICENSE)

下列图示用于说明计算方法和系统设计。实验数据和外部求解结果须查阅相应原始记录。

<details>
<summary>工艺包与设备</summary>

![工艺研究概念图](docs/assets/vision-zh.png)

![TSAO 工艺计算架构](docs/assets/readme/tsao-process-intelligence-os.svg)

![工艺包架构](docs/assets/readme/process-package-architecture.svg)

![工艺包数据模型](docs/assets/readme/process-package-data-model.svg)

![通用工艺包](docs/assets/readme/universal-process-package.svg)

![回收循环风险](docs/assets/readme/recovery-recycle-risk-loop.svg)

![控制与安全因果关系](docs/assets/readme/control-safety-cause-effect.svg)

![模拟集成接口](docs/assets/readme/simulation-integration-contract.svg)

</details>

<details>
<summary>EPDM 模型与实验</summary>

![EPDM 工艺流程](docs/assets/readme/epdm-process-flowsheet.svg)

![EPDM 反应器模式](docs/assets/readme/epdm-reactor-mode-map.svg)

![EPDM 催化动力学网络](docs/assets/readme/epdm-catalyst-kinetics-network.svg)

![EPDM 三级模型](docs/assets/readme/epdm-three-level-models.svg)

![EPDM 多尺度关联](docs/assets/readme/epdm-multiscale-chain.svg)

![EPDM 可辨识性与不确定度](docs/assets/readme/epdm-identifiability-uncertainty.svg)

![EPDM 规范化清单生成](docs/assets/readme/epdm-canonical-publication-pipeline.svg)

![EPDM 产品与客户要求](docs/assets/readme/epdm-product-customer-bridge.svg)

</details>

<details>
<summary>研究方法与设计构想</summary>

![AI 辅助科学分析](docs/assets/readme/ai-scientific-reasoning-loop.svg)

![自动实验流程](docs/assets/readme/autonomous-experiment-loop.svg)

![批量参数扫描](docs/assets/readme/batch-parameter-scan.svg)

![数学方法与验证](docs/assets/readme/governed-math-stack.svg)

![从规律到牌号的逆向设计](docs/assets/readme/law-to-grade-inverse-design.svg)

![多尺度数据关联](docs/assets/readme/multiscale-digital-thread.svg)

![工艺知识图谱](docs/assets/readme/process-knowledge-graph.svg)

![决策不确定度](docs/assets/readme/uncertainty-decision-landscape.svg)

</details>

<details>
<summary>证据、验收与分发</summary>

![证据审查](docs/assets/readme/evidence-gate-system.svg)

![模型风险管理](docs/assets/readme/model-risk-governance.svg)

![验收准备情况](docs/assets/readme/acceptance-readiness-map.svg)

![验收任务编排](docs/assets/readme/agentic-qualification-orchestrator.svg)

![依赖锁定与供应链](docs/assets/readme/dependency-lock-supply-chain.svg)

![性能回归检查](docs/assets/readme/performance-regression-gate.svg)

![软件验证流程](docs/assets/readme/verification-pipeline.svg)

![源码快照自检](docs/assets/readme/source-snapshot-self-validation.svg)

![主分支交付流程](docs/assets/readme/main-only-delivery-lifecycle.svg)

</details>
