"""Auditoria e estatisticas reproduziveis; nao envia ordens nem acessa a conta."""
from pathlib import Path
import json, hashlib, math
import numpy as np
import pandas as pd
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics import renderPDF
from reportlab.lib import colors
import pypdfium2 as pdfium

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'resultados'
NAMES={'padrao':'Padrão fixo','estatico':'Genético estático','adaptativo':'Genético adaptativo'}
DIAGNOSTICS={'padrao_ema':'Padrão com EMA (diagnóstico)','auditoria_travas':'Auditoria das travas'}
def read(tag,suffix):
    return pd.read_csv(OUT/f'TF_{tag}_{suffix}.csv',sep=';')
def metric(pnl):
    wins=pnl[pnl>0]; losses=pnl[pnl<0]
    return {'lucro':float(pnl.sum()),'fator_lucro':float(wins.sum()/-losses.sum()) if len(losses) else None,
            'acerto_pct':float(100*(pnl>0).mean()) if len(pnl) else None,
            'ganho_medio':float(wins.mean()) if len(wins) else None,'perda_media':float(losses.mean()) if len(losses) else None}
summary={}; curves={}; audits={}; sensitivities=[]
for tag in [*NAMES,*DIAGNOSTICS]:
    native=read(tag,'resumo').iloc[0].to_dict()
    daily=read(tag,'diario'); deals=read(tag,'negocios')
    daily['data']=pd.to_datetime(daily.dia.astype(str),format='%Y%m%d')
    if len(deals): deals['data']=pd.to_datetime(deals.hora).dt.normalize()
    else: deals['data']=pd.Series(dtype='datetime64[ns]')
    # Acrescimo conservador: R$ 2 por contrato/lado + R$ 1 de derrapagem por lado.
    # Aplica derrapagem tambem ao alvo. Nao altera trajetoria, lote ou selecao do EA.
    deals['liquido_nativo']=deals[['lucro','comissao','taxa','swap']].sum(axis=1)
    deals['ajustado']=deals.liquido_nativo-3*deals.volume
    by_position=deals.groupby('posicao').agg(pnl=('ajustado','sum'),native=('liquido_nativo','sum'),
                  inicio=('hora','min'),fim=('hora','max'),volume=('volume','sum'))
    pnl=by_position.pnl
    adjusted_day=deals.groupby('data').ajustado.sum().reindex(daily.data,fill_value=0).to_numpy()
    eq=20000+np.cumsum(adjusted_day)
    peaks=np.maximum.accumulate(np.r_[20000,eq])[1:]
    ret=adjusted_day/np.r_[20000,eq[:-1]]
    table=pd.DataFrame({'data':daily.data,'pnl_ajustado':adjusted_day,'patrimonio_ajustado':eq,'retorno_diario':ret})
    table.to_csv(OUT/f'{tag}_curva_ajustada.csv',index=False)
    curves[tag]=table
    adj=metric(pnl);adj.update(retorno_pct=100*(eq[-1]/20000-1),drawdown_fechamento_pct=float(100*np.max((peaks-eq)/peaks)),dias=len(daily))
    buys=deals[deals.entrada==0]
    audits[tag]={
      'entradas_com_sl_tp':bool(((buys.sl>0)&(buys.tp>0)).all()),
      'orientacao_sl_tp':bool((((buys.tipo==0)&(buys.sl<buys.preco)&(buys.tp>buys.preco))|((buys.tipo==1)&(buys.sl>buys.preco)&(buys.tp<buys.preco))).all()),
      'sem_pernoite':bool((pd.to_datetime(by_position.inicio).dt.date==pd.to_datetime(by_position.fim).dt.date).all()),
      'max_entradas_por_dia':int(daily.entradas.max()),'max_lotes':float(buys.volume.max()) if len(buys) else 0,
      'entradas_horario':bool(((pd.to_datetime(buys.hora).dt.hour*60+pd.to_datetime(buys.hora).dt.minute>=600)&(pd.to_datetime(buys.hora).dt.hour*60+pd.to_datetime(buys.hora).dt.minute<990)).all()),
      'dias_travados':int(daily.trava.sum()),'dias_travados_positivos':int(((daily.trava==1)&(daily.resultado_realizado>0)).sum()),'dias_travados_negativos':int(((daily.trava==1)&(daily.resultado_realizado<0)).sum()),
      'erros_ordem':int(native['erros_ordem']), 'custos_nativos':float(deals[['comissao','taxa','swap']].sum().sum())}
    summary[tag]={'nome':NAMES.get(tag,DIAGNOSTICS.get(tag)),'nativo':native,'ajustado':adj,
                  'operacoes_nativas':metric(by_position.native),
                  'papel':'comparacao_principal' if tag in NAMES else 'diagnostico'}
    by_position.to_csv(OUT/f'{tag}_operacoes_agrupadas.csv')
    if tag in NAMES:
        for fee,ticks in [(4,1),(4,2),(4,3),(8,1)]:
            p=deals.liquido_nativo-deals.volume*(fee/2+ticks)
            sensitivities.append({'metodo':tag,'custo_roundtrip':fee,'ticks_por_lado':ticks,'lucro_ajustado':float(p.sum())})

cycles=read('adaptativo','ciclos')
audits['walk_forward']={'ciclos':len(cycles),'todos_causais':bool(((pd.to_datetime(cycles.treino_fim)<pd.to_datetime(cycles.validacao_inicio))&(pd.to_datetime(cycles.validacao_fim)<pd.to_datetime(cycles.execucao))).all()),'elegiveis':int(cycles.elegivel.sum()),'avaliacoes_treino':int(cycles.avaliacoes.sum())}
bars=read('adaptativo','barras');bt=pd.to_datetime(bars.hora)
audits['dados']={'barras':len(bars),'inicio':str(bt.min()),'fim':str(bt.max()),'duplicadas':int(bt.duplicated().sum()),'ordenadas':bool(bt.is_monotonic_increasing),'ohlc_invalido':int(((bars.maxima<bars[['abertura','fechamento','minima']].max(axis=1))|(bars.minima>bars[['abertura','fechamento','maxima']].min(axis=1))|(bars[['abertura','maxima','minima','fechamento']]<=0).any(axis=1)).sum()),'dias_teste':len(curves['adaptativo'])}
assert audits['walk_forward']['todos_causais']
for t in [*NAMES,*DIAGNOSTICS]:
    a=audits[t]
    assert a['entradas_com_sl_tp'] and a['orientacao_sl_tp'] and a['sem_pernoite'] and a['entradas_horario']
    assert a['max_entradas_por_dia']<=5 and a['max_lotes']<=2 and a['erros_ordem']==0
    assert abs(summary[t]['nativo']['lucro_tester']-read(t,'negocios')[['lucro','comissao','taxa','swap']].sum().sum())<0.01

# Bootstrap circular pareado; dias sem operacoes incluidos, blocos de cinco.
n=len(curves['adaptativo'])
assert n == 40
for tag in NAMES:
    assert curves[tag].data.equals(curves['adaptativo'].data), 'Datas devem coincidir no bootstrap pareado'
rng=np.random.default_rng(44); starts=rng.integers(0,n,(10000,math.ceil(n/5)))
idx=((starts[:,:,None]+np.arange(5))%n).reshape(10000,-1)[:,:n]
comparisons={}
for left,right in [('adaptativo','estatico'),('adaptativo','padrao'),('estatico','padrao')]:
    a=curves[left].retorno_diario.to_numpy(); s=curves[right].retorno_diario.to_numpy()
    delta=100*(np.prod(1+a[idx],axis=1)-np.prod(1+s[idx],axis=1))
    comparisons[f'{left}_menos_{right}']={'diferenca_pp':float(100*(np.prod(1+a)-np.prod(1+s))),
                                         'ic95_pp':np.percentile(delta,[2.5,97.5]).tolist()}
# Mantem os campos antigos para compatibilidade com o gerador de documentos.
bootstrap={'replicas':10000,'semente':44,'bloco':5,'dias':n,**comparisons['adaptativo_menos_estatico'],
           'comparacoes':comparisons,
           'interpretacao':'Exploratorio; custos pos-processados; nao reexecuta treinamento; recorte examinado no desenvolvimento. Padrao sem EMA muda tambem o filtro, nao isola o efeito da otimizacao.'}
pd.DataFrame(sensitivities).to_csv(OUT/'sensibilidade_custos.csv',index=False)
payload={'metodos':summary,'auditoria':audits,'bootstrap':bootstrap,'sensibilidade':sensitivities}
(OUT/'analise.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
d=Drawing(720,330);lp=LinePlot();lp.x=60;lp.y=55;lp.width=630;lp.height=235
lp.data=[[(0,20000)]+[(i+1,float(v)) for i,v in enumerate(curves[t].patrimonio_ajustado)] for t in NAMES]
lp.xValueAxis.valueMin=0;lp.xValueAxis.valueMax=n;lp.xValueAxis.valueStep=5
values=[20000]+[float(v) for t in NAMES for v in curves[t].patrimonio_ajustado]
lp.yValueAxis.valueMin=math.floor(min(values)/300)*300
lp.yValueAxis.valueMax=math.ceil(max(values)/300)*300
lp.yValueAxis.valueStep=300
for i,(tag,c) in enumerate(zip(NAMES,['#718096','#d58a22','#167D9A'])):
    lp.lines[i].strokeColor=colors.HexColor(c);lp.lines[i].strokeWidth=1.8
    d.add(String(65+i*220,315,NAMES[tag],fontSize=11,fillColor=colors.HexColor(c)))
d.add(lp);d.add(String(290,18,'Pregão do teste (0 = início)',fontSize=11));d.add(String(60,295,'Patrimônio ajustado (R$)',fontSize=10))
renderPDF.drawToFile(d,str(OUT/'curva_patrimonio.pdf'))
pdf=pdfium.PdfDocument(str(OUT/'curva_patrimonio.pdf'));pdf[0].render(scale=2).to_pil().save(OUT/'curva_patrimonio.png');pdf.close()
rows=[]
for tag in ['padrao','padrao_ema','estatico','adaptativo']:
    m=summary[tag]; native=m['nativo']; adj=m['ajustado']; nm=m['operacoes_nativas']
    rows.append({'metodo':tag,'lucro_nativo':native['lucro_tester'],'lucro_ajustado':adj['lucro'],
                 'retorno_nativo_pct':native['lucro_tester']/200,
                 'retorno_ajustado_pct':adj['retorno_pct'],'pf_nativo':nm['fator_lucro'],
                 'pf_ajustado':adj['fator_lucro'],'dd_nativo_pct':native['drawdown_pct'],
                 'dd_diario_ajustado_pct':adj['drawdown_fechamento_pct'],'trades':int(native['trades']),
                 'compras':int(native['compras']),'vendas':int(native['vendas']),
                 'acerto_nativo_pct':nm['acerto_pct'],'acerto_ajustado_pct':adj['acerto_pct'],
                 'ganho_medio_nativo':nm['ganho_medio'],'perda_media_nativa':nm['perda_media'],
                 'ganho_medio_ajustado':adj['ganho_medio'],'perda_media_ajustada':adj['perda_media'],
                 'sinais_bloqueados':int(native['sinais_bloqueados'])})
pd.DataFrame(rows).to_csv(OUT/'tabela_comparativa.csv',index=False)
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.suffix in ('.csv','.html')}
(OUT/'sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
# Manifesto completo dos artefatos de reproducao; exclui .git e o proprio manifesto.
files=[p for p in ROOT.iterdir() if p.is_file() and p.name!='sha256.json']
files += [p for folder in ['configuracoes','resultados'] for p in (ROOT/folder).rglob('*') if p.is_file()]
(ROOT/'sha256.json').write_text(json.dumps({p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)},indent=2),encoding='utf-8')
print(json.dumps(payload,ensure_ascii=False,indent=2))
