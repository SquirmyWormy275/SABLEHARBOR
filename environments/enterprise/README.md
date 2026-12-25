# `sable-harbor-env` (v0.5.0)

Zero-dependency Python simulator for enterprise RL, multi-agent RL (MARL), and tool-use LLM evaluation (RLVR). Every episode enforces role locks, bitemporal evidence availability, double-entry integer-cent accounting invariants, and exact SHA-256 replay.

---

## Install

```bash
# Core simulator & all CLIs (zero required dependencies)
pip install sable-harbor-env

# Optional extras as needed
pip install 'sable-harbor-env[gym,strategic,server]'   # Gymnasium, unified strategy, FastAPI runtime
pip install 'sable-harbor-env[marl]'                   # PettingZoo AEC wrapper
pip install 'sable-harbor-env[mcp]'                    # MCP server extra
pip install 'sable-harbor-env[rl]'                     # MaskablePPO (sb3-contrib + PyTorch) baseline
```

From a local clone of `SABLEHARBOR`:

```bash
pip install './environments/enterprise[gym,strategic,server]'
```

---

## 30-second quickstart

### 1. CLI (run + verify exact replay)

```bash
# Seven-business operating world (whole-company-world-4)
sable-world run --seed 5000 --periods 3 --output /tmp/world.json
sable-world replay /tmp/world.json

# TPA / SOC 1 & SOC 2 examination (supports CLEAN/MESSY, DELAYED/PARTIAL client, adversarial dual mode)
sable-tpa run --suite processing_integrity --variant MESSY --mode dual --client-mode PARTIAL --operating-policy adversarial --seed 5000 --periods 2 --output /tmp/tpa.json
sable-tpa replay /tmp/tpa.json

# Five accounting workflows
sable-company run --task company_close --seed 42 --output /tmp/company.json
sable-company replay /tmp/company.json
```

### 2. Typed Tool-Use RLVR (`EnterpriseToolEnv`)

```python
from sable_harbor_env.tool_env import EnterpriseToolEnv

env = EnterpriseToolEnv(
    domain="unified_company",
    procedural=True,
    split="test",
    difficulty="stress",
    periods=4,
    seed=9000,
)
tools = env.tool_schemas()  # OpenAI / Anthropic / MCP compatible
ledger = env.call_tool("inspect_ledger")
step = env.call_tool("begin_monthly_operations")
assert env.verify_underlying_replay()
```

### 3. Gymnasium & Vector Envs

```python
import gymnasium as gym
from sable_harbor_env.registry import register_gym_envs

register_gym_envs()
env = gym.make("SableHarbor/WholeCompany-v4", periods=3)
obs, info = env.reset(seed=42)
obs, reward, terminated, truncated, info = env.step(0)
```

Registered IDs: `SableHarbor/CompanyWorkflow-v1`, `SableHarbor/WholeCompany-v4`, `SableHarbor/UnifiedCompany-v3` (procedural), `SableHarbor/TPAExamination-v1`, `SableHarbor/TPAExamination-v2` (dual adversarial + partial client).

### 4. Multi-Agent RL (5 role-scoped seats)

```python
from sable_harbor_env.marl import RolePartitionedWholeCompanyEnv

env = RolePartitionedWholeCompanyEnv(seed=5, split="test", periods=2)
obs_by_seat = env.reset(seed=5)  # operations, treasury, finance, compliance_reviewer, controller
```

Pass `pettingzoo_aec_env(...)` for a standard PettingZoo `AECEnv`.

### 5. HTTP Runtime (`/v1`–`/v5`) & MCP Server

```bash
# Start local loopback HTTP runtime (manager token written to state/manager-token)
sable-env serve --state /tmp/sable-runtime --port 8790

# Start stdio MCP server for tool-calling agents
sable-mcp --domain tpa_examination --suite multi_criterion --variant MESSY --seed 5000
```

Active episodes use an in-memory LRU cache (`ActiveEpisodeCache`) for `O(1)` stepping with SQLite durability and full replay verification on export/fork.

---

## Environments & contracts

| Class / Module | Version | Action / Tool Surface | Mask & Integrity Features |
|---|---|---|---|
| `CompanyWorkflowEnv` (`company.py`) | `company-world-1` | 13 discrete actions, 25 features | Role-only mask; atomic rejection; `fork_company()` |
| `WholeCompanyEnv` (`whole_company.py`) | `whole-company-world-4` | 40 actions across 7 contending lines | `mask_mode` (`full`/`role_only`/`none`), `reward_components`, `.clone()` / `fork()`, legacy v1–v3 replay |
| `UnifiedCompanyEnv` (`strategic/unified.py`) | `unified-company-world-3` | Operating + up to 64 strategic proposals | `procedural=True` (`strategic/procedural.py`), legal-book cash headroom, `fork_unified()`, `reward_components` |
| `TPAExaminationEnv` (`tpa/gym_env.py`) | `tpa-suite-1` | Auditor & dual-mode SOC 1/2 actions | `CLEAN`/`MESSY`, `COOPERATIVE`/`DELAYED`/`PARTIAL` client, `AdversarialOperatingPolicy`, `fork_tpa()` |
| `EnterpriseToolEnv` (`tool_env.py`) | `sable-tool-env-1` | JSON-Schema tools over all 4 domains | `/v5/tool-episodes` HTTP API + `sable-mcp` stdio JSON-RPC |

Every grader shares [grading_contract.py](src/sable_harbor_env/grading_contract.py): machine-readable `FailureCode`, non-positive failure reward ceiling (`cap_failed_reward`), and decomposed `reward_components`.

---

## Baselines, metrics & verification

- **Tabular training:** `sable-company train`, `sable-world train`, `sable-unified train`
- **MaskablePPO baseline:** `python environments/enterprise/examples/sb3_maskable_ppo_baseline.py --env whole_company`
- **LLM tool-use baseline:** `python environments/enterprise/examples/llm_tool_agent_baseline.py --model <model> --base-url http://127.0.0.1:11434/v1`
- **Integrity probes (`integrity_metrics.py`):** `wrong_role_attack_probe`, `evidence_delay_ablation`, and unmasked `evaluate_integrity_suite`

```bash
pytest environments/enterprise/tests -q
python environments/enterprise/examples/verify_source_audit.py
python environments/enterprise/examples/verify_whole_company_source_audit.py
```

**Docs:** [Architecture & Alexandria split](ARCHITECTURE.md) · [Workflow contract](CONTRACT.md) · [Whole-company guide](WHOLE_COMPANY.md) · [Unified guide](UNIFIED_COMPANY.md) · [Benchmarks & results](EVALUATION.md) · [Capability matrix](benchmarks/capability-matrix.md) · [Back to archive](../../README.md#train-an-agent-in-the-public-environment)
