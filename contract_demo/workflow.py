"""Управление проверкой, редакциями и передачей решения специалисту ОЦО."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .checks import Checks, check_budget, evaluate
from .documents import Package, read_package
from .knowledge import Rules, applicable_rules

SCENARIOS = ('baseline', 'budget_edge', 'unreadable_scan', 'missing_standard')


@dataclass(frozen=True)
class Review:
    package: Package
    checks: Checks
    resolved: tuple[str, ...]
    status: str


def review(package: Package, rules: Rules, previous: Review | None = None,
           *, budget_check=check_budget) -> Review:
    if previous and (previous.package.case_id != package.case_id or previous.package.version >= package.version):
        raise ValueError('Для повторной проверки нужна более новая редакция того же договора')

    checks = evaluate(package, rules, budget_check=budget_check)
    if checks.manual:
        return Review(package, checks, (), 'manual_review')
    status = 'review_draft' if checks.findings else 'await_human_confirmation'
    current = {item.code for item in checks.findings}
    resolved = tuple(item.code for item in previous.checks.findings if item.code not in current) if previous else ()
    return Review(package, checks, resolved, status)


def run_case(scenario: str = 'baseline', *, budget_check=check_budget) -> tuple[Review, Review]:
    if scenario not in SCENARIOS:
        raise ValueError(f'Неизвестный учебный сценарий {scenario}')
    first = read_package(1)
    second = read_package(2)
    second_rules = applicable_rules(second.contract_date)
    if scenario == 'budget_edge':
        second = replace(second, total_rub=450_000, offer_total_rub=450_000, declared_advance_rub=135_000)
    elif scenario == 'unreadable_scan':
        second = replace(second, offer_total_rub=None)
    elif scenario == 'missing_standard':
        second_rules = replace(second_rules, budget=None, advance=None, max_advance_percent=None)
    initial = review(first, applicable_rules(first.contract_date), budget_check=budget_check)
    return initial, review(second, second_rules, previous=initial, budget_check=budget_check)
