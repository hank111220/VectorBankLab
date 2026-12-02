"""Cycle-level, finite-queue shared-bank evaluator."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import ceil
from statistics import mean

from .data import semantic_digest


BASELINE_POLICIES = ("low_fifo", "xor_fifo", "low_window")
POLICIES = (*BASELINE_POLICIES, "xor_window")


@dataclass(frozen=True)
class Config:
    banks: int = 8
    issue_width: int = 2
    bank_latency: int = 2
    queue_capacity: int = 32
    window: int = 8
    age_guard: int = 16
    xor_shift: int = 3

    @classmethod
    def from_dict(cls, raw: dict) -> "Config":
        allowed = set(cls.__dataclass_fields__)
        if set(raw) - allowed:
            raise ValueError(f"Unknown config keys: {sorted(set(raw) - allowed)}")
        if any(not isinstance(v, int) or isinstance(v, bool) for v in raw.values()):
            raise ValueError("Configuration values must be integers")
        config = cls(**raw)
        if config.banks < 2 or config.banks & (config.banks - 1):
            raise ValueError("banks must be a power of two, at least 2")
        if not 1 <= config.issue_width <= config.banks:
            raise ValueError("issue_width must be between 1 and banks")
        if min(config.bank_latency, config.queue_capacity, config.window, config.age_guard) < 1:
            raise ValueError("latency, queue, window, and age_guard must be positive")
        if config.window > config.queue_capacity or config.xor_shift < 1:
            raise ValueError("window must fit queue; xor_shift must be positive")
        return config

    def as_dict(self) -> dict:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


def bank_for(address: int, policy: str, config: Config) -> int:
    mask = config.banks - 1
    if policy.startswith("xor_"):
        return (address ^ (address >> config.xor_shift)) & mask
    return address & mask


def percentile(sorted_values: list[int], pct: float) -> int:
    return sorted_values[max(0, ceil(pct * len(sorted_values)) - 1)]


def simulate(requests: list[dict], policy: str, config: Config) -> dict:
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy: {policy}")
    if not requests:
        raise ValueError("Empty request list")
    window_policy = policy.endswith("_window")
    queue: list[dict] = []
    next_request = 0
    completions: list[dict] = []
    cycle_rows: list[dict] = []
    bank_free = [0] * config.banks
    cycle = 0
    candidate_checks = bypasses = guard_stalls = 0
    last_arrival = requests[-1]["arrival"]
    safety_limit = last_arrival + len(requests) * config.bank_latency + len(requests) + 2

    while len(completions) < len(requests):
        if cycle > safety_limit:
            raise RuntimeError("Simulation exceeded conservative completion bound")
        admitted = 0
        while (
            next_request < len(requests)
            and requests[next_request]["arrival"] <= cycle
            and len(queue) < config.queue_capacity
        ):
            req = dict(requests[next_request])
            req["admitted"] = cycle
            queue.append(req)
            next_request += 1
            admitted += 1

        issued: list[dict] = []
        used_banks: set[int] = set()
        while len(issued) < config.issue_width and queue:
            eligible_count = 1 if not window_policy else min(config.window, len(queue))
            head = queue[0]
            guard_active = window_policy and cycle - head["arrival"] >= config.age_guard
            candidate_indices = range(1 if guard_active else eligible_count)
            choices: list[tuple[int, int, int]] = []
            window_banks = [bank_for(req["address"], policy, config) for req in queue[:eligible_count]]
            pressure = Counter(window_banks) if window_policy else None
            for idx in candidate_indices:
                req = queue[idx]
                bank = window_banks[idx]
                candidate_checks += 1
                if bank_free[bank] <= cycle and bank not in used_banks:
                    choices.append((-(pressure[bank] if pressure is not None else 1), req["request_id"], idx))
            if not choices:
                if guard_active:
                    guard_stalls += 1
                break
            if window_policy:
                _, _, selected_index = min(choices)
            else:
                selected_index = 0
            if selected_index:
                bypasses += 1
            req = queue.pop(selected_index)
            bank = bank_for(req["address"], policy, config)
            used_banks.add(bank)
            bank_free[bank] = cycle + config.bank_latency
            event = {
                **req,
                "policy": policy,
                "bank": bank,
                "issue": cycle,
                "complete": cycle + config.bank_latency,
                "upstream_wait": req["admitted"] - req["arrival"],
                "queue_wait": cycle - req["admitted"],
                "total_wait": cycle - req["arrival"],
            }
            completions.append(event)
            issued.append(event)
        cycle_rows.append(
            {
                "cycle": cycle,
                "admitted": admitted,
                "queue_end": len(queue),
                "issued": len(issued),
                "banks": ";".join(str(x["bank"]) for x in issued),
                "request_ids": ";".join(str(x["request_id"]) for x in issued),
            }
        )
        cycle += 1

    completions.sort(key=lambda x: x["request_id"])
    start = requests[0]["arrival"]
    makespan = max(x["complete"] for x in completions) - start
    waits = sorted(x["total_wait"] for x in completions)
    summary = {
        "policy": policy,
        "request_count": len(requests),
        "makespan_cycles": makespan,
        "throughput_requests_per_cycle": len(requests) / makespan,
        "wait_p50_cycles": percentile(waits, 0.5),
        "wait_p95_cycles": percentile(waits, 0.95),
        "wait_max_cycles": waits[-1],
        "mean_wait_cycles": mean(waits),
        "mean_upstream_wait_cycles": mean(x["upstream_wait"] for x in completions),
        "mean_queue_wait_cycles": mean(x["queue_wait"] for x in completions),
        "issue_slot_utilization": len(requests) / (makespan * config.issue_width),
        "bank_occupancy_fraction": len(requests) * config.bank_latency / (makespan * config.banks),
        "candidate_checks": candidate_checks,
        "checks_per_request": candidate_checks / len(requests),
        "bypasses": bypasses,
        "age_guard_stalls": guard_stalls,
        "semantic_digest": semantic_digest(completions),
    }
    return {"summary": summary, "events": completions, "cycles": cycle_rows}


def verify_simulation(requests: list[dict], result: dict, config: Config) -> list[str]:
    """Check service, identity, timing, and trace semantics independently of policy."""
    errors: list[str] = []
    events = result["events"]
    if len(events) != len(requests):
        errors.append("Request count changed")
    original_ids = {x["request_id"] for x in requests}
    completed_ids = [x["request_id"] for x in events]
    if len(set(completed_ids)) != len(completed_ids) or set(completed_ids) != original_ids:
        errors.append("Requests missing or duplicated")
    by_id = {x["request_id"]: x for x in requests}
    occupied: set[tuple[int, int]] = set()
    per_cycle: Counter = Counter()
    queue_changes: Counter = Counter()
    for event in events:
        source = by_id.get(event["request_id"])
        if source is None:
            continue
        if any(event[key] != source[key] for key in source):
            errors.append("Input fields changed")
        if not source["arrival"] <= event["admitted"] <= event["issue"]:
            errors.append("Admission/issue before arrival")
        if event["complete"] != event["issue"] + config.bank_latency:
            errors.append("Completion latency changed")
        if event["bank"] != bank_for(event["address"], event["policy"], config):
            errors.append("Bank mapping changed")
        if (event["upstream_wait"] != event["admitted"] - event["arrival"] or
                event["queue_wait"] != event["issue"] - event["admitted"] or
                event["total_wait"] != event["issue"] - event["arrival"]):
            errors.append("Wait fields inconsistent")
        if event["policy"] != result["summary"]["policy"]:
            errors.append("Event policy inconsistent")
        queue_changes[event["admitted"]] += 1
        queue_changes[event["issue"] + 1] -= 1
        per_cycle[event["issue"]] += 1
        for cycle in range(event["issue"], event["complete"]):
            cell = (event["bank"], cycle)
            if cell in occupied:
                errors.append("Single-port bank overlap")
            occupied.add(cell)
    if per_cycle and max(per_cycle.values()) > config.issue_width:
        errors.append("Issue width exceeded")
    queue_depth = 0
    for cycle in sorted(queue_changes):
        queue_depth += queue_changes[cycle]
        if queue_depth > config.queue_capacity:
            errors.append("Queue capacity exceeded")
    if (semantic_digest(sorted(events, key=lambda x: x["request_id"])) != semantic_digest(requests) or
            result["summary"]["semantic_digest"] != semantic_digest(requests)):
        errors.append("Read-value digest changed")
    return sorted(set(errors))
