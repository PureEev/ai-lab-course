"""Движок правил. Сверяет поля и возвращает структурированный результат."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .documents import Package
from .knowledge import Rules


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Checks:
    findings: tuple[Finding, ...] = ()
    manual: tuple[Finding, ...] = ()
    budget_delta_rub: int | None = None
    advance_rub: Decimal | None = None
    max_advance_rub: Decimal | None = None


def check_budget(contract_total_rub: int, offer_total_rub: int | None,
                 budget_rub: int, rule_ref: str | None) -> dict:
    """Упражнение § 5. Интерфейс для нормализованных полей демо-пакета."""
    reasons = []
    if offer_total_rub is None:
        reasons.append('Цена на скане КП не читается')
    elif offer_total_rub != contract_total_rub:
        reasons.append('Стоимость в договоре и КП расходится')
    if not rule_ref:
        reasons.append('Не найдена ссылка на применимый DEMO-ST-01')
    if reasons:
        return dict(status='manual_review', delta_rub=None, reason=', '.join(reasons))

    delta = budget_rub - contract_total_rub
    return dict(status='over_budget' if delta < 0 else 'ok', delta_rub=delta, reason=None)


def evaluate(package: Package, rules: Rules, *, budget_check=check_budget) -> Checks:
    source = package.sources
    budget_rule = rules.budget.source if rules.budget else None
    budget = budget_check(package.total_rub, package.offer_total_rub, package.budget_rub, budget_rule)
    budget_sources = (source['contract'], source['budget'], source['offer'])
    if budget_rule:
        budget_sources += (budget_rule,)
    actual_advance = Decimal(package.total_rub) * package.advance_percent / 100
    manual = []
    if budget['status'] == 'manual_review':
        manual.append(Finding('budget_review', budget['reason'], budget_sources))
    if rules.advance is None or rules.max_advance_percent is None:
        manual.append(Finding('advance_rule', 'Не найден применимый пункт 2 для проверки аванса', ('DEMO-ST-01',)))
    if package.offer_advance_percent is None or package.advance_percent != package.offer_advance_percent:
        manual.append(Finding('offer_advance', 'Требуется сверить аванс с КП', (source['offer'], source['contract'])))
    if package.declared_advance_rub != actual_advance:
        manual.append(Finding('advance_amount', 'Сумма аванса расходится с процентом', (source['contract'],)))
    if rules.program is None:
        manual.append(Finding('program_rule', 'Не найден применимый чек-лист комплектности', ('DEMO-PR-02',)))
    if package.program_status == 'needs_review':
        manual.append(Finding('program_review', 'Требуется сверить содержание приложения № 1', (source['program'],)))
    if manual:
        return Checks(manual=tuple(manual))

    delta = budget['delta_rub']
    limit = Decimal(package.total_rub) * rules.max_advance_percent / 100
    findings = []
    if budget['status'] == 'over_budget':
        findings.append(Finding('budget_exceeded', f'Превышение бюджета на {-delta:,} ₽'.replace(',', ' '),
                                budget_sources))
    if actual_advance > limit:
        excess = f'{actual_advance - limit:,}'.replace(',', ' ')
        findings.append(Finding('advance_exceeded', f'Превышение аванса на {excess} ₽',
                                (source['contract'], source['offer'], rules.advance.source)))
    if package.program_status == 'missing':
        findings.append(Finding('program_missing', 'Нет программы обучения', (source['program'], rules.program.source)))
    return Checks(tuple(findings), (), delta, actual_advance, limit)
