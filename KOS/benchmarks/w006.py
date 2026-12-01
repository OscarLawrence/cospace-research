"""Replay with python3 -B benchmarks/w006.py; no adapter is run.

The CLI reads the checkout's live default store, not a pinned snapshot. Counts
may change with the store; W-006 need only exist, not be active. This measures
scripted invocation and decoding, not OpenCode behavior, latency, permissions,
or usability. CLI argv tokens and adapter argument fields are different units,
not a savings metric. Only response fields relevant to this replay are checked
and summarized; atom payloads and stderr are never printed.
"""

import json
import os
from pathlib import Path
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
WORK_ID = "W-006"
DEPTH = 2
TIMEOUT_SECONDS = 10
CLI_PREFIX = ("-B", "-m", "kos")
CASES = (
    (("validate",), "kos_validate", {}),
    (("backlog",), "kos_backlog", {}),
    (("context", WORK_ID, "--depth", str(DEPTH)), "kos_context", {"id": WORK_ID, "depth": DEPTH}),
)


def require(condition):
    if not condition:
        raise ValueError("unexpected response shape")


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def atom_shape(atom):
    return (
        isinstance(atom, dict) and isinstance(atom.get("id"), str) and bool(atom["id"])
        and isinstance(atom.get("kind"), str) and bool(atom["kind"])
        and integer(atom.get("revision"), 1)
    )


def summarize(command, result):
    if command == "validate":
        require(isinstance(result, dict) and result.keys() == {"atoms", "revisions"})
        require(all(integer(value) for value in result.values()))
        require(result["revisions"] >= result["atoms"])
        return result
    if command == "backlog":
        require(isinstance(result, list))
        for atom in result:
            require(atom_shape(atom) and atom["kind"] == "work")
            work = atom.get("work")
            require(isinstance(work, dict) and work.get("state") in ("ready", "active", "blocked"))
        return {"work_count": len(result)}
    require(isinstance(result, dict) and result.keys() == {"root", "nodes", "truncated"})
    require(result["root"] == WORK_ID and type(result["truncated"]) is bool)
    nodes = result["nodes"]
    require(isinstance(nodes, list))
    roots = []
    for node in nodes:
        require(isinstance(node, dict) and node.keys() == {"distance", "atom"})
        require(integer(node["distance"]) and node["distance"] <= DEPTH)
        require(atom_shape(node["atom"]))
        if node["distance"] == 0:
            roots.append(node["atom"])
    require(len(roots) == 1 and roots[0]["id"] == WORK_ID and roots[0]["kind"] == "work")
    return {"root": WORK_ID, "node_count": len(nodes), "truncated": result["truncated"]}


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def reject_constant(_):
    raise ValueError("non-JSON constant")


def observe(args, env):
    # Use a portable placeholder for sys.executable in the report, not a host path.
    argv = [*CLI_PREFIX, *args]
    row = {
        "argv": ["<sys.executable>", *argv],
        "argv_tokens": len(argv) + 1,
        "command_argv_tokens": len(args),
        "exit_code": None,
        "stdout_json_decodes": 0,
    }
    try:
        result = subprocess.run(
            [sys.executable, *argv], cwd=PROJECT, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:
        return {**row, "error": "timeout"}
    except OSError:
        return {**row, "error": "launch_failed"}
    row["exit_code"] = result.returncode
    if result.returncode != 0:
        return {**row, "error": "nonzero_exit"}
    if result.stderr:
        return {**row, "error": "unexpected_stderr"}
    try:
        decoded = json.loads(
            result.stdout.decode("utf-8"), object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (ValueError, RecursionError):
        return {**row, "error": "invalid_stdout_json"}
    row["stdout_json_decodes"] = 1
    try:
        row["decoded_result"] = summarize(args[0], decoded)
    except ValueError:
        return {**row, "error": "unexpected_response_shape"}
    return row


def main():
    env = os.environ.copy()
    # Ignore ambient KOS_ROOT so cwd and the CLI default select PROJECT/knowledge.
    env.pop("KOS_ROOT", None)
    observations = [observe(args, env) for args, _, _ in CASES]
    successful = sum("error" not in row for row in observations)
    modeled = [
        {"tool": tool, "arguments": fields, "semantic_fields": len(fields)}
        for _, tool, fields in CASES
    ]
    report = {
        "cli": {
            "store": "project default (knowledge); ambient KOS_ROOT ignored",
            "timeout_seconds_per_call": TIMEOUT_SECONDS,
            "observations": observations,
            "successful_invocations": successful,
            "stdout_json_decodes": sum(row["stdout_json_decodes"] for row in observations),
            "argv_tokens": sum(row["argv_tokens"] for row in observations),
            "command_argv_tokens": sum(row["command_argv_tokens"] for row in observations),
        },
        "adapter_model": {
            "status": "proposed; not implemented or tested",
            "calls": modeled,
            "modeled_invocations": len(modeled),
            "semantic_fields": sum(row["semantic_fields"] for row in modeled),
        },
        "comparison": "scripted 1:1 call shapes; argv tokens and fields are not equivalent units",
    }
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    return int(successful != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
