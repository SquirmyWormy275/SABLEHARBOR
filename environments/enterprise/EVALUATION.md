# Evaluation and release evidence

The company benchmark measures evidence acquisition, workflow ordering, controlled
exceptions and close behavior in five linked symbolic tasks. It does not measure
language comprehension, professional accounting assurance or enterprise transfer.
Task objectives and alternatives are specified in [TASKS.md](TASKS.md).

## Learning protocol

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
