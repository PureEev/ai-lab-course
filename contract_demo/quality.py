"""Прогоняет архитектурные сценарии. Только этот модуль читает эталон JSON."""

import json

from . import MATERIALS
from .checks import check_budget
from .knowledge import applicable_rules
from .results import render_markdown
from .workflow import run_case

GOLD = MATERIALS / 'Ожидаемые результаты' / 'Эталон проверок.json'


def run_acceptance(*, budget_check=check_budget) -> tuple[str, ...]:
    expected = json.loads(GOLD.read_text(encoding='utf-8'))
    baseline = run_case(budget_check=budget_check)
    for outcome, version in zip(baseline, expected['versions']):
        package, checks = outcome.package, outcome.checks
        assert package.case_id == expected['case_id']
        assert package.version == version['version']
        assert (package.total_rub, package.budget_rub) == (version['contract_total_rub'], expected['budget_rub'])
        assert package.advance_percent == version['advance_percent']
        assert (package.program_status == 'matches') == version['program_present']
        assert (checks.advance_rub, checks.max_advance_rub) == (version['advance_rub'], version['max_advance_rub'])
        assert max(checks.advance_rub - checks.max_advance_rub, 0) == version['advance_excess_rub']
        assert max(-checks.budget_delta_rub, 0) == version['budget_excess_rub']
        assert [item.code for item in checks.findings] == version['open_findings']
        assert list(outcome.resolved) == version.get('resolved_findings', [])
        if 'budget_remaining_after_payment_rub' in version:
            assert checks.budget_delta_rub == version['budget_remaining_after_payment_rub']
        assert outcome.status == ('review_draft' if version['open_findings'] else 'await_human_confirmation')
    budget_finding = next(item for item in baseline[0].checks.findings if item.code == 'budget_exceeded')
    assert any(expected['budget_source']['cell'] in source for source in budget_finding.sources)
    assert 'Черновик письма' in render_markdown(baseline[0])
    rules = applicable_rules(baseline[0].package.contract_date)
    assert rules.max_advance_percent == expected['max_advance_percent']
    policy = expected['finance_policy']
    assert (rules.budget.code, rules.budget.revision, rules.budget.clause) == (
        policy['document'], policy['revision'], policy['budget_clause']
    )

    edge = run_case('budget_edge', budget_check=budget_check)[1]
    assert edge.status == 'await_human_confirmation' and edge.checks.budget_delta_rub == 0
    assert (edge.checks.advance_rub, edge.checks.max_advance_rub) == (135_000, 135_000)
    scan = run_case('unreadable_scan', budget_check=budget_check)[1]
    assert scan.status == 'manual_review' and not scan.resolved
    assert 'стр. 1' in render_markdown(scan) and scan.checks.budget_delta_rub is None
    standard = run_case('missing_standard', budget_check=budget_check)[1]
    assert standard.status == 'manual_review' and not standard.resolved
    assert 'DEMO-ST-01' in render_markdown(standard) and standard.checks.budget_delta_rub is None
    return ('редакция 1', 'редакция 2', 'равенство бюджету', 'нечитаемый скан', 'нет применимого стандарта')
