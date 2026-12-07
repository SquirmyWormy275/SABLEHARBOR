# Public environment and commercial Control boundary

Owner direction recorded 2026-12-06: improve public SABLE HARBOR as an open-source
learning environment; retain Alexandria as the commercial control panel. The owner
selected Apache-2.0 for public software. This is product architecture, not an
in-universe company event or promotion of scenario outcomes into company history.

## Public, independently usable

The environment runtime, schemas, action/observation contract, public fixture
generators, public graders, training examples, Gymnasium adapter, reference HTTP
service, tests, and documentation live here. Public baseline results are reproducible.
No call to Alexandria is required to create, train, evaluate, or replay a public run.

## Private commercial product

Alexandria consumes the public API to manage experiments and inspect results.
Its private source workbench, administrative UI, customer-specific integrations,
private task editions, evaluator keys, and commercial operations stay outside this
repository. Private tasks must eventually plug into a separately validated extension
contract; the reference runtime currently admits only the packaged public task.

The private Company paths simulator is not copied into this release. Its authored
scenarios, evaluator material, and assumptions require an explicit source-by-source
review before any future reusable mechanism extraction. The public invoice engine
is newly authored and contains none of those inputs.

## Deployment boundary

The reference server accepts bounded actions, not untrusted executable agents.
The agent runs in a separate process and sees only its episode API. SQLite uses
atomic writes and preserves replayable state across restart. A dedicated instance
has one manager authority and many independent episode credentials; it does not
implement organizations, SSO, tenant entitlements, TLS termination, billing, a job
queue, distributed workers, or an arbitrary-code sandbox. Host administrators can
read its database. These limits must remain visible in any commercial pilot.

## Next releases, with acceptance evidence

1. Add source-bound transaction cases through explicit content permissions and
   lineage; preserve the two alternative company histories separately.
2. Add independent task author/reviewer workflows, alternative-solution checks,
   and measured grader disagreement before promising expert-reviewed benchmarks.
3. Add private task plugins and test their evaluator isolation before hosting keys.
4. Add durable job scheduling, cancellation, per-customer capacity, exports, retention,
   and restore drills before offering a managed multi-customer service.
5. Add held-out task families and multiple training seeds; demonstrate transfer
   before claiming enterprise capability or generalization.
6. Extract reviewed company-path mechanics, then connect temporal financial and
   operational tasks. No automatic canon promotion or imported private keys.

An implementation is complete only when its runnable behavior and tests are
present. This list is remaining work, not a claim that those features exist.
