"""Small public SCENARIO example, authored independently of private calibration.

Every amount, person placeholder, incentive, and proposal is a pedagogical input.
The single public binding identifies Sable Harbor's existing legal-name source;
it supplies no evidence for the synthetic financial or governance parameters.
SUB_HEAD follows the implemented ARU President/COO default; merely declaring ARU
does not assign it opening balances, business activity or an appointed occupant.
"""


def example():
    basis = {
        "fact_state": "SCENARIO",
        "rationale": "New public demonstration parameter; not company history or a forecast.",
    }
    directors = [
        {
            "director_id": "DIR-" + letter,
            "name": "SCENARIO director " + letter,
            "seat_class": "INDEPENDENT",
            "committees": ["FI", "AC", "CHC", "GN", "TO"],
            "incentives": [
                {
                    "matter_class": "CAPITAL_PROJECT",
                    "rationale": (
                        "Declared demonstration rule: support complete capital proposals "
                        "within the stated envelope."
                    ),
                    "clauses": [
                        {"when": {"cmp": ["matter.commitment_usd", "<=", 10000]}, "vote": "YES"}
                    ],
                }
            ],
            "basis": basis,
        }
        for letter in "ABCDEFGHI"
    ]
    scenario = {
        "classification": "SCENARIO_COMPANY_PATH",
        "scenario_id": "PUBLIC-STRATEGIC-EXAMPLE",
        "scenario_version": "1.0.0",
        "seed": 17,
        "mode": "DETERMINISTIC",
        "purpose": (
            "New public mechanics demonstration. All balances and proposals are SCENARIO, "
            "not actual company activity."
        ),
        "canon": {
            "public_repository": "SquirmyWormy275/SABLEHARBOR",
            "public_commit": "6dc163b85b6ee9ed6c3617996ea400e3a75c53e9",
            "facts": [
                {
                    "fact_id": "PUBLIC_LEGAL_NAME",
                    "path": "enterprise/closeout/source/capital_register.json",
                    "json_pointer": "/legal_name",
                    "value": "Sable Harbor, LLC",
                    "fact_state": "LOCKED",
                }
            ],
        },
        "start": "2026-06-30",
        "months": 12,
        "entities": [
            {"entity_id": entity, "federal_taxpayer": False, "basis": basis}
            for entity in ("SHI", "ARU")
        ],
        "holders": [
            {
                "holder_id": "SCENARIO-HOLDER",
                "name": "SCENARIO holder",
                "units": 100000000,
                "basis": basis,
            }
        ],
        "designations": [],
        "instruments": [],
        "lines": [
            {
                "line_id": "EXAMPLE_SERVICE",
                "entity_id": "SHI",
                "status": "OPERATING",
                "plan": [
                    {"month": "2026-07", "revenue": "1000", "operating_cost": "600", "capex": "0"}
                ],
                "run_rate_after": {
                    "month": "2026-07",
                    "revenue": "1000",
                    "operating_cost": "600",
                    "capex": "0",
                },
                "collection_lag_months": 1,
                "basis": basis,
            }
        ],
        "opening": {
            "as_of": "2026-06-30",
            "balances": {"SHI": {"CASH": "100000", "PAID_IN_CAPITAL": "-100000"}},
            "reported_quarters": [],
            "basis": basis,
        },
        "seats": [
            {
                "seat": seat,
                "entity_id": "ARU" if seat == "SUB_HEAD" else "SHI",
                "person": None,
                "start": None,
                "basis": basis,
            }
            for seat in ["CEO", "CFO", "GC", "SUB_HEAD"]
        ],
        "directors": directors,
        "materiality": {
            "overall": "1000",
            "performance": "750",
            "clearly_trivial": "50",
            "benchmark": "SCENARIO evaluation threshold, no assurance claim",
            "basis": basis,
        },
        "policy": {"liquidity_watch_headroom": "1000", "projection_months": 12, "basis": basis},
    }
    action = {
        "event_id": "A5-EXAMPLE-CAPITAL",
        "kind": "A5_CAPITAL_PROJECT",
        "effective_at": "2026-08-20",
        "sponsor": "DIR-A",
        "rationale": (
            "SCENARIO illustration of an authored capital proposal with actual cash "
            "and board consequences."
        ),
        "payload": {
            "project_id": "EXAMPLE-CAPITAL",
            "entity_id": "SHI",
            "name": "SCENARIO equipment design",
            "band": 2,
            "case_complete": True,
            "commitment_date": "2026-08-20",
            "phases": [
                {
                    "phase_id": "DESIGN",
                    "budget": "2000",
                    "payment_lag_months": 1,
                    "schedule": {"2026-09": "2000"},
                }
            ],
        },
    }
    return {"scenario": scenario, "forks": {"AUTHORED-CAPITAL-PROPOSAL": [action]}}
