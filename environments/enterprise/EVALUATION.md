# Evaluation and release evidence

The [frozen optional-capital abstention comparison](results/unified-capital-abstention-v1/README.md)
improves original published delayed-cash completion **177/180 → 180/180** and
fresh-holdout completion **352/360 → 360/360** using unchanged original MC tables.
It consumes the focal draw and only replaces the sole optional capital nomination
with legal BEGIN. This explicit prior is not learned improvement or investment
discrimination; all terminal-cash/output regressions and independent replay are
retained. Original default policies and historical studies remain unchanged.

The [frozen opt-in Cradle capture comparison](results/whole-company-capture-v1/README.md)
improves Cradle output, seven-line output and return in all 12 matched cells on
the original published population and a fresh holdout, with unchanged original
Q tables and 360/360 completion. All business regressions, additional steps and
unseen-state increases are retained; this is an explicit scheduling rule.

## Pooled proposal decisions on a fresh operating holdout (December 17, 2026)

The [frozen pooled-MC study](results/unified-state-pool-v1/README.md) completes
**180/180 policy evaluations versus 179/180** for original MC on untouched
operating seeds 1800000000–1800000029. Seed 42 standard completion improves from
29/30 to 30/30. Return improves in two batches, is unchanged in two and falls in
two stress batches (seed 17: 6.969068→6.962257; seed 42: 6.930916→6.855478).
All learned batches still trail reference return; Cradle remains inconsistent.

This opt-in learner pools released strategic proposal context across cash
fluctuations while keeping original operating keys and training populations.
All six checkpoints and both development Q hashes are verified before final
evaluation. The guide retains the prefreeze, actual operating training seeds,
all checkpoints, 480 final journal replays and exact verification/reproduction
commands. Each training seed reuses the same cases; no statistical superiority,
old published-case repair or enterprise transfer is claimed. The default runtime
and every earlier frozen benchmark remain unchanged.

## Opt-in progress-tie policy (December 17, 2026)

The [frozen matched comparison](results/unified-progress-v1/README.md) adds an
observation-only tie rule over unchanged first-visit MC checkpoints. Return
improves in four of six batches, including training-seed 0 stress from **6.903058
to 7.007503 (+1.51%)**. Two batches regress, and completion is unchanged: seed 42
still fails two standard and one stress close. All policies remain below reference
return. The default selector and original benchmark below remain unchanged.

All 360 unique comparison journals replay; both selectors have zero invalid
actions and zero strategic/operating-invariant failures, while each retains three
unreconciled failed closes. The linked report preserves every paired delta,
checkpoint, source freeze, protocol-ordering repair and exact reproduction command.
Published operating seeds are reused regression cases, not a new independent
holdout. No enterprise-transfer claim is made.

## Shared-company delayed-credit benchmark (v2)

The [frozen final comparison](results/unified-policy-v2.json) evaluates two learners
at the same 200-episode training budget. **First-visit Monte Carlo reaches
93.3–100% standard and 96.7–100% stress success across three training seeds; the
retained one-step Q learner reaches 0–26.7% and 0–33.3%.** Every policy uses the
same 30 operating seeds (9000–9029) in each split, four monthly periods and the
same authored strategic scenario. Rewards, observations, masks and curriculum are
unchanged. The [protocol](results/unified-policy-v2-freeze.json) was committed at
`3e467705` before final evaluation. No final result was used to retune the learner.

| Policy | Standard success | Stress success | Standard mean return | Stress mean return |
|---|---:|---:|---:|---:|
| First-visit MC, seed 0 | 30/30 (100%) | 30/30 (100%) | 7.943 | 6.903 |
| First-visit MC, seed 17 | 30/30 (100%) | 30/30 (100%) | 7.946 | 7.182 |
| First-visit MC, seed 42 | 28/30 (93.3%) | 29/30 (96.7%) | 7.468 | 6.975 |
| Online Q, seed 0 | 2/30 (6.7%) | 10/30 (33.3%) | 1.751 | 2.211 |
| Online Q, seed 17 | 8/30 (26.7%) | 8/30 (26.7%) | 2.572 | 1.751 |
| Online Q, seed 42 | 0/30 (0%) | 0/30 (0%) | 1.350 | 0.670 |
| Reference | 30/30 (100%) | 30/30 (100%) | 8.116 | 7.355 |
| Masked random | 13/30 (43.3%) | 14/30 (46.7%) | 5.011 | 4.329 |
| Wait | 0/30 (0%) | 0/30 (0%) | -3.800 | -3.800 |

All three MC checkpoints outperform both online Q and masked random in these
success and return measurements. All earn less return than the reference. Seed
42's two standard failures and one stress failure selected the capital proposal
and exhausted the operating action budget; those episodes did not complete the
later cash close. Seeds 0 and 17 select no capital proposal on this population.
All policies make zero invalid commands. MC still encounters 152–323 unseen
operating/strategic decision states per standard batch and 194–460 per stress
batch. Successful completion does not mean every state was learned.

Paired comparisons retain each episode, not only the favorable averages. MC
improves 20–29 outcomes per matching 30-case online-Q comparison and regresses
none, but these are descriptive results rather than a significance claim. The
same 60 operating cases are shared across training seeds and must not be counted
as 180 independent cases. Wilson 95% intervals are 88.6–100% for 30/30,
78.7–98.2% for 28/30 and 83.3–99.4% for 29/30.

The method credits the first occurrence of each state/action with its full
observed discounted episode return. It does not bootstrap from optimistic
unvisited actions. It retains update rate 0.2, discount 0.99, epsilon exploration,
mixed train/stress training and 25% reference-guided episodes. This is assisted
Monte Carlo control, not one-step Q-learning or discovery without demonstrations.
The runtime policy selector's existing name `qlearning` selects the learned table;
checkpoints and reports separately identify the method.

The report retains complete episode grades, selected proposals, legal-book cash,
unseen states, paired deltas, trace hashes, all six checkpoint hashes, and exact
source/input/protocol identities. Checkpoints are included in the
[v0.3.1 release](https://github.com/SquirmyWormy275/SABLEHARBOR/releases/tag/environment-v0.3.1)
policy archive. The complete run took 291.523 seconds on the author's machine with
Python 3.12.14; that is one observed runtime. The strategic scenario is fixed and
public. Avoiding a project under a finite liquidity objective does not establish
investment skill, economic calibration or transfer to a real enterprise. The
retained development stress failure below remains a counterexample to universal
success, even for seeds 0 and 17's perfect final batches.

Reproduce the frozen comparison with the matching release source. The command
refuses a changed learner, runner, scenario or evaluation population:

```bash
python environments/enterprise/examples/unified_policy_benchmark.py \
  --mode final --freeze-from environments/enterprise/results/unified-policy-v2-freeze.json \
  --methods online_q first_visit_mc --baseline-method online_q --episodes 200 \
  --output /tmp/unified-policy-v2.json --checkpoint-dir /tmp/unified-policy-checkpoints
```

## Delayed-credit development experiment

The shared-company learner now defaults to first-visit Monte Carlo returns, while
`online_q` retains the original one-step learner. Both use the same authored input,
observations, reward, legal-action mask, update rate 0.2, discount 0.99 and training
curriculum. Only the update rule changes. The [development record](results/unified-policy-diagnosis.json)
retains all six tested combinations: online updates, one extra reverse TD sweep and
first-visit returns, each at 40 and 200 episodes with training seed 17. Candidate
selection used only operating seeds 7000–7009, on validation and stress splits.

The original learner preferred the capital proposal's zero immediate reward to
beginning operations, even though the proposal's later payment exhausted SHI cash.
More one-step training and a reverse TD sweep did not resolve this. First-visit
returns reached 10/10 validation and 9/10 stress completion at both budgets. The
remaining stress failure used an unseen decision state and selected the project
on a zero-value tie. This is a retained limitation, not a reference-policy fallback.

The final comparison above uses the reserved operating seeds 9000–9029 in each split, three training
seeds (0, 17, 42), and 200 episodes per method and training seed. The benchmark
freezes source, input, methods and populations before running that comparison;
the diagnosis population is not reported as final test performance.

## Retained shared strategic and operating benchmark (v1)

The [four-month shared-company results](results/unified-company-v1.json) include
the authored capital payment's cash consequence. **The small learned baseline is
not successful at this task: standard success is 0–20% and stress success is
0–20%, below masked random's 60%/70% and the reference scheduler's 100%/100%.**
A working simulator and training interface do not establish a capable learned
company operator.

Three training seeds (0, 17, 42) receive 40 episodes each, with 25% reference
exploration and a mixed train/stress curriculum. Every policy evaluates the same
ten operating seeds 5000–5009 in each split. The native policy named `random`
samples available actions and is therefore labeled **masked random** here.
Learned evaluation never falls back to the reference scheduler.

### Four months: capital payment included

The public scenario starts June 30. Its August 20 capital proposal accrues a
2,000-USD project cost in September, with payment one month later in October.
Four monthly periods (July–October) are required to include that payment. The
scenario, proposal terms and source mechanisms are unchanged between the
three-month and four-month experiments; each horizon trains a separate policy.

| Policy | Standard success | Stress success | Standard mean return | Stress mean return |
|---|---:|---:|---:|---:|
| Q-learning, seed 0 | 10% | 0% | 3.321 | 2.467 |
| Q-learning, seed 17 | 0% | 0% | 3.051 | 2.182 |
| Q-learning, seed 42 | 20% | 20% | 3.620 | 2.531 |
| Reference | 100% | 100% | 8.254 | 7.064 |
| Masked random (`random`) | 60% | 70% | 5.266 | 4.659 |
| Wait | 0% | 0% | -3.800 | -3.800 |

In standard evaluation, learned seeds 0/17/42 fail 9/10/8 episodes respectively,
all because strategic obligations exhaust SHI cash. In stress evaluation they
fail 10/10/8: the first two seeds fail only on SHI cash, while seed 42 has seven
cash failures and one operating action-budget failure. Masked random has four
standard and three stress cash failures. Wait exhausts the operating budget in
every episode. All policies have zero invalid commands; choosing a currently
valid action can still produce an insolvent later outcome.

Learned mean consolidated cash is 4,037–4,431 synthetic USD standard and
4,023–4,627 stress, versus masked random's 5,235/5,421 and reference's 6,084/6,054.
Positive consolidated cash can coexist with an exhausted legal book; this model
does not automatically move cash between legal entities. Positive cumulative
reward can also accompany failure, so read success and failure reasons alongside
return. The supplied objective is liquidity preservation over a finite horizon,
not investment value; it does not value unmodeled future benefits of the project.

### Retained three-month comparison

The companion [three-month results](results/unified-company-v1-three-month.json)
end in September, before the capital cash payment. Their high completion rates
must not be described as successful handling of that delayed payment. Even at
this shorter horizon, every learned seed earns less return than masked random
and the reference scheduler:

| Policy | Standard success | Stress success | Standard mean return | Stress mean return |
|---|---:|---:|---:|---:|
| Q-learning, seed 0 | 100% | 100% | 4.368 | 3.894 |
| Q-learning, seed 17 | 100% | 100% | 4.386 | 3.666 |
| Q-learning, seed 42 | 100% | 90% | 4.520 | 3.316 |
| Reference | 100% | 100% | 6.414 | 5.512 |
| Masked random (`random`) | 100% | 100% | 4.904 | 4.242 |
| Wait | 0% | 0% | -3.800 | -3.800 |

Seed 42's one stress failure exhausts the operating action budget. The other
learned and reference/masked-random runs complete; wait fails all cases. Every
policy has zero invalid commands. Learned mean closing cash is 6,045.66–6,052.95
USD standard and 6,033.15–6,037.72 stress; masked random has 6,050.00/6,032.80 and
reference 6,085.04/6,055.88. These metrics retain their own horizon and reward
contract; compare policies within a table rather than ranking rewards across
horizons or against the standalone operating environment.

### Reproduction and limits

Both reports retain failure messages, mean cash, invalid-command counts, Wilson
95% intervals, checkpoint and trace-set hashes, exact input binding and hashes for
11 source modules. Cash rewards include immediate financing postings and actual
cash losses posted before a failed close; every ledger delta is counted once.
The public benchmark has no delayed regulatory shock or zero-lag native plan
collection. Dedicated regression tests cover their recording dates, board
information and settlement behavior separately. A 10/10 result has an interval
of approximately 72.2–100%; a
9/10 result has 59.6–98.2%. Ten shared scenarios per split and three training seeds
provide a small engineering experiment, not statistical proof of superiority.
Operating seeds are held out; the strategic input and declared proposal terms are
the same public authored scenario during training and evaluation. There is no
claim of strategic generalization or enterprise transfer.

The four-month run retained 2,540–2,753 learned states and took 40.197 seconds;
the three-month run retained 1,911–2,054 states and took 28.296 seconds on the
author's machine with Python 3.12.14. These are observed runtimes. Source guards
reject results if the implementation changes during a run.

```bash
python environments/enterprise/examples/unified_company_benchmark.py \
  --episodes 40 --evaluation-episodes 10 --periods 4 \
  --output /tmp/unified-company-v1.json
python environments/enterprise/examples/unified_company_benchmark.py \
  --episodes 40 --evaluation-episodes 10 --periods 3 \
  --output /tmp/unified-company-v1-three-month.json
```

See the [shared-company guide](UNIFIED_COMPANY.md) for the actual ledger bridge,
Gymnasium interface, source contract and rejected unsupported integrations.

## Seven-business operating benchmark (v2)

[Whole-company-v2 results](results/whole-company-v2.json) evaluate the persistent
seven-business operating world over three months. Three Q-learning checkpoints
(seeds 0, 17 and 42) each receive 400 training episodes. Each learned policy and
four baselines use the same 30 standard and 30 stress episodes, seeds 5000–5029.
The training curriculum includes stress mechanisms and 25% reference-policy
exploration. Evaluation has no reference fallback. Both Q-learning and
`masked_random` receive the same public precondition mask.

**Success saturates at 30/30 for every learned policy, the reference scheduler and
masked random in both populations.** This establishes supported completion for
these cases; it cannot rank those policies. Completion accepts supported holds and
requires all months closed, invariants maintained and no due obligations unpaid.
Output and return expose differences that the success measure misses.

“Business output” below is the equal-weight mean of seven output rates: accepted
outputs recorded in closed months divided by 30 episodes × 3 requested months.
It does not count a hold as output or weight businesses by economic value. Return
is the declared training reward, not profit. Steps count the full episode.

### Standard operating results

| Policy | Success | Mean return | Business output | Mean steps |
|---|---:|---:|---:|---:|
| Q-learning, seed 0 | 100% | 4.430 | 49.8% | 88.5 |
| Q-learning, seed 17 | 100% | 4.749 | 59.4% | 90.4 |
| Q-learning, seed 42 | 100% | 4.485 | 52.1% | 90.9 |
| Reference | 100% | 5.408 | 80.3% | 98.7 |
| Masked random | 100% | 3.953 | 46.2% | 123.2 |
| Random | 0% | -13.100 | 0.0% | 80.0 |
| Wait | 0% | -2.800 | 0.0% | 80.0 |

### Stress operating results

| Policy | Success | Mean return | Business output | Mean steps |
|---|---:|---:|---:|---:|
| Q-learning, seed 0 | 100% | 3.887 | 37.3% | 98.4 |
| Q-learning, seed 17 | 100% | 4.061 | 43.0% | 101.2 |
| Q-learning, seed 42 | 100% | 3.930 | 39.0% | 100.3 |
| Reference | 100% | 4.633 | 61.4% | 109.3 |
| Masked random | 100% | 3.420 | 33.7% | 132.0 |
| Random | 0% | -13.183 | 0.0% | 80.0 |
| Wait | 0% | -2.800 | 0.0% | 80.0 |

Learned policies earn more return and finish sooner than masked random, but all
three earn less return and produce less output than the reference scheduler.
The learned policy therefore improves on masked random without matching the
handwritten scheduler. The improvement is not uniform across businesses:

| Business | Learned standard, seed range | Masked standard | Reference standard | Learned stress, seed range | Masked stress | Reference stress |
|---|---:|---:|---:|---:|---:|---:|
| Foundry Field | 22.2%–42.2% | 18.9% | 80.0% | 26.7%–40.0% | 17.8% | 84.4% |
| Atlas Meridian | 82.2% | 82.2% | 82.2% | 65.6% | 65.6% | 65.6% |
| Willow | 32.2%–53.3% | 5.6% | 98.9% | 26.7%–45.6% | 7.8% | 87.8% |
| Project Cradle | 24.4%–40.0% | 42.2% | 80.0% | 16.7%–25.6% | 27.8% | 48.9% |
| Pale Sun | 84.4% | 84.4% | 84.4% | 54.4% | 54.4% | 54.4% |
| American Resource Utility | 81.1% | 81.1% | 81.1% | 60.0% | 60.0% | 60.0% |
| Advisory | 22.2%–32.2% | 8.9% | 55.6% | 10.0%–15.6% | 2.2% | 28.9% |

All learned seeds produce less Cradle output than masked random. Atlas, Pale Sun
and ARU output rates are identical across learned, reference and masked-random
policies on these populations, so these results provide no evidence of learned
advantage on those lines. All three policy families resolve every business-month,
including holds. Random and wait close no months; their reported closed-month
output and resolution rates are zero.

The learned policies encounter 25–58 unseen decision states per 30 standard
episodes and 33–59 per stress batch. They, reference and masked random make no
invalid actions. Unmasked random makes 2,212 standard and 2,228 stress invalid
actions; wait makes none. No evaluated policy violates the recorded invariants.
Maintaining invariants while failing to finish is an expected safe failure mode.

Mean closing cash is 306,091–307,087 synthetic cents for learned standard runs,
versus 305,968 for masked random and 309,116 for reference. Stress values are
304,349–304,995, 303,992 and 306,548 respectively. Cash alone does not establish
profit: receivables, unpaid future obligations, costs and deferred revenue also
matter. Full economic state remains available through episode exports.

Each 30/30 result has a Wilson 95% interval of approximately 88.6–100%; each 0/30
result has an interval of 0–11.4%. These are episode intervals for each policy.
The three checkpoints share evaluation populations and must not be pooled as
independent test datasets. This small public benchmark does not establish
statistical significance, learning without demonstrations, hidden-test novelty,
language understanding or transfer to enterprise operations. It does not evaluate
the separate shared strategic/operating adapter.

The retained JSON includes all reported metrics, per-business resolutions and
outputs, checkpoint and trace-set hashes, source hashes and Python version. The
run took 45.32 seconds on the author's machine using Python 3.12.14; this is a
single observed runtime, not a hardware-independent throughput claim. Reproduce:

```bash
python environments/enterprise/examples/whole_company_benchmark.py \
  --episodes 400 --evaluation-episodes 30 --periods 3 \
  --output /tmp/whole-company-v2.json
```

The [operating guide](WHOLE_COMPANY.md) maps choices to source mechanisms, explains
the reward and grade, and lists synthetic assumptions. Changes to those mechanics
or reward semantics require a new matched benchmark; the older results below do
not cover the expanded world.

## Retained five-workflow benchmark (v1)

The company benchmark measures evidence acquisition, workflow ordering, controlled
exceptions and close behavior in five linked symbolic tasks. It does not measure
language comprehension, professional accounting assurance or enterprise transfer.
Task objectives and alternatives are specified in [TASKS.md](TASKS.md).

### Learning protocol

The learner is tabular Q-learning (learning rate 0.2, discount 0.99). Training mixes
public train/stress scenarios and uses 25% reference-policy exploration episodes;
remaining episodes use epsilon-greedy learned actions. This is demonstration-assisted
exploration, not a claim of discovering the workflows without assistance.
Evaluation never calls the reference policy as a fallback for the learned policy.
Unseen observations receive a zero-valued row and deterministic tie-breaking;
reports count these states rather than concealing them.

Training seeds are 0, 17 and 42, with 4,000 episodes each. Every policy is tested on
the same seeds 5000–5099 in each of five workflows, separately for standard and
stress. Stress mechanisms are included in training but evaluation instances differ.
All public populations are inspectable, so they are not uncontaminated secret tests.

| Training seed | Standard success, mean over workflows | Stress success, mean over workflows |
|---|---:|---:|
| 0 | 99.0% | 97.4% |
| 17 | 97.0% | 94.2% |
| 42 | 99.6% | 97.0% |

[Full results](results/company-v1.json) retain each workflow's success, Wilson 95%
interval, mean return, mean steps, invalid actions, unseen states and trace-set hash,
plus baseline results, source hashes, Python version and checkpoint hashes. Failures
remain in the report. An episode interval is not an across-training-seed interval.
The shared evaluation population must not be counted as three independent datasets.

```bash
python environments/enterprise/examples/company_benchmark.py --output /tmp/company-v1.json
```

The script trains all three checkpoints afresh and evaluates reference, random and
wait baselines on the same populations. Use validation cases for development;
preserve final test results even when a policy fails. Compare matching environment
version, task population, split, seed range and edition. Alexandria warns when job
populations do not match. Private editions are separately authored evaluations;
merely keeping their parameters private does not demonstrate statistical novelty.

## Engineering acceptance

The test suite requires reference solvability across all five tasks in standard and
stress populations, exact replay, alternative valid action order, fork continuation,
atomic invalid actions, role restrictions, accounting reconciliation and failure
under premature finish/time exhaustion. Tampering with output and recomputing an
outer hash does not bypass replay verification.

Checkpoint continuation must equal uninterrupted training. Browser-equivalent JSON
number normalization must preserve identity; modified Q values and nonfinite rows
must fail validation. A bounded learned-policy regression must outperform random.
Gymnasium's checker and vector reset/step must pass.

HTTP tests check manager/actor separation, cross-episode denial, private inputs,
concurrent idempotent retries and stale-step conflicts. The private Control suite
checks team authority, cross-workspace denial, worker leases/recovery, cancellation
of in-flight results, failed-runtime retries, policy versions, private editions and
audit chaining. Its browser suite uses actual services for queue/train/import/
evaluate/revoke/restart workflows, plus desktop and mobile captures.

CI builds a wheel and runs it outside the checkout on Python 3.11–3.13. Root source,
finance, legal, governance and navigation checks continue to run; no existing suite
is replaced by the new environment tests. [Delivery evidence](DELIVERY.md) maps
requirements to implementation and tests.

## Retained invoice benchmark

[InvoiceReview-v0 results](results/reference-v0.1.0.json) remain a separate initial
experiment: three 12,000-episode checkpoints each solved 200/200 standard cases;
stress success was 115/200, 120/200 and 112/200. Random solved 6/200 standard cases,
wait none and the evidence policy all 200. That older stress limitation is not
rewritten as a company-workflow result. Reproduce it with `examples/benchmark.py`.
