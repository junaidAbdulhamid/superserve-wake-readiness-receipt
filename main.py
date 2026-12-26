"""Offline readiness receipts for explicit synthetic VM wake attempts."""
import argparse
import json
import sys


def fields(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("unexpected or missing fields")


def identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected an identifier")
    return value


def tick(value):
    if type(value) is not int or value < 0:
        raise ValueError("expected a nonnegative integer")
    return value


def analyze(data):
    fields(data, ("attempts",))
    attempts = data["attempts"]
    if not isinstance(attempts, list) or not attempts:
        raise ValueError("expected nonempty attempts list")
    seen = set()
    rows = []
    for attempt in attempts:
        fields(attempt, ("wake_id", "vm_id", "probe_id", "request_ms",
                         "observed_until_ms", "budget_ms", "observations"))
        wake = identifier(attempt["wake_id"])
        vm = identifier(attempt["vm_id"])
        probe = identifier(attempt["probe_id"])
        if wake in seen:
            raise ValueError("duplicate wake_id")
        seen.add(wake)
        start = tick(attempt["request_ms"])
        end = tick(attempt["observed_until_ms"])
        budget = tick(attempt["budget_ms"])
        if end < start:
            raise ValueError("observation window ends before request")
        obs = attempt["observations"]
        if not isinstance(obs, list):
            raise ValueError("expected observations list")
        active, probes = [], []
        excluded = 0
        unique = set()
        duplicates = 0
        for event in obs:
            if not isinstance(event, dict):
                raise ValueError("expected observation object")
            kind = event.get("kind")
            common = ("kind", "wake_id", "vm_id", "ms")
            if kind == "active":
                fields(event, common)
            elif kind == "probe":
                fields(event, (*common, "probe_id", "invocation_id", "started_ms", "exit_code"))
                identifier(event["probe_id"])
                identifier(event["invocation_id"])
                pstart = tick(event["started_ms"])
                code = tick(event["exit_code"])
                if pstart > tick(event["ms"]) or code > 255:
                    raise ValueError("invalid probe interval or status")
            else:
                raise ValueError("unknown observation kind")
            eid = identifier(event["wake_id"])
            evm = identifier(event["vm_id"])
            when = tick(event["ms"])
            signature = tuple(sorted(event.items()))
            if signature in unique:
                duplicates += 1
                continue
            unique.add(signature)
            if eid != wake or evm != vm or not start <= when <= end:
                excluded += 1
                continue
            if kind == "active":
                active.append(when)
            elif event["probe_id"] != probe or pstart < start:
                excluded += 1
            else:
                probes.append(event)
        first_active = min(active, default=None)
        matched = [p for p in probes if first_active is not None
                   and p["started_ms"] >= first_active]
        # Contradictory terminal evidence for one invocation is fail-closed.
        outcomes = {}
        for p in matched:
            key = p["invocation_id"]
            outcomes.setdefault(key, set()).add((p["started_ms"], p["ms"], p["exit_code"]))
        contradiction = any(len(codes) > 1 for codes in outcomes.values())
        successes = [p["ms"] for p in matched if p["exit_code"] == 0]
        latency = None if not successes or contradiction else min(successes) - start
        if contradiction:
            state = "CONFLICTING_PROBE"
        elif first_active is None:
            state = "MISSING_ACTIVE"
        elif latency is None:
            state = "NO_SUCCESSFUL_PROBE"
        elif latency > budget:
            state = "OVER_BUDGET"
        else:
            state = "READY"
        rows.append({
            "wake_id": wake, "status": state, "budget_ms": budget,
            "request_to_active_ms": None if first_active is None else first_active - start,
            "request_to_first_success_ms": latency,
            "excluded_observations": excluded, "duplicate_observations": duplicates,
            "failed_matched_probes": sum(p["exit_code"] != 0 for p in matched),
        })
    ready = sum(row["status"] == "READY" for row in rows)
    return {"status": "READY" if ready == len(rows) else "HOLD",
            "ready": ready, "total": len(rows), "attempts": rows}


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace")
    options = parser.parse_args()
    try:
        with open(options.trace, encoding="utf-8") as f:
            report = analyze(json.load(f, object_pairs_hook=reject_duplicates))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["status"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
