"""Static checks on workflow/clips-autopilot.workflow.json (no n8n needed).

    python tests/check_workflow.py

Verifies that the file is valid JSON in the shape `n8n import:workflow`
expects, that every connection points at a node that exists, that no node
carries credentials or a hard-coded absolute path, and that every script the
workflow runs exists in this repository.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "workflow", "clips-autopilot.workflow.json")


def main():
    problems = []
    with open(PATH, encoding="utf-8") as f:
        wf = json.load(f)
    for key in ("name", "nodes", "connections"):
        if key not in wf:
            problems.append(f"missing top-level key: {key}")
    names = [n.get("name") for n in wf["nodes"]]
    if len(names) != len(set(names)):
        problems.append("duplicate node names")
    for n in wf["nodes"]:
        for key in ("name", "type", "typeVersion", "position", "parameters"):
            if key not in n:
                problems.append(f"node {n.get('name')!r} lacks {key}")
        if n.get("credentials"):
            problems.append(f"node {n['name']!r} carries credentials")
    for src, outs in wf["connections"].items():
        if src not in names:
            problems.append(f"connection from unknown node {src!r}")
        for branch in outs.get("main", []):
            for link in branch:
                if link["node"] not in names:
                    problems.append(f"{src!r} connects to unknown node {link['node']!r}")
    text = json.dumps(wf)
    if re.search(r"[A-Za-z]:[\\/]{1,2}Users", text.replace("\\\\", "\\")):
        problems.append("absolute Windows user path found")
    scripts = set(re.findall(r'python \\"([A-Za-z0-9_./-]+\.py)\\"', text))
    for s in sorted(scripts):
        if not os.path.exists(os.path.join(ROOT, s)):
            problems.append(f"workflow runs {s} but it is not in the repository")
    print(f"{len(names)} nodes, {len(scripts)} distinct scripts referenced")
    if problems:
        print("\n".join("PROBLEM: " + p for p in problems))
        return 1
    print("workflow checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
