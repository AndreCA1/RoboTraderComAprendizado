"""Analise do teste de periodo longo (02/01 a 27/11/2026).

Mesma metodologia de analisar_resultados.py (custos pos-processados, bootstrap
circular pareado em blocos de 5 pregoes, curva de patrimonio), aplicada aos
testes *_ano. Grava apenas arquivos com sufixo _ano; nao altera os resultados
do teste principal nem os manifestos sha256.json.
"""
from pathlib import Path
import json, math
import numpy as np
import pandas as pd
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics import renderPDF
from reportlab.lib import colors
import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'resultados'
NAMES = {'padrao_ano': 'Padrão fixo', 'estatico_ano': 'Genético estático', 'adaptativo_ano': 'Genético adaptativo'}
CAPITAL = 20000


def read(tag, suffix):
    return pd.read_csv(OUT / f'TF_{tag}_{suffix}.csv', sep=';')


def metric(pnl):
    wins = pnl[pnl > 0]; losses = pnl[pnl < 0]
    return {'lucro': float(pnl.sum()), 'fator_lucro': float(wins.sum() / -losses.sum()) if len(losses) else None,
            'acerto_pct': float(100 * (pnl > 0).mean()) if len(pnl) else None,
            'ganho_medio': float(wins.mean()) if len(wins) else None,
            'perda_media': float(losses.mean()) if len(losses) else None}


summary = {}; curves = {}; audits = {}; sensitivities = []
for tag in NAMES:
    native = read(tag, 'resumo').iloc[0].to_dict()
    daily = read(tag, 'diario'); deals = read(tag, 'negocios')
    daily['data'] = pd.to_datetime(daily.dia.astype(str), format='%Y%m%d')
    deals['data'] = pd.to_datetime(deals.hora).dt.normalize() if len(deals) else pd.Series(dtype='datetime64[ns]')
    # Mesmo ajuste do teste principal: R$ 2 por contrato/lado + R$ 1 de derrapagem por lado.
    deals['liquido_nativo'] = deals[['lucro', 'comissao', 'taxa', 'swap']].sum(axis=1)
    deals['ajustado'] = deals.liquido_nativo - 3 * deals.volume
    by_position = deals.groupby('posicao').agg(pnl=('ajustado', 'sum'), native=('liquido_nativo', 'sum'),
                                               inicio=('hora', 'min'), fim=('hora', 'max'), volume=('volume', 'sum'))
    adjusted_day = deals.groupby('data').ajustado.sum().reindex(daily.data, fill_value=0).to_numpy(dtype=float)
    eq = CAPITAL + np.cumsum(adjusted_day)
    peaks = np.maximum.accumulate(np.r_[CAPITAL, eq])[1:]
    ret = adjusted_day / np.r_[CAPITAL, eq[:-1]]
    table = pd.DataFrame({'data': daily.data, 'pnl_ajustado': adjusted_day, 'patrimonio_ajustado': eq, 'retorno_diario': ret})
    table.to_csv(OUT / f'{tag}_curva_ajustada.csv', index=False)
    curves[tag] = table
    adj = metric(by_position.pnl)
    adj.update(retorno_pct=100 * (eq[-1] / CAPITAL - 1), drawdown_fechamento_pct=float(100 * np.max((peaks - eq) / peaks)), dias=len(daily))
    buys = deals[deals.entrada == 0]
    minute = pd.to_datetime(buys.hora).dt.hour * 60 + pd.to_datetime(buys.hora).dt.minute
    audits[tag] = {
        'entradas_com_sl_tp': bool(((buys.sl > 0) & (buys.tp > 0)).all()),
        'orientacao_sl_tp': bool((((buys.tipo == 0) & (buys.sl < buys.preco) & (buys.tp > buys.preco)) |
                                  ((buys.tipo == 1) & (buys.sl > buys.preco) & (buys.tp < buys.preco))).all()),
        'sem_pernoite': bool((pd.to_datetime(by_position.inicio).dt.date == pd.to_datetime(by_position.fim).dt.date).all()),
        'entradas_horario': bool(((minute >= 600) & (minute < 990)).all()),
        'max_entradas_por_dia': int(daily.entradas.max()), 'max_lotes': float(buys.volume.max()) if len(buys) else 0.0,
        'dias_travados': int(daily.trava.sum()), 'erros_ordem': int(native['erros_ordem']),
        'custos_nativos': float(deals[['comissao', 'taxa', 'swap']].sum().sum())}
    summary[tag] = {'nome': NAMES[tag], 'nativo': native, 'ajustado': adj, 'operacoes_nativas': metric(by_position.native)}
    by_position.to_csv(OUT / f'{tag}_operacoes_agrupadas.csv')
    for fee, ticks in [(4, 1), (4, 2), (4, 3), (8, 1)]:
        p = deals.liquido_nativo - deals.volume * (fee / 2 + ticks)
        sensitivities.append({'metodo': tag, 'custo_roundtrip': fee, 'ticks_por_lado': ticks, 'lucro_ajustado': float(p.sum())})

for t, a in audits.items():
    assert a['entradas_com_sl_tp'] and a['orientacao_sl_tp'] and a['sem_pernoite'] and a['entradas_horario'], t
    assert a['max_entradas_por_dia'] <= 5 and a['max_lotes'] <= 2 and a['erros_ordem'] == 0, t
    assert abs(summary[t]['nativo']['lucro_tester'] - read(t, 'negocios')[['lucro', 'comissao', 'taxa', 'swap']].sum().sum()) < 0.01, t

cycles = read('adaptativo_ano', 'ciclos')
audits['walk_forward'] = {
    'ciclos': len(cycles), 'elegiveis': int(cycles.elegivel.sum()), 'avaliacoes_treino': int(cycles.avaliacoes.sum()),
    'todos_causais': bool(((pd.to_datetime(cycles.treino_fim) < pd.to_datetime(cycles.validacao_inicio)) &
                           (pd.to_datetime(cycles.validacao_fim) < pd.to_datetime(cycles.execucao))).all()),
    'primeiro_treino_inicio': str(cycles.treino_inicio.iloc[0])}
assert audits['walk_forward']['todos_causais']
static_cycles = read('estatico_ano', 'ciclos')
audits['estatico_elegivel'] = bool(static_cycles.elegivel.iloc[0])

# Reprodutibilidade: ciclos de ago-set devem repetir a escolha do teste principal.
cols = ['execucao', 'elegivel', 'n', 'L', 'U', 'k', 'm', 'fitness_treino', 'fitness_validacao']
orig = read('adaptativo', 'ciclos')[cols].reset_index(drop=True)
same = cycles[cycles.execucao.isin(orig.execucao)][cols].reset_index(drop=True)
audits['reproduz_teste_principal'] = bool(orig.equals(same))

# Bootstrap circular pareado, blocos de cinco pregoes (mesmo protocolo do principal).
n = len(curves['adaptativo_ano'])
for tag in NAMES:
    assert curves[tag].data.equals(curves['adaptativo_ano'].data)
rng = np.random.default_rng(44); starts = rng.integers(0, n, (10000, math.ceil(n / 5)))
idx = ((starts[:, :, None] + np.arange(5)) % n).reshape(10000, -1)[:, :n]
comparisons = {}
for left, right in [('adaptativo_ano', 'estatico_ano'), ('adaptativo_ano', 'padrao_ano'), ('estatico_ano', 'padrao_ano')]:
    a = curves[left].retorno_diario.to_numpy(); s = curves[right].retorno_diario.to_numpy()
    delta = 100 * (np.prod(1 + a[idx], axis=1) - np.prod(1 + s[idx], axis=1))
    comparisons[f'{left}_menos_{right}'] = {'diferenca_pp': float(100 * (np.prod(1 + a) - np.prod(1 + s))),
                                           'ic95_pp': np.percentile(delta, [2.5, 97.5]).tolist()}
bootstrap = {'replicas': 10000, 'semente': 44, 'bloco': 5, 'dias': n, 'comparacoes': comparisons}

pd.DataFrame(sensitivities).to_csv(OUT / 'sensibilidade_custos_ano.csv', index=False)
payload = {'periodo': '2026-01-02 a 2026-11-27', 'metodos': summary, 'auditoria': audits, 'bootstrap': bootstrap, 'sensibilidade': sensitivities}
(OUT / 'analise_ano.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')

rows = []
for tag in NAMES:
    m = summary[tag]; native = m['nativo']; adj = m['ajustado']; nm = m['operacoes_nativas']
    rows.append({'metodo': tag, 'lucro_nativo': native['lucro_tester'], 'lucro_ajustado': adj['lucro'],
                 'retorno_nativo_pct': 100 * native['lucro_tester'] / CAPITAL, 'retorno_ajustado_pct': adj['retorno_pct'],
                 'pf_nativo': nm['fator_lucro'], 'pf_ajustado': adj['fator_lucro'], 'dd_nativo_pct': native['drawdown_pct'],
                 'dd_diario_ajustado_pct': adj['drawdown_fechamento_pct'], 'trades': int(native['trades']),
                 'compras': int(native['compras']), 'vendas': int(native['vendas']),
                 'acerto_nativo_pct': nm['acerto_pct'], 'acerto_ajustado_pct': adj['acerto_pct'],
                 'sinais_bloqueados': int(native['sinais_bloqueados'])})
pd.DataFrame(rows).to_csv(OUT / 'tabela_comparativa_ano.csv', index=False)

d = Drawing(720, 330); lp = LinePlot(); lp.x = 60; lp.y = 55; lp.width = 630; lp.height = 235
lp.data = [[(0, CAPITAL)] + [(i + 1, float(v)) for i, v in enumerate(curves[t].patrimonio_ajustado)] for t in NAMES]
lp.xValueAxis.valueMin = 0; lp.xValueAxis.valueMax = n; lp.xValueAxis.valueStep = 25
values = [CAPITAL] + [float(v) for t in NAMES for v in curves[t].patrimonio_ajustado]
lp.yValueAxis.valueMin = math.floor(min(values) / 500) * 500
lp.yValueAxis.valueMax = math.ceil(max(values) / 500) * 500
lp.yValueAxis.valueStep = 500
for i, (tag, c) in enumerate(zip(NAMES, ['#718096', '#d58a22', '#167D9A'])):
    lp.lines[i].strokeColor = colors.HexColor(c); lp.lines[i].strokeWidth = 1.8
    d.add(String(65 + i * 220, 315, NAMES[tag], fontSize=11, fillColor=colors.HexColor(c)))
d.add(lp); d.add(String(230, 18, 'Pregão do teste longo (0 = 02/01/2026)', fontSize=11))
d.add(String(60, 295, 'Patrimônio ajustado (R$)', fontSize=10))
renderPDF.drawToFile(d, str(OUT / 'curva_patrimonio_ano.pdf'))
pdf = pdfium.PdfDocument(str(OUT / 'curva_patrimonio_ano.pdf')); pdf[0].render(scale=2).to_pil().save(OUT / 'curva_patrimonio_ano.png'); pdf.close()
print(json.dumps({'tabela': rows, 'auditoria': audits, 'bootstrap': comparisons, 'sensibilidade': sensitivities}, ensure_ascii=False, indent=1))
