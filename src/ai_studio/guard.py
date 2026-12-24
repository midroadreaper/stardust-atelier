"""Pure auto-stop, wake-admission, and per-account CU ledger rules.

Derived in part from FireTable/comfy-colab-kit v0.6.0 (MIT License, Copyright (c) 2026 FireTable),
adapted for AI Studio's per-account independent accounting, first-GPU-test cap, and archive-before-stop gate.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path

from .config import BudgetPolicy


class RuntimeState(str, Enum):
    SLEEPING = "sleeping"
    ALLOCATING = "allocating"
    INSTALLING = "installing"
    DOWNLOADING = "downloading"
    BOOTING = "booting"
    READY = "ready"
    STOPPING = "stopping"
    FAILED = "failed"


@dataclass(frozen=True)
class GuardSnapshot:
    now: float
    state: RuntimeState
    state_since: float
    session_started: float | None
    last_activity: float
    queue_busy: bool
    archiving_pending: bool
    extends_used: int
    cu_today: float
    cu_month: float
    cu_balance: float | None
    is_first_gpu_test: bool = False


@dataclass(frozen=True)
class GuardDecision:
    stop: bool
    reason: str = ""
    warn: str = ""
    remaining_s: float | None = None
    defer_for_archive: bool = False


def session_limit_s(policy: BudgetPolicy, extends_used: int, is_first_gpu_test: bool = False) -> float:
    base_s = (
        policy.first_gpu_test_limit_min * 60.0
        if is_first_gpu_test
        else policy.max_session_hours * 3600.0
    )
    return base_s + extends_used * policy.extend_hours * 3600.0


def can_extend(policy: BudgetPolicy, extends_used: int) -> bool:
    return extends_used < policy.extend_max_times


def admit_wake(
    policy: BudgetPolicy,
    cu_today: float,
    cu_month: float,
    cu_balance: float | None,
) -> tuple[bool, str]:
    """Check per-account budget and minimum CU floor before provisioning a runtime."""
    if policy.daily_cu_budget and cu_today >= policy.daily_cu_budget:
        return False, "daily_budget_exceeded"
    if policy.monthly_cu_budget and cu_month >= policy.monthly_cu_budget:
        return False, "monthly_budget_exceeded"
    if cu_balance is not None and cu_balance < policy.min_cu_balance:
        return False, "low_cu_balance"
    return True, ""


def evaluate_guard(policy: BudgetPolicy, s: GuardSnapshot) -> GuardDecision:
    """Evaluate whether an active runtime must be stopped or warned."""
    if s.state in (RuntimeState.SLEEPING, RuntimeState.STOPPING):
        return GuardDecision(False)
    if s.state == RuntimeState.FAILED:
        return GuardDecision(True, reason="failed")

    boot_like = s.state in (
        RuntimeState.ALLOCATING,
        RuntimeState.INSTALLING,
        RuntimeState.DOWNLOADING,
        RuntimeState.BOOTING,
    )
    if boot_like and (s.now - (s.session_started or s.state_since)) > policy.boot_timeout_min * 60:
        return GuardDecision(True, reason="boot_timeout")

    if policy.daily_cu_budget and s.cu_today >= policy.daily_cu_budget:
        return _stop_or_defer(s, "daily_budget_exceeded", remaining=0.0)
    if policy.monthly_cu_budget and s.cu_month >= policy.monthly_cu_budget:
        return _stop_or_defer(s, "monthly_budget_exceeded", remaining=0.0)
    if s.cu_balance is not None and s.cu_balance < policy.min_cu_balance:
        return _stop_or_defer(s, "low_cu_balance", remaining=0.0)

    remaining: float | None = None
    if s.session_started is not None:
        limit = session_limit_s(policy, s.extends_used, is_first_gpu_test=s.is_first_gpu_test)
        remaining = max(0.0, limit - (s.now - s.session_started))
        if remaining <= 0:
            reason = "first_gpu_test_limit" if s.is_first_gpu_test else "max_session"
            return _stop_or_defer(s, reason, remaining=0.0)

    if s.state != RuntimeState.READY:
        return GuardDecision(False, remaining_s=remaining)

    if not s.queue_busy and policy.idle_timeout_min:
        if (s.now - s.last_activity) >= policy.idle_timeout_min * 60:
            return _stop_or_defer(s, "idle_timeout", remaining=remaining)

    warn = ""
    if remaining is not None and remaining <= policy.warn_before_min * 60:
        warn = "session_ending"
    return GuardDecision(False, warn=warn, remaining_s=remaining)


def _stop_or_defer(s: GuardSnapshot, reason: str, remaining: float | None) -> GuardDecision:
    if s.archiving_pending:
        return GuardDecision(
            stop=False,
            reason=reason,
            warn="waiting_archive_before_stop",
            remaining_s=remaining,
            defer_for_archive=True,
        )
    return GuardDecision(stop=True, reason=reason, remaining_s=remaining)


@dataclass
class AccountLedger:
    """Per-account CU usage ledger. Accounts are strictly isolated and never auto-rotated."""

    account: str
    path: Path | None = None
    per_day: dict[str, float] = field(default_factory=dict)
    balance: float | None = None

    @staticmethod
    def load(account: str, path: Path) -> "AccountLedger":
        led = AccountLedger(account=account.lower(), path=path)
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            led.per_day = {k: float(v) for k, v in data.get("per_day", {}).items()}
            led.balance = data.get("balance")
        return led

    def save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "account": self.account,
                    "per_day": self.per_day,
                    "balance": self.balance,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    def add(self, cu: float, when: float | None = None) -> None:
        day = datetime.fromtimestamp(when or time.time()).strftime("%Y-%m-%d")
        self.per_day[day] = round(self.per_day.get(day, 0.0) + max(0.0, cu), 4)
        if self.balance is not None:
            self.balance = round(max(0.0, self.balance - max(0.0, cu)), 4)

    def today(self, now: float | None = None) -> float:
        day = datetime.fromtimestamp(now or time.time()).strftime("%Y-%m-%d")
        return round(self.per_day.get(day, 0.0), 4)

    def month(self, now: float | None = None) -> float:
        prefix = datetime.fromtimestamp(now or time.time()).strftime("%Y-%m-")
        return round(sum(v for k, v in self.per_day.items() if k.startswith(prefix)), 4)
