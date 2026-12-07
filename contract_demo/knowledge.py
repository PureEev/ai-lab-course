"""База знаний. Читает известные документы и выбирает применимые правила."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
import re

from . import MATERIALS
from .documents import docx_paragraphs

KB = MATERIALS / 'База знаний'


@dataclass(frozen=True)
class Rule:
    code: str
    revision: int
    clause: str

    @property
    def source(self) -> str:
        label = 'пп.' if '–' in self.clause else 'п.'
        return f'{self.code}, ред. {self.revision}, {label} {self.clause}'


@dataclass(frozen=True)
class Rules:
    budget: Rule | None
    advance: Rule | None
    max_advance_percent: int | None
    program: Rule | None


def _read_rule(path: Path, code: str, contract_date: date) -> tuple[int, str] | None:
    if not path.is_file():
        return None
    text = '\n'.join(docx_paragraphs(path))
    header = re.search(rf'{code} · Редакция (\d+) · Действует с (\d{{2}}\.\d{{2}}\.\d{{4}})', text)
    if header is None or datetime.strptime(header[2], '%d.%m.%Y').date() > contract_date:
        return None
    return int(header[1]), text


def applicable_rules(contract_date: date) -> Rules:
    finance = _read_rule(KB / 'Стандарт проверки стоимости и оплаты.docx', 'DEMO-ST-01', contract_date)
    checklist = _read_rule(KB / 'Чек-лист документов для согласования договора.docx', 'DEMO-PR-02', contract_date)
    budget = advance = program = None
    limit = None
    if finance:
        revision, text = finance
        percent = re.search(r'Аванс допускается в размере до (\d+)% включительно', text)
        if percent:
            advance = Rule('DEMO-ST-01', revision, '2')
            limit = int(percent[1])
        if '3. Проверка остатка бюджета' in text:
            budget = Rule('DEMO-ST-01', revision, '3')
    if checklist:
        revision, text = checklist
        if '2. Обязательное приложение' in text and '3. Проверка комплектности' in text:
            program = Rule('DEMO-PR-02', revision, '2–3')
    return Rules(budget, advance, limit, program)
