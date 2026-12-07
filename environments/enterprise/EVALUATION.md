# Evaluation and release criteria

The first benchmark measures evidence acquisition and invoice disposition in a
small authored world. It does not measure accounting certification, free-form
reasoning, production ERP integration, or transfer to customer data.

## Task card

- **Objective:** disposition an invoice using received supporting records.
- **Inputs:** invoice at reset; three independently delayed evidence requests.
- **Actions:** request, wait, approve, reject duplicate, escalate.
- **Mechanisms:** invoice/order price agreement, invoice/receipt quantity agreement,
  complete prior-payment lookup, missing-record escalation, balanced approval posting.
- **Variations:** clean, duplicate, price discrepancy, quantity discrepancy; stress
  adds longer delays, absent records, and combined discrepancies.
- **Truth provenance:** newly authored Apache-licensed fixture generator. No private
  assessment keys or company-record excerpts.
- **Solution:** the `evidence` baseline uses only actor observations. Tests exercise
  it across all four split namespaces, including combined/missing cases.
- **Grader negatives:** correct guesses without evidence, premature approvals,
  duplicates, repeated requests, unsupported escalation, and time exhaustion.
- **Limitations:** identical record IDs and a compact symbolic observation simplify
  discovery; amounts vary but do not alter decision complexity. No expert-review or
  empirical realism claim is made.

## Reproducibility

Pin engine, generator, reward, Python/package versions, training seed, checkpoint
hash, evaluation split and seed range. Record random, wait, and evidence baselines
alongside learned policies. Evaluate several independently trained checkpoints;
do not choose the best test seed after inspecting final results. Public test inputs
are available by design and cannot establish freedom from training contamination.

Success requires correct disposition plus supporting evidence. Keep reward separate
from success, steps, unsupported decisions, and timeouts. Report stress results
separately; they must not be hidden inside an overall average. Publish failures
and assumptions. The episode confidence interval is not an across-training-seed
confidence interval.

## Engineering acceptance

Gymnasium's environment checker passes. Actor observations contain no hidden
labels. Manager-only exports are inaccessible with episode credentials. A retry
does not execute twice; concurrent stale actions cannot overwrite state. Restart
preserves the run. Replay rejects modified outputs even when an attacker recomputes
the outer checksum. Approved postings balance and never overwrite company records.

The dedicated CI job builds and installs a wheel outside the source package and
runs a standalone episode/replay. It runs the same engine tests and a bounded
training regression. Full commercial release additionally requires the milestones
in [architecture](ARCHITECTURE.md).

## Recorded initial experiment

[Machine-readable results](results/reference-v0.1.0.json) include engine/learner source
hashes, checkpoint hashes, Python version, seeds, and per-split metrics. Training
seeds 0, 17, and 42 each received 12,000 episodes. Standard test success was 200/200
for all three; stress success was 115/200, 120/200, and 112/200. Random solved 6/200
standard tests, wait solved none, and the evidence policy solved all 200. The gap
under stress remains a concrete limitation. The test set was shared across runs;
these are not 600 independent task instances. Run `examples/benchmark.py` to reproduce.
