"""Формирует справку, редактируемый черновик письма и итог перепроверки."""

from .workflow import Review


NEXT_STEP = {
    'review_draft': 'Специалист проверяет справку и черновик перед отправкой письма.',
    'await_human_confirmation': 'Специалист подтверждает готовность перед согласованием.',
    'manual_review': 'Специалист уточняет данные или основание перед продолжением.',
}

CLOSED_TITLES = {
    'budget_exceeded': 'превышение бюджета',
    'advance_exceeded': 'превышение аванса',
    'program_missing': 'отсутствие программы обучения',
}


def _rub(value):
    return f'{value:,} ₽'.replace(',', ' ')


def render_markdown(review: Review) -> str:
    package, checks = review.package, review.checks
    lines = [f'## {package.case_id} · редакция {package.version}', '']
    for item in checks.manual or checks.findings:
        lines.append(f'- {item.message}. Источники — {", ".join(item.sources)}.')
    if checks.budget_delta_rub is not None:
        if checks.budget_delta_rub >= 0:
            lines.append(f'- Остаток после оплаты — {_rub(checks.budget_delta_rub)}.')
        lines.append(f'- Аванс — {_rub(checks.advance_rub)}, предел — {_rub(checks.max_advance_rub)}.')
    if review.resolved:
        closed = ', '.join(CLOSED_TITLES[code] for code in review.resolved)
        lines.append(f'- Закрытые замечания — {closed}.')
    lines.extend(['', f'**Следующий шаг.** {NEXT_STEP[review.status]}'])
    if review.status == 'review_draft':
        requests = {
            'budget_exceeded': f'согласовать стоимость до {_rub(package.budget_rub)} с НДС',
            'advance_exceeded': 'снизить аванс до допустимого по указанному в справке правилу',
            'program_missing': 'приложить программу обучения как приложение № 1',
        }
        changes = ', '.join(requests[item.code] for item in checks.findings)
        lines.extend(['', '### Черновик письма', '', f'Добрый день! Просим {changes}.'])
    return '\n'.join(lines)
