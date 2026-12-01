# Robô RSI com aprendizado genético — v1.10

Trabalho de Lucas Gontijo, André Carvalho Araújo e Kauan Eduardo da Silveira.
Recompilação e reexecução em 01/12/2026. Todas as ordens pertencem ao Strategy Tester.

## Mudança da referência

O código v1.10 recebido neste repositório foi preservado. `InpFiltroEMA=true` mantém o comportamento anterior. A nova referência `padrao` usa RSI14, limites 30/70, stop 2 ATR, alvo 2 stops e **filtro EMA desligado**. Os dois métodos genéticos mantêm o filtro ligado. `padrao_ema` preserva a referência antiga, somente como diagnóstico, fora da comparação econômica principal.

A retirada do filtro foi decidida após observar zero operações na referência antiga. Comparar a nova referência aos métodos genéticos muda tanto os parâmetros quanto o filtro; isso não isola o efeito da otimização. Adaptativo versus estático mantém o mesmo filtro. Os intervalos são exploratórios, pois o recorte já foi examinado durante o desenvolvimento.

## Protocolo e verificações

- WIN$, XP Demo, M5, Model=0 (todos os ticks gerados), R$ 20.000, BRL.
- De 03/08/2026 a 28/09/2026 inclusive: 40 pregões; `ToDate=2026.09.29` exclusivo.
- Otimização do MT5 desligada; algoritmo genético interno preservado (60/20/5).
- Compilação: **0 errors, 0 warnings, 909 ms elapsed, cpu='X64 Regular'**.
- Regressão estático: −R$ 505,00, 44 operações, PF 0,728231622, DD 5,328850270% — confirmada.
- Regressão adaptativo: R$ 684,00, 36 operações, PF 1,558185082, DD 2,043985234% — confirmada.
- Diagnóstico com EMA: zero operações — confirmado.
- Auditoria separada das travas (Model=1): 35 dias travados, 27 positivos e 8 negativos — confirmada.
- Sem erros de ordem; entradas com SL/TP, horários, lotes e ausência de pernoite conferidos pelo analisador.

## Resultados

Valores monetários em reais. N/A = indefinido por ausência de operações. Custos ajustados: R$ 4 por contrato completo + R$ 1 por contrato em cada lado, descontados posteriormente. O ajuste não refaz sinais, lotes, seleção ou travas. DD nativo é máximo intradiário do MT5; DD ajustado é medido no fechamento diário.

| Métrica | Padrão sem EMA | Padrão com EMA (diagnóstico) | Estático | Adaptativo |
|---|---:|---:|---:|---:|
| Lucro nativo | −364,60 | 0,00 | −505,00 | 684,00 |
| Lucro ajustado | −484,60 | 0,00 | −853,00 | 408,00 |
| Retorno nativo % | −1,823 | 0,000 | −2,525 | 3,420 |
| Retorno ajustado % | −2,423 | 0,000 | −4,265 | 2,040 |
| PF nativo | 0,5415 | N/A | 0,7282 | 1,5582 |
| PF ajustado | 0,4457 | N/A | 0,5864 | 1,2966 |
| DD máximo nativo % | 2,0669 | 0,0000 | 5,3289 | 2,0440 |
| DD diário ajustado % | 2,4230 | 0,0000 | 6,0953 | 1,5890 |
| Operações | 20 | 0 | 44 | 36 |
| Compras / vendas | 15 / 5 | 0 / 0 | 1 / 43 | 20 / 16 |
| Acerto nativo % | 35,00 | N/A | 36,36 | 50,00 |
| Acerto ajustado % | 30,00 | N/A | 36,36 | 50,00 |
| Ganho médio nativo | 61,51 | N/A | 84,58 | 106,08 |
| Perda média nativa | −61,17 | N/A | −66,36 | −68,08 |
| Ganho médio ajustado | 64,93 | N/A | 75,58 | 99,08 |
| Perda média ajustada | −62,44 | N/A | −73,65 | −76,41 |
| Sinais bloqueados | 73 | 0 | 6 | 6 |

O acerto do padrão cai após custos porque uma operação positiva passa a negativa. Ganhos e perdas médios são calculados separadamente sobre operações positivas e negativas em cada cenário.

### Bootstrap pareado

Retornos diários ajustados, blocos circulares de 5 pregões, 10.000 réplicas, semente 44; mesmos índices reamostrados nas três comparações. Não reexecuta o treinamento. Diferença e intervalos em pontos percentuais.

| Comparação | Diferença observada | IC 95% |
|---|---:|---:|
| Adaptativo − estático | 6,305 | [1,431; 11,855] |
| Adaptativo − padrão | 4,463 | [−0,479; 10,541] |
| Estático − padrão | −1,842 | [−7,663; 5,540] |

As duas comparações contra o novo padrão incluem zero. O resultado não demonstra rentabilidade futura nem superioridade geral.

### Sensibilidade dos lucros ajustados

| Custo por contrato completo | Ticks por lado | Padrão | Estático | Adaptativo |
|---|---:|---:|---:|---:|
| R$ 4 | 1 | −484,60 | −853,00 | 408,00 |
| R$ 4 | 2 | −524,60 | −969,00 | 316,00 |
| R$ 4 | 3 | −564,60 | −1.085,00 | 224,00 |
| R$ 8 | 1 | −564,60 | −1.085,00 | 224,00 |

## Teste de período longo

Mesmo robô, inputs e custos, de 02/01 a 27/11/2026 (226 pregões; `ToDate=2026.11.28` exclusivo). Presets `configuracoes/*_ano`; análise em `analisar_resultados_ano.py`.

| Método | Após custos R$ | Retorno % | DD diário % | Trades |
|---|---:|---:|---:|---:|
| Padrão sem EMA | −1.616,40 | −8,08 | 9,55 | 82 |
| Estático | 0,00 | 0,00 | 0,00 | 0 |
| Adaptativo | −1.172,60 | −5,86 | 7,22 | 80 |

- O estático não operou: nenhuma combinação passou pela seleção inicial (treino set–nov/2025, validação dez/2025).
- O adaptativo teve 46 ciclos, 22 elegíveis. Resultado ajustado por trecho: jan–jul −R$ 1.327,60; 03/08–28/09 +R$ 458,20; out–nov −R$ 303,20.
- Nos 8 ciclos de agosto e setembro, os parâmetros escolhidos são idênticos aos do teste principal.
- Bootstrap adaptativo − padrão: +2,22 p.p., IC 95% [−8,73; 13,84].

A vantagem do adaptativo no recorte de 40 pregões não se confirmou no período longo.

## Arquivos e reprodução

- `.mq5`: fonte v1.10 original do repositório; `.ex5`: recompilado; `compilacao.log`: saída do compilador.
- `configuracoes/`: presets UTF-16 LE com BOM e CRLF. Os presets `teste_funcional` e `teste_genetico` são auxiliares antigos, não usados nesta comparação.
- `resultados/TF_*`: exportações CSV do EA e relatórios HTML/PNG dos cinco testes reexecutados.
- `resultados/analise.json`, `tabela_comparativa.csv`, `sensibilidade_custos.csv`: análise consolidada e valores sem arredondamento.
- `resultados/regressao_v110.json`: conferência contra os resultados esperados da v1.00.
- `sha256.json`: manifesto de integridade dos arquivos desta entrega; `resultados/sha256.json`: CSVs e HTMLs.
- `gerar_documentos.py`: gera o relatório DOCX, o roteiro DOCX (`Roteiro_Lucas_Andre_Kauan.docx`) e o conteúdo JSON dos slides.
- `atualizar_apresentacao.py`: aplica `conteudo_apresentacao.json` e as curvas ajustadas ao `Apresentacao_Trabalho_Final.pptx`, preservando o layout.
- `Relatorio_Trabalho_Final.docx`, `Apresentacao_Trabalho_Final.pptx` e `Roteiro_Lucas_Andre_Kauan.docx`: documentos alinhados à v1.10.

No MT5, encontre a pasta de dados pelo menu **Arquivo > Abrir Pasta de Dados**, feche o terminal e execute no PowerShell:

```powershell
.\executar_testes.ps1 -Dados 'CAMINHO_DA_PASTA_DE_DADOS'
```

O script compila na pasta `MQL5/Experts/TrabalhoFinal`, instala os presets, executa em sequência, verifica atualização dos arquivos e interrompe se houver divergência. Não encerra um MT5 já aberto. `InpSomenteTester=true` permanece em todos os presets usados. Não configure o EA em gráfico de conta.

```powershell
python -m pip install -r requirements.txt
python analisar_resultados.py
python analisar_resultados_ano.py
python gerar_documentos.py
python atualizar_apresentacao.py
```

Python serve à análise e geração dos documentos; o EA não depende dele. Após gerar novos documentos, execute novamente o analisador para atualizar o manifesto completo. Os relatórios HTML usam os PNGs da mesma pasta. Não há credenciais, números de conta ou logs de autenticação neste pacote.
