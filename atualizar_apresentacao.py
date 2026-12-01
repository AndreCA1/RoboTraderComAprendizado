"""Atualiza Apresentacao_Trabalho_Final.pptx com conteudo_apresentacao.json e os resultados v1.10.

Preserva o layout e a formatação do PPTX: troca apenas textos, células, notas e os dados do gráfico.
Execute depois de analisar_resultados.py e gerar_documentos.py.
"""
from pathlib import Path
import json
import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.parts.chart import ChartPart
from pptx.oxml.ns import qn
import copy

ROOT = Path(__file__).resolve().parent
PPTX = ROOT / 'Apresentacao_Trabalho_Final.pptx'
slides = json.loads((ROOT / 'conteudo_apresentacao.json').read_text(encoding='utf-8'))


def set_text(tf, text):
    """Troca o texto mantendo a formatação do primeiro run de cada parágrafo."""
    lines = text.split('\n')
    paras = list(tf.paragraphs)
    for i, line in enumerate(lines):
        if i < len(paras):
            para = paras[i]
            runs = list(para.runs)
            if runs:
                runs[0].text = line
                for r in runs[1:]:
                    r._r.getparent().remove(r._r)
            else:
                para.text = line
        else:
            tf.add_paragraph().text = line
    for para in paras[len(lines):]:
        para._p.getparent().remove(para._p)


def text_shapes(slide):
    """Caixas de texto, em ordem de cima para baixo, sem o número da página."""
    out = [s for s in slide.shapes if s.has_text_frame and not s.text_frame.text.strip().isdigit()]
    return sorted(out, key=lambda s: (s.top, s.left))


def duplicate_slide(prs, src, position):
    """Copia o slide `src` (formas, tabela e gráfico) para a posição `position`."""
    new = prs.slides.add_slide(src.slide_layout)
    for sh in list(new.shapes):
        sh._element.getparent().remove(sh._element)
    rid_map = {}
    for rid, rel in src.part.rels.items():
        if rel.reltype == RT.CHART:
            chart_xml = copy.deepcopy(rel.target_part._element)
            for ext in chart_xml.xpath('//c:externalData'):
                ext.getparent().remove(ext)  # a planilha é recriada por replace_data
            from lxml import etree
            part = ChartPart.load(prs.part.package.next_partname(ChartPart.partname_template),
                                  rel.target_part.content_type, prs.part.package,
                                  etree.tostring(chart_xml, xml_declaration=True, encoding='UTF-8', standalone=True))
            rid_map[rid] = new.part.relate_to(part, RT.CHART)
    for el in src.shapes._spTree.iterchildren():
        if el.tag.endswith('}nvGrpSpPr') or el.tag.endswith('}grpSpPr'):
            continue
        el = copy.deepcopy(el)
        for node in el.iter():
            for attr, val in list(node.attrib.items()):
                if attr.endswith('}id') and val in rid_map:
                    node.set(attr, rid_map[val])
        new.shapes._spTree.append(el)
    ids = prs.slides._sldIdLst
    entry = ids[-1]; ids.remove(entry); ids.insert(position, entry)
    return new


prs = Presentation(PPTX)
# Slides novos (teste longo) são criados a partir do slide modelo indicado em 'template'.
if len(prs.slides) < len(slides):
    originals = list(prs.slides)
    novos = [(pos, s) for pos, s in enumerate(slides) if 'template' in s]
    assert len(originals) + len(novos) == len(slides), 'slides novos não batem com o PPTX'
    for pos, s in novos:  # posições crescentes: cada inserção já considera as anteriores
        duplicate_slide(prs, originals[s['template']], pos)
assert len(prs.slides) == len(slides), 'número de slides diferente do conteúdo'

for slide, s in zip(prs.slides, slides):
    shapes = text_shapes(slide)
    title, rest = shapes[0], shapes[1:]
    set_text(title.text_frame, s['title'].replace('Robô RSI com algoritmo genético', 'Robô RSI com\nalgoritmo genético'))
    if 'footer' in s:
        footer = max(rest, key=lambda sh: sh.top)
        set_text(footer.text_frame, s['footer'])
        rest = [sh for sh in rest if sh is not footer]
    if 'body' in s and 'footer' in s:
        for sh, line in zip(rest, s['body']):
            set_text(sh.text_frame, line)
    if 'table' in s:
        tbl = next(sh.table for sh in slide.shapes if sh.has_table)
        assert len(tbl.rows) == len(s['table']), (s['title'], 'linhas da tabela')
        for row, values in zip(tbl.rows, s['table']):
            for cell, v in zip(row.cells, values):
                set_text(cell.text_frame, str(v))
    notes = slide.notes_slide.notes_text_frame
    notes.text = s['person'] + '\n' + s['notes']

# Número da página (canto inferior direito), inclusive nos slides duplicados.
for i, slide in enumerate(prs.slides, start=1):
    for sh in slide.shapes:
        if sh.has_text_frame and sh.text_frame.text.strip().isdigit():
            set_text(sh.text_frame, str(i))

# Gráficos: slide 9 (40 pregões) e slide com chart='ano' (teste longo). Início + pregões.
for slide, s in zip(prs.slides, slides):
    if not (s.get('chart') or 'após custos' in s['title']):
        continue
    suf = '_ano' if s.get('chart') == 'ano' else ''
    chart = next(sh.chart for sh in slide.shapes if sh.has_chart)
    curvas = {t: pd.read_csv(ROOT / f'resultados/{t}{suf}_curva_ajustada.csv') for t in ['padrao', 'estatico', 'adaptativo']}
    n = len(curvas['adaptativo'])
    data = CategoryChartData()
    if suf:  # 226 pregões: rótulo só no primeiro pregão de cada mês
        meses = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
        datas = pd.to_datetime(curvas['adaptativo']['data'])
        novo_mes = datas.dt.month.ne(datas.dt.month.shift())
        data.categories = [''] + [meses[d.month - 1] if m else '' for d, m in zip(datas, novo_mes)]
    else:
        data.categories = list(range(n + 1))
    for nome, t in [('Padrão sem EMA', 'padrao'), ('Estático', 'estatico'), ('Adaptativo', 'adaptativo')]:
        data.add_series(nome, [20000.0] + [round(v, 2) for v in curvas[t]['patrimonio_ajustado']])
    chart.replace_data(data)
    if suf:  # eixo X legível com 226 pregões
        cat = chart.category_axis._element
        anchor = cat.find(qn('c:noMultiLvlLbl'))
        for tag in ['c:tickLblSkip', 'c:tickMarkSkip']:
            for old in cat.findall(qn(tag)):
                cat.remove(old)
            el = cat.makeelement(qn(tag), {'val': '1'})
            if anchor is not None:
                anchor.addprevious(el)
            else:
                cat.append(el)
        for t in cat.iter(qn('a:t')):
            if t.text == 'Pregão':
                t.text = 'Mês (2026)'

prs.save(PPTX)
print('Apresentação atualizada:', PPTX.name)
