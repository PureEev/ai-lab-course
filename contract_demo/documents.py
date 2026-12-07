"""Обработка входящих документов на форматах конкретного демо-пакета."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from . import MATERIALS

W = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
S = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
INPUTS = MATERIALS / 'Входные данные'
SHEET = 'Остатки бюджета'


@dataclass(frozen=True)
class Package:
    case_id: str
    version: int
    contract_date: date
    total_rub: int
    advance_percent: int
    declared_advance_rub: int
    offer_total_rub: int | None
    offer_advance_percent: int | None
    budget_rub: int
    program_status: str
    sources: dict[str, str]


def docx_paragraphs(path: Path) -> list[str]:
    with ZipFile(path) as docx:
        document = ET.fromstring(docx.read('word/document.xml'))
    return [
        ''.join(node.text or '' for node in paragraph.findall('.//w:t', W))
        for paragraph in document.findall('.//w:p', W)
    ]


def _capture(text: str, expression: str) -> str:
    match = re.search(expression, text, re.MULTILINE)
    if not match:
        raise ValueError(f'Поле в учебном документе не найдено: {expression}')
    return match.group(1)


def _rub(text: str, expression: str) -> int:
    return int(''.join(_capture(text, expression).split()))


def _budget(case_id: str) -> tuple[int, str]:
    path = INPUTS / 'Остаток бюджета.xlsx'
    with ZipFile(path) as xlsx:
        workbook = ET.fromstring(xlsx.read('xl/workbook.xml'))
        sheet = workbook.find('.//s:sheet', S)
        if sheet is None or sheet.get('name') != SHEET or sheet.get('sheetId') != '1':
            raise ValueError(f'В учебной выгрузке ожидается первый лист «{SHEET}»')
        table = ET.fromstring(xlsx.read('xl/worksheets/sheet1.xml'))

    matching = []
    for row in table.findall('.//s:row', S):
        n = row.attrib['r']
        cells = {c.attrib['r']: ''.join(c.itertext()) for c in row.findall('s:c', S)}
        if cells.get(f'A{n}') == case_id:
            source = f'{path.name}, {SHEET}!C{n} (ключ A{n}, дата выгрузки D{n})'
            matching.append((int(cells[f'C{n}']), source))
    if len(matching) != 1:
        raise ValueError(f'Для {case_id} требуется ровно одна строка бюджета')
    return matching[0]


def _read_offer(path: Path) -> tuple[int | None, int | None, str]:
    # Подготовленная вручную расшифровка связана с байтами скана и страницей.
    transcripts = json.loads(Path(__file__).with_name('offer_transcripts.json').read_text(encoding='utf-8'))
    digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    entry = transcripts.get(digest)
    if entry is None:
        return None, None, f'{path.name}, стр. 1'
    return entry['total_rub'], entry['advance_percent'], f"{path.name}, стр. {entry['page']}"


def _program(path: Path, contract: str, case_id: str, version: int) -> str:
    if not path.is_file():
        return 'missing'
    try:
        lines = docx_paragraphs(path)
    except (OSError, KeyError, ET.ParseError, BadZipFile, ValueError):
        return 'needs_review'
    program = '\n'.join(lines)
    title = _capture(contract, r'1\.1\..*?«([^»]+)»')
    hours = _capture(contract, r'1\.2\..*?(\d+) академических часов')
    days = re.search(r'1\.2\..*?(\d{2})[–-](\d{2}) декабря (\d{4})', contract)
    dates = {f'{day}.12.{days[3]}' for day in days.groups()[:2]} if days else set()
    criteria = (
        f'к проекту {case_id} · Редакция {version}' in program,
        title in program,
        'проводятся дистанционно' in contract and 'дистанционный формат' in program.lower(),
        f'{hours} академических часов' in program,
        bool(dates) and dates.issubset(lines),
    )
    return 'matches' if all(criteria) else 'needs_review'


def read_package(version: int) -> Package:
    folder = INPUTS / f'Версия {version}'
    contract_path = folder / 'Проект договора.docx'
    contract = '\n'.join(docx_paragraphs(contract_path))
    actual_version = int(_capture(contract, r'Проект · Редакция (\d+) от'))
    if actual_version != version:
        raise ValueError(f'Номер редакции в {contract_path} не совпадает с папкой')
    case_id = _capture(contract, r'^№\s*(DEMO-TRAIN-\d+)$')
    date_text = _capture(contract, r'Проект · Редакция \d+ от (\d{2}\.\d{2}\.\d{4})')
    date = datetime.strptime(date_text, '%d.%m.%Y').date()
    price = _rub(contract, r'2\.1\..*?составляет ([\d\s]+) ₽')
    advance_pct = int(_capture(contract, r'2\.2\..*?в размере (\d+)%'))
    advance_rub = _rub(contract, r'2\.2\..*?составляет ([\d\s]+) ₽')
    budget, budget_source = _budget(case_id)
    offer_price, offer_pct, offer_source = _read_offer(folder / 'Коммерческое предложение — скан.pdf')
    program_path = folder / 'Приложение 1 — программа обучения.docx'
    program_status = _program(program_path, contract, case_id, actual_version)
    return Package(case_id, actual_version, date, price, advance_pct, advance_rub, offer_price,
                   offer_pct, budget, program_status, {
                       'contract': f'{contract_path.name}, ред. {version}, пп. 2.1–2.2',
                       'offer': offer_source,
                       'budget': budget_source,
                       'program': f'{contract_path.name}, п. 4.1 и комплект ред. {version}',
                   })
