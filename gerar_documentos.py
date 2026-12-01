from pathlib import Path
import json
import pandas as pd
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT=Path(__file__).resolve().parent
A=json.loads((ROOT/'resultados/analise.json').read_text(encoding='utf-8'))
M=A['metodos']; tags=['padrao','estatico','adaptativo']
def f(v,d=2):return '—' if v is None else f'{v:,.{d}f}'.replace(',','X').replace('.',',').replace('X','.')
def native_rows():
    return [[M[t]['nome'],f(M[t]['nativo']['lucro_tester']),f(M[t]['nativo']['fator_lucro']) if M[t]['nativo']['trades'] else '—',f(M[t]['nativo']['drawdown_pct']),str(int(M[t]['nativo']['trades'])),f(M[t]['nativo']['acerto_pct']) if M[t]['nativo']['trades'] else '—'] for t in tags]
def adj_rows():return [[M[t]['nome'],f(M[t]['ajustado']['lucro']),f(M[t]['ajustado']['retorno_pct']),f(M[t]['ajustado']['fator_lucro']),f(M[t]['ajustado']['drawdown_fechamento_pct'])] for t in tags]
refs=[
('Enunciado da disciplina','Trabalho Final.pdf, professor Alexandre Pimenta, entrega 01/12/2026.'),
('B3 — especificação do minicontrato','https://www.b3.com.br/en_us/products-and-services/trading/equities/mini-ibovespa-futures.htm'),
('MetaQuotes — testes e indicadores','https://www.mql5.com/en/docs/runtime/testing'),
('MetaQuotes — parâmetros de inicialização','https://www.metatrader5.com/en/terminal/help/start_advanced/start'),
('MetaQuotes — estatísticas do testador','https://www.mql5.com/en/docs/constants/environment_state/statistics'),
('MetaQuotes — séries históricas','https://www.mql5.com/en/docs/series/copyrates')]

slides=[
dict(title='Robô RSI com algoritmo genético',body=['WIN$ no MetaTrader 5','Lucas Gontijo • André Carvalho Araújo','Kauan Eduardo da Silveira','Trabalho final · 1º de dezembro de 2026'],person='Lucas',notes='Nosso trabalho implementa um robô de day trade para o mini índice no MetaTrader 5. Mantivemos a ideia da proposta: regras de negociação fixas e um algoritmo genético que ajusta cinco parâmetros. Agora temos o código MQL5 compilado, os testes e uma comparação entre a configuração convencional, uma configuração otimizada uma vez e outra que reaprende periodicamente. O objetivo da comparação é verificar se a adaptação ajuda neste recorte histórico. Os resultados são de simulação.'),
dict(title='Regras de entrada e saída',table=[['Compra','Venda'],['RSI cruza L para cima','RSI cruza U para baixo'],['Preço acima da EMA50','Preço abaixo da EMA50'],['Stop abaixo da entrada','Stop acima da entrada']],footer='Sinal em barra fechada. EMA nos genéticos; padrão sem EMA. Stop = k × ATR14.',person='Lucas',notes='A tabela mostra os dois lados da estratégia. Na compra, o RSI cruza o limite inferior para cima e o fechamento precisa estar acima da média de 50 períodos. Na venda, ocorre o contrário: o RSI cruza o limite superior para baixo e o fechamento fica abaixo da média. O robô usa barras de cinco minutos já encerradas e envia a entrada no primeiro tick da barra seguinte. O ATR define o tamanho do stop. O alvo é um múltiplo desse stop. Cada entrada já inclui as duas proteções.'),
dict(title='Gestão de risco',table=[['Controle','Configuração'],['Risco planejado por operação','0,5% do patrimônio'],['Limites diários','Perda de 1,5% e ganho de 3%'],['Tamanho e frequência','Até 2 contratos e 5 entradas'],['Entradas e zeragem','10h–16h30 e 16h55']],footer='Limites diários consideram resultado realizado e posição aberta.',person='Lucas',notes='O tamanho da posição depende do risco. Com capital de vinte mil reais, meio por cento representa cem reais de risco planejado por operação. O cálculo considera a distância do stop e custos estimados. Se nem um contrato couber nesse orçamento, o robô ignora a entrada. Além disso, há limite de dois contratos e cinco entradas por dia. Quando o resultado do dia atinge perda de um e meio por cento ou ganho de três por cento, o robô fecha a posição e bloqueia novas entradas. Às dezesseis e cinquenta e cinco, ele também zera. Gaps podem ultrapassar o limite planejado.'),
dict(title='Cinco parâmetros ajustáveis',table=[['Gene','Busca','Padrão'],['n: período RSI','7 a 21','14'],['L: limite inferior','20 a 40','30'],['U: limite superior','60 a 80','70'],['k: stop em ATR','1 a 3, passo 0,25','2'],['m: alvo em stops','1 a 3, passo 0,25','2']],footer='535.815 combinações possíveis. Nos genéticos, EMA50 e ATR14 permanecem fixos.',person='Lucas',notes='Cada linha da tabela corresponde a um gene. O indivíduo completo reúne os cinco valores: período do RSI, limite inferior, limite superior, multiplicador do stop e multiplicador do alvo. Nos métodos genéticos, as regras de compra e venda não mudam. Todos os valores estão em conjuntos discretos, inclusive os multiplicadores, que avançam de zero vírgula vinte e cinco. O espaço tem quinhentas e trinta e cinco mil oitocentas e quinze combinações. Escolhemos o algoritmo genético para explorar esse espaço por simulação. Ele não garante a melhor combinação global. O André vai explicar como a busca funciona.'),
dict(title='Busca genética',body=['60 indivíduos, até 40 gerações','Torneio, cruzamento e mutação','2 elites e sementes 11, 22 e 33','Fitness = retorno (%) − 2 × drawdown (%)'],footer='Treino: pelo menos 30 operações e drawdown de até 10%.',person='André',notes='Começamos com sessenta combinações. Avaliamos cada uma em uma simulação e damos preferência às de maior fitness. A fitness é o retorno percentual menos duas vezes o drawdown percentual, então ela considera ganho e queda do patrimônio. Um torneio seleciona os pais, o cruzamento mistura genes e a mutação sorteia novos valores. Preservamos os dois melhores indivíduos de cada geração. Rodamos três sementes fixas para reproduzir o resultado. A busca para após quarenta gerações ou dez sem melhora. Uma fitness pode ser negativa e ainda ser a melhor entre as candidatas elegíveis.'),
dict(title='Aprendizado em janelas móveis',table=[['Treinamento','Validação','Execução'],['60 pregões','20 pregões','5 pregões'],['Busca dos parâmetros','Escolha da candidata','Parâmetros congelados']],footer='A janela avança 5 pregões. Cada seleção usa somente o passado.',person='André',notes='A tabela separa as três etapas. Primeiro, usamos sessenta pregões para a busca genética. Depois, vinte pregões diferentes para escolher entre as melhores candidatas. A validação exige lucro positivo, pelo menos dez operações e drawdown de até cinco por cento. A configuração escolhida fica congelada nos próximos cinco pregões de execução. Depois, avançamos as janelas. Se nenhuma candidata passar, o robô fica zerado. No teste realizado, houve oito ciclos e todos tiveram candidata elegível. O estático usa a mesma escolha inicial do adaptativo, mas mantém esses parâmetros até o final.'),
dict(title='Protocolo do experimento',table=[['Item','Escolha'],['Fonte e ativo','XP Demo, série WIN$'],['Período','03/08 a 28/09/2026, 40 pregões'],['Capital e gráfico','R$ 20.000, M5'],['Modelo principal','Todos os ticks gerados'],['Comparação','Padrão, estático e adaptativo']],footer='Ticks reais da série apresentaram ausências e inconsistências.',person='André',notes='Os três métodos usam o mesmo período, capital e regras de risco. O recorte vai de três de agosto a vinte e oito de setembro e contém quarenta pregões. Usamos a série WIN da conta demo da XP. Tentamos o modo de ticks reais, mas o próprio MetaTrader registrou ausência e descarte de ticks. A auditoria também encontrou execuções incompatíveis nessa série ajustada. Por isso, a comparação principal utiliza todos os ticks gerados. É uma limitação importante: o teste não reconstrói a execução real na bolsa. O período também foi inspecionado durante o desenvolvimento, então não é uma amostra cega.'),
dict(title='Resultados do Strategy Tester',table=[['Método','Resultado R$','PF','DD %','Trades','Acerto %']]+native_rows(),footer='Nativo: custos registrados = R$ 0. Drawdown intradiário do MT5.',person='André',notes='Nesta tabela estão os números do testador, antes do nosso ajuste adicional de custos. Na v1.10, o padrão sem EMA fez 20 operações e perdeu R$ 364,60. O padrão antigo com EMA continua como diagnóstico, com zero operações. O estático fez quarenta e quatro operações e perdeu quinhentos e cinco reais. O adaptativo fez trinta e seis operações e ganhou seiscentos e oitenta e quatro reais, com cinquenta por cento de acerto e drawdown de aproximadamente dois vírgula zero quatro por cento. A vantagem não depende apenas de acertar mais: o tamanho dos ganhos e perdas também importa. Como o testador não registrou tarifas, o Kauan vai mostrar o ajuste de custos.'),
dict(title='Resultado após custos hipotéticos',chart=True,footer='Ajuste posterior: R$ 4 por contrato/operação + 1 tick de R$ 1 por lado.',person='Kauan',notes='O gráfico mostra o patrimônio ao final de cada pregão depois do ajuste. Descontamos quatro reais por contrato na operação completa e mais um real de derrapagem por contrato em cada lado. São hipóteses da proposta, não uma tarifa confirmada da XP. O adaptativo termina com vinte mil quatrocentos e oito reais, enquanto o estático termina com dezenove mil cento e quarenta e sete reais. O padrão sem EMA termina em R$ 19.515,40, após custos. Esse ajuste é posterior às operações: ele não recalcula o lote, os sinais nem as travas. Portanto, ele mede a sensibilidade desses negócios aos custos, sem reproduzir toda a execução com custos.'),
dict(title='Robustez do resultado',table=[['Cenário do adaptativo','Resultado R$'],['R$ 4 e 1 tick por lado','408,00'],['R$ 4 e 2 ticks por lado','316,00'],['R$ 4 e 3 ticks por lado','224,00'],['R$ 8 e 1 tick por lado','224,00']],footer='Bootstrap exploratório: diferença de 6,31 p.p. IC 95% de 1,43 a 11,85 p.p.',person='Kauan',notes='A tabela aumenta os custos sem alterar a lista de operações. O resultado do adaptativo continua positivo nos cenários mostrados, mas cai de quatrocentos e oito para duzentos e vinte e quatro reais. Também fizemos um bootstrap pareado em blocos de cinco pregões, com dez mil reamostragens. A diferença de retorno entre adaptativo e estático foi de seis vírgula trinta e um pontos percentuais. O intervalo aproximado ficou acima de zero, mas a evidência é exploratória: há apenas quarenta pregões, o período foi inspecionado no desenvolvimento e a reamostragem não repete o treinamento.'),
dict(title='Verificações funcionais',body=['Compilação: 0 erros e 0 avisos','Compras e vendas com SL e TP','Sem posições de um dia para outro','Travas testadas: 27 ganhos e 8 perdas'],footer='Teste separado com limites de ±0,05%. Não integra a comparação econômica.',person='Kauan',notes='Além do desempenho, verificamos o funcionamento exigido pelo enunciado. O código compilou sem erros e sem avisos. As operações auditadas têm stop e alvo do lado correto, respeitam os horários e não atravessam para outro pregão. Para testar as duas travas diárias, usamos um cenário separado com limites pequenos, de zero vírgula zero cinco por cento. Assim, observamos vinte e sete dias travados com ganho e oito com perda, sem nova entrada nesses dias. Esse teste serve para verificar o código e não deve ser apresentado como resultado econômico da estratégia principal.'),
dict(title='Conclusão',body=['Adaptação favorável neste recorte','Resultado ajustado: +R$ 408,00','Menor drawdown que o estático','Novo período independente ainda necessário'],footer='Limites: série ajustada, ticks gerados e custos pós-processados.',person='Kauan',notes='Concluímos que o reaprendizado foi favorável neste recorte: o adaptativo teve resultado ajustado positivo e superou o estático em retorno, com menor drawdown. Isso apoia a hipótese de forma descritiva, mas não demonstra rentabilidade futura. O padrão sem EMA operou, mas a comparação com os genéticos muda também o filtro de tendência e não isola o efeito da otimização. Também há limitações da série ajustada, da geração de ticks e do ajuste posterior de custos. O próximo passo de pesquisa seria repetir o protocolo em um período realmente independente e em contratos com vencimento, usando custos e execuções mais realistas. Entregamos o código, os presets, os relatórios e os arquivos que permitem reproduzir e conferir os cálculos.')]
for s in slides:s['notes']+='\nFontes: resultados/analise.json, arquivos CSV e relatórios HTML do MT5. Método: proposta do grupo e documentação MetaQuotes.'
(ROOT/'conteudo_apresentacao.json').write_text(json.dumps(slides,ensure_ascii=False,indent=2),encoding='utf-8')

def newdoc(title):
    d=Document();sec=d.sections[0];sec.page_width=Inches(8.5);sec.page_height=Inches(11)
    sec.top_margin=sec.bottom_margin=Inches(.7);sec.left_margin=sec.right_margin=Inches(.8)
    for name in ['Normal','Title','Subtitle','Heading 1','Heading 2']:
        st=d.styles[name];st.font.name='Calibri';st.font.color.rgb=RGBColor(0,0,0)
        for border in st._element.xpath('.//w:pBdr'):border.getparent().remove(border)
    d.styles['Normal'].font.size=Pt(11);d.styles['Normal'].paragraph_format.space_after=Pt(7)
    d.styles['Normal'].paragraph_format.line_spacing=1.08
    d.styles['Title'].font.size=Pt(25);d.styles['Heading 1'].font.size=Pt(17);d.styles['Heading 2'].font.size=Pt(13)
    d.add_heading(title,0)
    foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    foot.add_run('Lucas, André e Kauan  •  ')
    fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');foot._p.append(fld)
    d.core_properties.author='Lucas Gontijo; André Carvalho Araújo; Kauan Eduardo da Silveira'
    return d
def p(d,t):d.add_paragraph(t)
def h(d,t):d.add_heading(t,1)
def page(d,t):
    hd=d.add_heading(t,1);hd.paragraph_format.page_break_before=True
def table(d,headers,rows,widths=None):
    tb=d.add_table(rows=1,cols=len(headers));tb.autofit=False
    if widths:
        for col,w in zip(tb.columns,widths):col.width=Inches(w)
    for c,t in zip(tb.rows[0].cells,headers):c.text=str(t)
    for row in rows:
        for c,t in zip(tb.add_row().cells,row):c.text=str(t)
    borders=OxmlElement('w:tblBorders')
    for edge in ['top','left','bottom','right','insideH','insideV']:
        e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
    tb._tbl.tblPr.append(borders)
    for i,row in enumerate(tb.rows):
        for j,c in enumerate(row.cells):
            if widths:c.width=Inches(widths[j]*6.9/sum(widths))
            pr=c._tc.get_or_add_tcPr();shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'17344B' if i==0 else ('F0F4F7' if i%2 else 'FFFFFF'));pr.append(shade)
            mar=OxmlElement('w:tcMar')
            for side in ['top','bottom','left','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),'90');e.set(qn('w:type'),'dxa');mar.append(e)
            pr.append(mar)
            for pa in c.paragraphs:
                pa.paragraph_format.space_after=Pt(2)
                for run in pa.runs:run.font.size=Pt(10);run.bold=i==0;run.font.color.rgb=RGBColor.from_string('FFFFFF' if i==0 else '000000')
    rep=OxmlElement('w:tblHeader');tb.rows[0]._tr.get_or_add_trPr().append(rep)
    d.add_paragraph().paragraph_format.space_after=Pt(0)

d=newdoc('Robô RSI com algoritmo genético')
p(d,'Trabalho final de Modelagem e Projeto de Algoritmos para o Mercado Financeiro')
p(d,'Lucas Gontijo • André Carvalho Araújo • Kauan Eduardo da Silveira\nProfessor Alexandre Pimenta\nEntrega: 1º de dezembro de 2026 • Testes realizados em 30 de novembro de 2026')
h(d,'Resumo dos resultados')
p(d,'Implementamos um Expert Advisor MQL5 com regras RSI, filtro EMA50, proteção ATR e otimização genética em janelas móveis. No recorte de 40 pregões, o adaptativo apresentou R$ 684,00 no Strategy Tester e R$ 408,00 após ajuste hipotético de custos. O estático apresentou −R$ 505,00 e −R$ 853,00, respectivamente. A nova referência sem EMA fez 20 operações, com −R$ 364,60 nativos e −R$ 484,60 ajustados; a referência antiga com EMA não operou. O resultado favorece a adaptação neste recorte, com limitações que impedem tratá-lo como validação independente de rentabilidade.')
h(d,'Entregas e evidências')
table(d,['Exigência','Arquivo ou evidência'],[
('Expert Advisor configurável','Robo_RSI_Genetico_WalkForward.mq5 e .ex5'),('Compilação','compilacao.log: 0 erros e 0 avisos'),('Aprendizado periódico','8 ciclos, janelas de 60/20/5 pregões'),('Backtest e comparação','resultados/TF_padrao.html, TF_estatico.html e TF_adaptativo.html'),('Gestão de risco','SL/TP, volume, horários, ganho e perda diários'),('Apresentação','Apresentacao_Trabalho_Final.pptx e roteiro dividido pelo grupo')],[2.0,4.9])
p(d,'Este relatório complementa as duas entregas centrais do enunciado: o arquivo .mq5 e a apresentação. Os arquivos auxiliares documentam parâmetros, resultados e reprodução. Não foram realizadas operações na conta; as ordens descritas pertencem ao Strategy Tester.')

page(d,'Estratégia e gestão de risco')
p(d,'Com InpFiltroEMA=true, a compra exige cruzamento do RSI acima de L e fechamento acima da EMA50. A venda exige cruzamento abaixo de U e fechamento abaixo da EMA50. Os sinais usam duas barras encerradas; a ordem ocorre no primeiro tick de uma nova barra M5. Não há inversão direta nem aumento de posição perdedora. Na v1.10, padrao.set usa InpFiltroEMA=false; os genéticos preservam true. padrao_ema.set conserva o padrão antigo como diagnóstico.')
p(d,'Cada entrada inclui stop de k vezes o ATR14 e alvo de m vezes a distância do stop. Os indicadores são os nativos do MT5. As distâncias usam grade de 5 pontos, coerente com o contrato WIN da B3. A série ajustada WIN$ da XP anuncia tick de 1 ponto; o EA mantém o valor monetário informado pelo símbolo e aplica a grade econômica configurável InpPassoPreco=5.')
table(d,['Controle','Valor padrão'],[('Capital do teste','R$ 20.000'),('Risco planejado por operação','0,5% do patrimônio'),('Volume','Automático, até 2 contratos; lote fixo opcional ainda limitado pelo risco'),('Perda e ganho diários','1,5% e 3% do patrimônio no início do dia'),('Frequência','No máximo 5 entradas por pregão'),('Horários','Entradas 10h00 até antes de 16h30; zeragem a partir de 16h55'),('Custos estimados para dimensionar risco','R$ 4 por contrato completo e 1 tick de derrapagem por lado')],[2.4,4.5])
p(d,'A quantidade é o orçamento de risco dividido pelo risco estimado por contrato, arredondado para baixo e limitado por volume e margem. A ordem é bloqueada quando nenhum contrato cabe. O stop não é encurtado para forçar uma entrada. A verificação de margem e a validação da ordem usam funções nativas.')
p(d,'As travas consideram resultado realizado mais posição aberta, em cada tick. Ao atingir o limite, o EA tenta encerrar a posição e bloqueia novas entradas até o próximo dia. O limite é um gatilho, não garantia de perda máxima. Os horários usam o relógio do servidor com ajuste configurável, zero neste teste. Antes de reutilizar em outro servidor, é necessário conferir o alinhamento de horário.')

page(d,'Algoritmo genético e causalidade')
table(d,['Gene','Domínio','Referência fixa'],[('n','7 a 21, inteiro','14'),('L','20 a 40, inteiro','30'),('U','60 a 80, inteiro','70'),('k','1 a 3, passo 0,25','2'),('m','1 a 3, passo 0,25','2')],[1.3,3.3,2.3])
p(d,'O espaço contém 535.815 combinações. A população tem 60 indivíduos, até 40 gerações, torneio de tamanho 3, cruzamento uniforme com probabilidade 0,8 e mutação por indivíduo de 0,2. Na mutação, cada gene tem probabilidade 0,2 de ser sorteado. Dois elites permanecem. Há parada após dez gerações sem melhora e sementes 11, 22 e 33. O teto é 7.140 avaliações de treino por ciclo; o adaptativo executou 32.064 avaliações nos oito ciclos.')
p(d,'A fitness é o retorno percentual menos duas vezes o drawdown percentual. O treinamento descarta candidatas com menos de 30 operações ou drawdown acima de 10%. As cinco melhores distintas por semente seguem para validação. A seleção final exige lucro positivo, pelo menos dez operações e drawdown de até 5%. A maior fitness vence; empates priorizam menor drawdown e menor giro. Fitness negativa não significa automaticamente inelegibilidade.')
p(d,'Cada ciclo usa 60 pregões de treino, 20 de validação e cinco de execução. Somente barras anteriores ao início da execução participam da seleção. A auditoria confirmou as datas dos oito ciclos. Os parâmetros ficam congelados durante cada bloco. Sem candidata elegível, o EA fica zerado. O estático faz a mesma seleção inicial e a mantém durante todo o teste. Os CSVs também registram avaliações de vizinhos imediatos no treino, sem usar o futuro para selecionar.')
p(d,'O simulador interno usa barras M5, stop primeiro quando stop e alvo aparecem na mesma barra, derrapagem nas saídas a mercado e custos por contrato. Ele não reproduz integralmente as exigências históricas de margem e stops do intermediário. O testador externo executa a estratégia escolhida com a modelagem nativa do MT5. Essa diferença pode gerar divergência entre fitness e resultado de execução.')

page(d,'Dados e protocolo de avaliação')
p(d,'Fonte: histórico disponibilizado por XPMT5-DEMO para WIN$, série contínua ajustada do fornecedor. Teste: 03/08/2026 até 28/09/2026 inclusive, 40 pregões. O parâmetro ToDate=29/09 define o fim exclusivo. Os três métodos reiniciam em R$ 20.000 e preservam o patrimônio entre os blocos. O primeiro treino vai de 08/04 a 03/07 e a primeira validação de 06/07 a 31/07.')
p(d,'O experimento principal usa “Todos os ticks”, gerados pelo MT5 a partir do histórico disponível (Model=0). A tentativa com ticks reais registrou 1.911 minutos sem ticks, 8.792 minutos com ticks descartados e 36 barras de minuto ausentes apesar de haver ticks. A auditoria encontrou saídas registradas como Take Profit a preços incompatíveis com o alvo informado. Essa tentativa pertence ao histórico da v1.00, preservado na pasta local do trabalho; não é evidência econômica da reexecução v1.10.')
p(d,'O arquivo de barras exportado contém 24.884 registros M5, de 06/11/2025 a 28/09/2026, ordenados, sem timestamps duplicados ou OHLC inválidos na verificação realizada. Essa checagem não certifica completude do calendário, rolagem ou qualidade dos ticks. A série do fornecedor não expõe o contrato de cada barra; não houve reinício de indicadores a cada vencimento. Não interpolamos barras no código.')
h(d,'Tratamento dos custos')
p(d,'Os relatórios nativos registraram zero de comissão, taxas e swap. Para não confundir esse resultado com uma operação sem despesas, apresentamos separadamente um cenário ajustado: R$ 4 por contrato na ida e volta e R$ 1 de derrapagem por contrato por lado, equivalente a um tick de 5 pontos. Os R$ 4 são hipótese aprovada pelo grupo, não tarifa consultada da XP. O ajuste desconta R$ 3 por contrato em cada negócio de entrada ou saída, inclusive saídas no alvo, de forma conservadora.')
p(d,'O ajuste ocorre após o backtest e mantém negócios, volumes e escolhas do EA. Portanto, não reproduz o efeito dinâmico dos custos sobre dimensionamento e travas. O drawdown nativo é intradiário; o drawdown ajustado utiliza o patrimônio no fechamento dos pregões. São métricas diferentes e devem permanecer identificadas. Tributação pessoal não integra a análise.')

page(d,'Resultados comparativos')
h(d,'Relatórios nativos do MT5')
table(d,['Método','Lucro R$','PF','DD %','Trades','Acerto %'],native_rows(),[1.75,1.05,.65,.8,.65,1.0])
p(d,'DD: drawdown relativo máximo de patrimônio, medido pelo testador. PF: fator de lucro. O novo padrão sem EMA fez 20 operações. O diagnóstico padrao_ema repetiu zero operações e tem razões indefinidas. A mudança da referência altera também o filtro; a comparação não isola o efeito da busca genética.')
h(d,'Cenário com ajuste de custos')
table(d,['Método','Lucro R$','Retorno %','PF','DD diário %'],adj_rows(),[1.85,1.15,1.15,.8,1.45])
d.add_picture(str(ROOT/'resultados/curva_patrimonio.png'),width=Inches(5.7))
d.paragraphs[-1].alignment=WD_ALIGN_PARAGRAPH.CENTER
p(d,'O adaptativo realizou 20 compras e 16 vendas; o estático, uma compra e 43 vendas. Após custos, o ganho médio do adaptativo foi R$ 99,08 e a perda média R$ 76,41. O resultado favorece a adaptação frente ao estático neste recorte. O padrão sem EMA fez 15 compras e cinco vendas. O diagnóstico com EMA continua fora da comparação econômica principal.')

page(d,'Sensibilidade e verificações')
sensitivity={(x['metodo'],x['custo_roundtrip'],x['ticks_por_lado']):x['lucro_ajustado'] for x in A['sensibilidade']}
table(d,['Custo R$','Ticks/lado','Padrão R$','Estático R$','Adaptativo R$'],[[fee,ticks]+[f(sensitivity[(tag,fee,ticks)]) for tag in tags] for fee,ticks in [(4,1),(4,2),(4,3),(8,1)]],[1.1,1.1,1.5,1.5,1.5])
p(d,'Os cenários apenas recalculam despesas sobre as operações observadas. O bootstrap circular pareado usa os retornos diários ajustados, incluindo dias sem negócios, blocos de cinco pregões, 10.000 réplicas e semente 44. A diferença adaptativo menos estático foi 6,305 pontos percentuais; o intervalo percentil aproximado de 95% foi [1,431; 11,855] pontos percentuais. A reamostragem não repete o treinamento nem incorpora toda a incerteza de seleção.')
h(d,'Comparações adicionais com o padrão sem EMA')
for name, result in A['bootstrap']['comparacoes'].items():
    p(d, name.replace('_',' ') + ': diferença ' + f(result['diferenca_pp'],3) + ' p.p.; IC 95% [' + f(result['ic95_pp'][0],3) + '; ' + f(result['ic95_pp'][1],3) + '] p.p.')
p(d,'A retirada da EMA foi decidida após observar a ausência de operações. Essas comparações são exploratórias e alteram tanto os parâmetros quanto o filtro. A comparação adaptativo versus estático mantém o mesmo filtro.')
h(d,'Auditoria funcional')
p(d,'A compilação terminou com zero erros e zero avisos. Nas 80 operações dos dois métodos genéticos, todas as entradas tinham SL e TP com orientação correta, houve compras e vendas, não houve pernoite e o volume máximo foi dois contratos. O maior número de entradas em um dia foi quatro, abaixo do limite de cinco. Não houve erro de envio de ordens. Os oito ciclos usam treino e validação estritamente anteriores à execução.')
p(d,'Os limites de ganho e perda da configuração principal não foram acionados. Para verificar ambos, executamos um teste separado com RSI7, limites 40/60, stop de 1 ATR e travas diárias de ±0,05%. Ele teve 35 dias travados: 27 positivos e oito negativos, com no máximo uma entrada por dia. Esse teste verifica o mecanismo e não integra a comparação econômica. Presets e relatórios estão identificados como auditoria_travas.')
h(d,'Limites da conclusão')
p(d,'A amostra de 40 pregões é curta e foi examinada durante o desenvolvimento. Portanto, não corresponde ao teste final cego prometido na proposta. O resultado estatístico é exploratório. Não executamos o plano completo de 12 a 36 meses, comparação de treinos de 40/120 pregões ou validação por contratos individuais. A série ajustada, o custo pós-processado e a diferença entre simulador interno e testador restringem a generalização. O protótipo implementa os requisitos do enunciado, mas uma conclusão de rentabilidade exige uma nova avaliação independente.')

page(d,'Reprodução e referências')
p(d,'Abra Robo_RSI_Genetico_WalkForward.mq5 no MetaEditor e compile com F7. Copie o .ex5 para MQL5/Experts/TrabalhoFinal e os presets .set para MQL5/Profiles/Tester na pasta de dados do MT5. No testador, escolha WIN$, M5, “Todos os ticks”, depósito de R$ 20.000 e período de 03/08/2026 a 29/09/2026. Carregue padrao.set, estatico.set ou adaptativo.set e execute separadamente. A otimização externa do MT5 deve ficar desativada: o algoritmo genético está dentro do EA.')
p(d,'O script executar_testes.ps1 automatiza compilação, cópia e testes na instalação utilizada. Ele exige que o MT5 esteja fechado e permite informar outros caminhos. O script analisar_resultados.py confere os negócios, calcula custos, sensibilidade e bootstrap. As dependências Python estão em requirements.txt. Para gerar novamente os documentos, execute gerar_documentos.py após a análise. O código MQL5 funciona sem Python ou bibliotecas externas.')
p(d,'Os CSVs do EA saem em MetaQuotes/Terminal/Common/Files, prefixo TF_. O script copia esses arquivos e os HTMLs para resultados. analise.json contém as estatísticas consolidadas; sha256.json registra hashes dos arquivos de evidência. Os arquivos desta reexecução v1.10 ficam diretamente em resultados. Diagnósticos antigos da v1.00 não integram este repositório.')
p(d,'Para usar o modo adaptativo em outro período, altere tanto as datas do testador quanto InpInicioExecucao. É necessário histórico anterior suficiente para 80 pregões mais aquecimento. InpSomenteTester=true impede execução em gráfico de conta. Esse é o modo padrão da entrega. A reconstrução diária após reinicialização não preserva um bloqueio anterior se o resultado tiver se recuperado; essa limitação não ocorreu nos testes contínuos e exige tratamento antes de uma execução persistente fora do testador.')
h(d,'Referências consultadas em 30 de novembro de 2026')
for title,url in refs:p(d,title+' — '+url)
d.save(ROOT/'Relatorio_Trabalho_Final.docx')

r=newdoc('Roteiro da apresentação')
p(r,'Lucas: slides 1 a 4. André: slides 5 a 8. Kauan: slides 9 a 12.\nTempo sugerido: 10 a 12 minutos. Ensaiem apontando a tabela ou o gráfico durante a fala. As falas abaixo são apoio para estudo, não texto para acrescentar aos slides. O conteúdo foi atualizado para v1.10; um PPTX anterior precisa ser atualizado a partir de conteudo_apresentacao.json.')
for i,s in enumerate(slides):
    if i in [4,8]:r.add_page_break()
    r.add_heading(f"Slide {i+1}  {s['person']}  {s['title']}",2)
    p(r,s['notes'].split('\nFontes:')[0])
r.add_page_break();h(r,'Perguntas prováveis')
for q,a in [
('Por que existem dois padrões?','Na v1.10, o padrão sem EMA é a referência ativa, com 20 operações. O padrão antigo com EMA permanece como diagnóstico, com zero operações. A comparação com os genéticos muda também o filtro, portanto não isola a otimização.'),
('O algoritmo aprendeu a prever preços?','Ele buscou parâmetros por simulação. Não treinamos um classificador de alta ou baixa. Otimização evolutiva foi a técnica escolhida e permitida no enunciado.'),
('Por que a fitness pode ser negativa com lucro positivo?','Porque ela desconta duas vezes o drawdown. O retorno pode ser menor que essa penalidade. A seleção maximiza a fitness entre candidatas que passam nos filtros.'),
('O lucro final é 684 ou 408 reais?','684 é o resultado nativo do testador sem tarifas registradas. 408 é o cenário com desconto posterior de custos e derrapagem hipotéticos. Ambos estão identificados.'),
('Por que usar ticks gerados?','O histórico real da série ajustada apresentou ausências, descartes e execuções incompatíveis. Usamos um modelo explícito de simulação e preservamos o diagnóstico.'),
('Podemos afirmar que funciona no mercado?','O recorte favoreceu o adaptativo, mas é curto e foi examinado durante o desenvolvimento. Precisamos de dados e período independentes, custos reais e execução mais fiel.'),
('Como demonstrar?','Abra o .mq5 no MetaEditor, mostre a compilação e os inputs. No MT5, abra o relatório TF_adaptativo.html e mostre os negócios. Explique que o teste de travas é separado. Não é necessário executar todo o experimento ao vivo.')]:
    r.add_heading(q,2);p(r,a)
r.save(ROOT/'Roteiro_Lucas_Andre_Kauan.docx')
print('Documentos e conteúdo dos slides gerados.')
