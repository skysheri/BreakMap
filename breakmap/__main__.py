import argparse, json, sys
from pathlib import Path
from .core import analyze
from .report import render

def main(argv=None):
    p=argparse.ArgumentParser(description="Trace the possible blast radius of Python changes without executing project code.")
    p.add_argument("root", nargs="?", default=".")
    p.add_argument("--base", help="Compare a Git commit against the working tree.")
    p.add_argument("--changed", action="append", default=[], help="Workspace-relative changed file; repeatable.")
    p.add_argument("--depth", type=int, default=20)
    p.add_argument("--json", type=Path, dest="json_out")
    p.add_argument("--html", type=Path)
    p.add_argument("--fail-risk", type=int)
    a=p.parse_args(argv)
    if not 0 <= a.depth <= 100 or a.fail_risk is not None and not 0 <= a.fail_risk <= 100: p.error("depth and risk threshold must be 0–100")
    try:
        r=analyze(a.root,a.base,a.changed,a.depth)
        if a.json_out:
            with a.json_out.open("x", encoding="utf-8") as f: f.write(json.dumps(r,indent=2,ensure_ascii=True)+"\n")
        if a.html:
            with a.html.open("x", encoding="utf-8") as f: f.write(render(r))
        print(f"Risk: {r['risk']}/100 | changed: {len(r['changed'])} | reachable: {len(r['nodes'])} | suggested tests: {len(r['tests'])}")
        print("Static analysis is advisory, not a guarantee of correctness.")
        return int(a.fail_risk is not None and r["risk"] >= a.fail_risk)
    except (OSError, ValueError, RuntimeError, __import__("subprocess").SubprocessError) as e:
        print(f"Analysis failed: {type(e).__name__}",file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
