"""Command-line workflow (used by the project skills and for quick checks).

  python -m cra demo                         analyze the synthetic demo company
  python -m cra analyze AAPL --years 5       analyze a supported company from live SEC data
  python -m cra analyze KO --out exports/KO.zip
  python -m cra demo --facts                 print every selected input with provenance
  python -m cra verify-ciks                  re-check ticker -> CIK against the SEC's official file
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config, fmt
from .companies import SEC_TICKERS_URL, SUPPORTED, verify_ciks
from .export import bundle_zip, facts_frame
from .memo import deterministic_memo
from .metrics import METRICS
from .pipeline import analyze, fetch_live, load_demo
from .rules import RULE_DEFS, coverage
from .sec_client import SecClient, SecError


def _client() -> SecClient:
    return SecClient(config.sec_user_agent(), config.CACHE_DIR, config.sec_cache_ttl_hours())


def report(a) -> str:
    w = 14
    out = [f"{a.company.name} ({a.company.ticker})  source={a.source}  retrieved={a.retrieved_at}  "
           f"methodology=v{a.methodology_version}"]
    out.append("".ljust(24) + "".join(str(p).rjust(w) for p in a.periods))
    for key in ("revenue", "net_income", "operating_cash_flow", "total_assets", "total_liabilities",
                "shareholders_equity"):
        out.append(key.ljust(24) + "".join(
            ((fmt.usd(f.value) + ("*" if f.derived else "")) if (f := a.fact(key, p)).ok else f.status).rjust(w)
            for p in a.periods))
    for d in METRICS:
        out.append(d.metric_id.ljust(24) + "".join(
            (fmt.metric_value(m.value, d.unit) if (m := a.metric(d.metric_id, p)).ok else m.status[:12]).rjust(w)
            for p in a.periods))
    out.append("(* = derived from the balance-sheet identity)")
    out.append("\nTriggered flags:")
    out += [f"  {r.period_end}  {RULE_DEFS[r.rule_id].name}: {r.detail}" for r in a.rules if r.status == "triggered"] \
        or ["  none (not a finding of low risk)"]
    out.append("\nData-quality issues:")
    out += [f"  [{i.severity}] {i.category}: {i.message}" for i in a.issues] or ["  none detected"]
    cov = coverage(a.metrics, a.rules)
    out.append(f"\nCoverage: {cov['metrics_computed']}/{cov['metrics_total']} metrics, "
               f"{cov['rules_evaluated']}/{cov['rules_total']} rule checks evaluated, "
               f"{cov['rules_triggered']} triggered.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cra", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("demo", "analyze"):
        p = sub.add_parser(name)
        if name == "analyze":
            p.add_argument("ticker", choices=sorted(SUPPORTED), type=str.upper)
        p.add_argument("--years", type=int, default=5, choices=range(1, 6), metavar="1-5")
        p.add_argument("--out", type=Path, help="write the analysis bundle (.zip) here")
        p.add_argument("--memo", action="store_true", help="print the deterministic memo too")
        p.add_argument("--facts", action="store_true", help="print every selected fact with tag, period, accession")
    sub.add_parser("verify-ciks")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "verify-ciks":
            problems = verify_ciks(_client().get_json(SEC_TICKERS_URL).data)
            print("\n".join(problems) or f"All {len(SUPPORTED)} CIKs match {SEC_TICKERS_URL}")
            return 1 if problems else 0
        bundle = load_demo() if args.cmd == "demo" else fetch_live(args.ticker, _client(), args.years)
    except SecError as e:
        print(f"SEC error: {e}", file=sys.stderr)
        return 2
    a = analyze(bundle, args.years)
    print(report(a))
    memo = deterministic_memo(a)
    if args.facts:
        cols = ["evidence_id", "status", "value_usd", "taxonomy", "tag", "period_start", "period_end", "accession",
                "derived_from"]
        print()
        print(facts_frame(a)[cols].to_string(index=False))
    if args.memo:
        print("\n" + memo)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(bundle_zip(a, memo))
        print(f"\nBundle written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
