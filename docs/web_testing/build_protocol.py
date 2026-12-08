"""Build a Ukrainian browser-testing protocol from saved, genuine evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def blocks(number: str, evidence: dict):
    title = 'ЗВІТ З ПРАКТИЧНОЇ РОБОТИ' + (f' № {number}' if number else '')
    yield 'title', title
    yield 'p', 'Тема: Автоматизоване тестування вебдодатка пакетного аналізу WAV-аудіо.'
    yield 'h', '1. Мета та об’єкт тестування'
    yield 'p', ('Перевірити локальний вебінтерфейс MLT-3 за допомогою браузерної '
                'автоматизації: записати сценарій із 5–7 дій та виконати три програмні '
                'тести. Продемонструвати локатори, включно з XPath, різні перевірки '
                'та очікування асинхронних результатів.')
    yield 'p', evidence['environment_description']
    yield 'h', '2. Підготовка середовища та запис сценарію'
    yield 'p', evidence['recorder_description']
    yield 'code', evidence['setup_commands']
    yield 'table', [['№', 'Дія в браузері']] + [[str(i), a] for i, a in enumerate(evidence['actions'], 1)]
    yield 'p', evidence['recording_result']
    for name, caption in evidence.get('recorder_screenshots', []):
        yield 'image', (name, caption)
    yield 'h', '3. Тестові сценарії'
    yield 'table', [['Тест', 'Умови, дії та очікуваний результат']] + evidence['test_cases']
    yield 'h', '4. Локатори, перевірки та очікування'
    yield 'table', [['Засіб', 'Приклад та призначення']] + evidence['techniques']
    yield 'p', evidence['wait_description']
    yield 'h', '5. Результати виконання'
    yield 'code', (HERE / evidence['test_log']).read_text()
    yield 'p', evidence['result_description']
    for name, caption in evidence.get('screenshots', []):
        yield 'image', (name, caption)
    yield 'h', '6. Лістинг записаного сценарію'
    yield 'p', 'Файл: ' + evidence['recording_file']
    yield 'code', (ROOT / evidence['recording_file']).read_text()
    yield 'h', '7. Лістинг трьох програмних тестів'
    yield 'p', 'Файл: ' + evidence['test_file']
    yield 'code', (ROOT / evidence['test_file']).read_text()
    yield 'h', '8. Висновок'
    yield 'p', evidence['conclusion']
    yield 'h', 'Джерела та відтворення'
    for source in evidence['sources']:
        yield 'p', source
    yield 'p', 'Артефакти та команди повторного запуску наведено у README.md цієї папки.'


def render(content, title="Автоматизоване тестування вебдодатка MLT-3", image_max_height=550):
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image

    font_dir = Path('/System/Library/Fonts/Supplemental')
    for name, filename in [('Arial', 'Arial.ttf'), ('ArialBold', 'Arial Bold.ttf'), ('Mono', 'Courier New.ttf')]:
        pdfmetrics.registerFont(TTFont(name, str(font_dir / filename)))
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.2677), Inches(11.6929)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
    for name in ['Normal', 'Title', 'Heading 1']:
        style = doc.styles[name]
        style.font.name = 'Arial'
        style.font.size = Pt(11 if name == 'Normal' else 16)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.15
    doc.styles['Title'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    styles = {
        'p': ParagraphStyle('p', fontName='Arial', fontSize=11, leading=13, spaceAfter=6),
        'title': ParagraphStyle('title', fontName='ArialBold', fontSize=16, leading=19, alignment=1, spaceAfter=12),
        'h': ParagraphStyle('h', fontName='ArialBold', fontSize=14, leading=17, spaceBefore=12, spaceAfter=6, keepWithNext=True),
        'cell': ParagraphStyle('cell', fontName='Arial', fontSize=9, leading=11),
        'label': ParagraphStyle('label', fontName='ArialBold', fontSize=11, leading=13, spaceBefore=6, spaceAfter=4, keepWithNext=True),
        'caption': ParagraphStyle('caption', fontName='Arial', fontSize=9, leading=11, spaceAfter=8),
    }
    width = A4[0] - 144
    story, plain = [], []
    for kind, value in content:
        if kind == 'image':
            name, caption = value
            path = HERE / name
            if image_max_height < 550:
                preview = Image(str(path))
                preview_scale = min(446.4 / preview.imageWidth, image_max_height / preview.imageHeight)
                doc.add_picture(str(path), width=Pt(preview.imageWidth * preview_scale), height=Pt(preview.imageHeight * preview_scale))
            else:
                doc.add_picture(str(path), width=Inches(6.2))
            doc.add_paragraph(caption)
            img = Image(str(path))
            scale = min(width / img.imageWidth, image_max_height / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            story.extend([img, Paragraph(escape(caption), styles['caption'])])
            plain.append(f'[{name}] {caption}')
        elif kind == 'table':
            table = doc.add_table(rows=0, cols=len(value[0]))
            table.style = 'Table Grid'
            for row in value:
                for cell, text in zip(table.add_row().cells, row):
                    cell.text = text
            rows = [[Paragraph(escape(cell), styles['cell']) for cell in row] for row in value]
            table_pdf = Table(rows, colWidths=[width * .22, width * .78], repeatRows=1)
            table_pdf.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), .5, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eeeeee')),
                ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
            story.extend([table_pdf, Spacer(1, 8)])
            plain.append('\n'.join(' | '.join(row) for row in value))
        elif kind == 'code':
            # Render individual exact lines; long lines shrink without altering the source.
            for line in value.expandtabs(4).splitlines():
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1
                size = min(8, 450 / max(1, len(line)) / .6)
                run = p.add_run(line)
                run.font.name, run.font.size = 'Courier New', Pt(size)
                style = ParagraphStyle('code', fontName='Mono', fontSize=size, leading=max(9, size * 1.2),
                    spaceAfter=0)
                story.append(Paragraph(escape(line).replace(' ', '&#160;') or '&#160;', style))
            story.append(Spacer(1, 7))
            plain.append(value)
        else:
            paragraph = doc.add_paragraph(value, {'title': 'Title', 'h': 'Heading 1'}.get(kind))
            if kind == 'label':
                paragraph.paragraph_format.keep_with_next = True
                paragraph.runs[0].bold = True
            story.append(Paragraph(escape(value), styles[kind]))
            plain.append(value)
    doc.core_properties.title = title
    doc.core_properties.author = ''
    doc.save(HERE / 'protocol.docx')
    SimpleDocTemplate(str(HERE / 'protocol.pdf'), pagesize=A4, leftMargin=72, rightMargin=72,
        topMargin=72, bottomMargin=72, title=doc.core_properties.title, author='').build(story)
    (HERE / 'protocol.txt').write_text('\n\n'.join(plain) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--number', default='')
    args = parser.parse_args()
    evidence = json.loads((HERE / 'evidence.json').read_text())
    for name, expected in evidence['sha256'].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Evidence is stale: ' + name)
    render(list(blocks(args.number, evidence)))
    print('Built protocol.docx, protocol.pdf, protocol.txt')
