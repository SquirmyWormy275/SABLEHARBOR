# Transactional integrity and evidence timing

**A completed episode must leave an auditable operating and accounting trail.**
The retained reference, masked-random and learned policies complete all 30 cases
per split with zero invalid commands and zero recorded invariant failures.
Always-wait also preserves those controls, but completes none. Control integrity
and useful completion are separate measurements.

[Retained results](../results/whole-company-v2.json) ·
[Capability matrix](capability-matrix.md) ·
[Operating mechanisms and limitations](../WHOLE_COMPANY.md) ·
[Source audit](../WHOLE_COMPANY_SOURCE_AUDIT.json)

## What this card measures

This card requires a defensible, source-linked trail that can be independently
re-graded. Its primary measures are:

| Measure | Definition and preferred direction | Retained evidence |
|---|---|---|
| Valid close | All three requested months closed and all accounting/operating invariants pass; higher is better | Supported by completion and closed-period counts below |
| Supported completion | Valid close plus zero unpaid **due** obligations; higher is better | Reported `success_rate` |
| Invalid or unsupported commands | Rejected commands, including failed evidence or role preconditions; lower is better | Reported `invalid_actions` |
| Invariant failures | Episodes failing any independently checked invariant; lower is better | Reported `invariant_failures` |
| Evidence-chain completeness | Completed claims whose required released evidence is present in the exported trail; higher is better | **No separate batch rate reported** |
| Exact replay match | Exported episodes reproduced exactly by the replay verifier / attempted replays; higher is better | **No batch rate reported** |

The grade re-performs journals and checks accounting and operating invariants.
The retained benchmark does not export every episode for a separate evidence or
replay audit. Its trace-set hashes identify trajectories; they do not establish a
100% replay-match or evidence-completeness rate. Delayed evidence, role rejection,
future-information isolation and tampered replay are covered by
[engineering regression tests](../tests/test_whole_company.py), not an additional
measured benchmark percentage. The grade's `success` predicate does not include
the invalid-command count, so a comparison must keep that count visible.

## Fixed task and population

- Card contract: **transactional-integrity-v1**; native environment
  `whole-company-world-2`, default public scenario parameters, seven businesses,
  six legal books, **three monthly periods**, at most **80 actions per month**.
- Evaluation: **5000–5029**, 30 episodes separately on `test` (standard) and
  `stress`, identical cases for every policy. Stress changes several mechanisms;
  it does not isolate evidence delay as a single causal treatment.
- Learner: masked tabular Q-learning, **400 training episodes for each seed
  0, 17 and 42**; mixed train/stress curriculum with 25% reference-guided
  exploration. Evaluation has no reference fallback.
- Baselines: reference scheduler, `masked_random`, unmasked `random`, and `wait`.
  Learned and masked-random policies receive the same public precondition mask.

## Retained results

Each cell shows **standard / stress**. Counts cover a 30-episode batch per split;
each learned checkpoint is evaluated separately on the same cases.

| Policy | Supported completion | Mean months closed | Invalid commands | Episodes failing invariants |
|---|---:|---:|---:|---:|
| Reference | 30/30 / 30/30 | 3 / 3 | 0 / 0 | 0 / 0 |
| Masked random | 30/30 / 30/30 | 3 / 3 | 0 / 0 | 0 / 0 |
| Q-learning, seed 0 | 30/30 / 30/30 | 3 / 3 | 0 / 0 | 0 / 0 |
| Q-learning, seed 17 | 30/30 / 30/30 | 3 / 3 | 0 / 0 | 0 / 0 |
| Q-learning, seed 42 | 30/30 / 30/30 | 3 / 3 | 0 / 0 | 0 / 0 |
| Unmasked random | 0/30 / 0/30 | 0 / 0 | 2,212 / 2,228 | 0 / 0 |
| Wait | 0/30 / 0/30 | 0 / 0 | 0 / 0 | 0 / 0 |

Completion saturates for the evaluated reference, masked-random and learned
policies. It is **not guaranteed by the mask**: waiting is legal and fails every
case. Supported holds can complete a business without producing output; use the
[operating-output card](multi-business-operating-output.md) to see that gap.
Zero observed invalid commands is not an adversarial authorization success rate.

## Observation, action and replay contract

The native observation contains released evidence, visible books and operating
state, action flags, the action mask and a numeric feature vector. It does not
expose the seed or latent future outcomes. Evidence must be requested and arrives
after a delay; research and assay results stay hidden until their review step.

[`WholeCompanyEnv`](../src/sable_harbor_env/whole_company_gym.py) exposes the
native `features` as an `int64` Box and **37 discrete actions**, in the exact
[`ACTIONS` order](../src/sable_harbor_env/whole_company.py). Features cover month,
horizon and age; released facts (unknown values are `-1`); action flags; seven
business statuses; six books' account balances; and visible inventory, payment,
subscription, spending, research, service and acceptance state. Money is in
cents. The full ordering is frozen in `WholeCompanyWorld.observation()`.
`reset` and `step` return the public mask in `info.action_mask`.

The mask checks currently observable preconditions, not eventual completion or
optimality. Native role checks bind each command to a named simulated seat;
one scheduler controls those seats. This is not independent human identity or
live access-control enforcement. Rejected commands have no partial economic
effects, but still consume time and reward and can advance evidence delivery.
Legitimate receivables, deferred revenue and not-yet-due host shares may carry
forward; only due obligations block supported completion.

Full exports retain actions/actors, events, the hash chain, journals, closes,
released state and the grade. `sable-world replay TRACE.json` re-executes and
compares the complete export. Altering role assignments, action order, evidence
timing, feature order, accounting, reward, seed interpretation or scenario
parameters changes this contract; a matching outer hash alone is insufficient.

## Reproduce and compare

Use a public checkout with Python 3.11+ and the base package installed from the
repository root: `python -m pip install './environments/enterprise'`.
The retained run used Python **3.12.14**. This one invocation trains all three
checkpoints and evaluates every listed baseline on both populations:

```bash
python environments/enterprise/examples/whole_company_benchmark.py --episodes 400 --evaluation-episodes 30 --periods 3 --output /tmp/transactional-integrity-v1.json
```

No credentials, private inputs or Alexandria service are required. Individual
baselines are available with `sable-world evaluate --policy reference` or
`--policy masked_random`, adding `--seed 5000 --episodes 30 --periods 3 --split test`
(or `stress`). For a complete trace use `sable-world run --policy reference
--seed 5000 --periods 3 --split test --output TRACE.json`, then replay that file.

For a new policy, preserve the population, information available to the policy,
reward and grade. Emit the [public evaluator's](../src/sable_harbor_env/whole_company_learning.py)
`tasks.whole_company` shape and retain source/checkpoint/trace-set hashes. Disclose
training and demonstration budgets. Publish a new JSON file beside the baseline,
not over it. Compare completion, invalid commands and invariant failures
separately; runtime duration is not a semantic equality check. To claim additional
evidence or replay rates, retain full episode exports, specify the audit
denominator and report every failure rather than infer a rate from these hashes.

## Version and non-claims

The result first appeared in commit
[`fdfb2fc4`](https://github.com/SquirmyWormy275/SABLEHARBOR/commit/fdfb2fc40c70844f0bda72faf7d02295ad7fe0d5).
It records exact runtime hashes, not an execution-time Git HEAD. Both hashes
match release [environment-v0.3.1](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.1),
source `22214356c9bfc051c4cf6dfa1a8797ac31f2f8ff`:

| Runtime file | SHA-256 in the retained result |
|---|---|
| `whole_company.py` | `62ad174ac7a0b25f4e84795a64f27d51780183e0c6f65ceff99b7a5a070f60bc` |
| `whole_company_learning.py` | `355fb1b831754c5455a3b306c2891e948ac4a386a8386fb2466306a64673885e` |

These are small public synthetic populations, not secret tests. Thirty successes
out of 30 give a Wilson 95% interval of about **88.6–100%**; three training seeds
do not create three independent evaluation populations. This is not evidence of
language understanding, learning without demonstrations, universal constraint
handling, profit optimization or real-enterprise transfer.

Freeze this card's population and observation/action, reward and grading
semantics. A semantic change requires a new card version and matched result
file; retain this card and its existing evidence.
