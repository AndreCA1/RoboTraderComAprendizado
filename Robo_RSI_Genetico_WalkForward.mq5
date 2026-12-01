// Lucas Gontijo, Andre Carvalho Araujo, Kauan Eduardo da Silveira
// Trabalho final - RSI / EMA / ATR + algoritmo genetico walk-forward.
// Standalone: nenhuma biblioteca externa, DLL ou Python necessario.
#property strict
#property version "1.10"
#property description "RSI com algoritmo genetico causal 60/20/5. Somente tester por padrao."

enum ModoModelo { PADRAO_FIXO=0, GENETICO_ESTATICO=1, GENETICO_ADAPTATIVO=2 };
input group "Execucao e identificacao"
input ModoModelo InpModo=GENETICO_ADAPTATIVO;
input bool InpSomenteTester=true;
input ulong InpMagic=30112026;
input string InpIdentificador="adaptativo";
input datetime InpInicioExecucao=D'2026.08.03 00:00';
input int InpAjusteHorarioMin=0; // horario local = servidor + ajuste (confirmar na XP)
input int InpInicioMin=600;      // 10:00
input int InpFimEntradasMin=990; // antes de 16:30
input int InpZeragemMin=1015;    // 16:55
input bool InpExportar=true;

input group "Estrategia e risco"
input int InpRSIPeriodo=14;
input double InpRSIInferior=30;
input double InpRSISuperior=70;
input double InpStopATR=2.0;
input double InpAlvoStop=2.0;
input bool InpFiltroEMA=true; // false = RSI sem filtro de tendencia (referencia padrao)
input double InpRiscoPct=0.5;
input double InpMaxLotes=2.0;
input double InpLoteFixo=0.0; // 0 = automatico; positivo continua limitado pelo risco
input double InpPerdaDiaPct=1.5;
input double InpGanhoDiaPct=3.0; // requisito adicional do enunciado final
input int InpMaxEntradasDia=5;
input int InpDesvioPontos=10; // tolerancia de execucao, NAO simula derrapagem
input double InpCustoRoundTrip=4.0; // hipotese monetaria por lote, usada no treino/risco
input int InpSlippageTicks=1; // hipotese do simulador interno, por ordem a mercado
input double InpPassoPreco=5.0; // grade economica WIN; serie ajustada XP anuncia tick de 1

input group "Janelas e algoritmo genetico"
input int InpTreinoDias=60;
input int InpValidacaoDias=20;
input int InpExecucaoDias=5;
input double InpCapitalTreino=20000;
input int InpPopulacao=60;
input int InpGeracoes=40;
input int InpSementes=3; // 11, 22, 33
input int InpPaciencia=10;
input int InpMinTradesTreino=30;
input int InpMinTradesValidacao=10;
input double InpMaxDDTreino=10;
input double InpMaxDDValidacao=5;
input double InpPesoDD=2.0;

struct Genes { int n,L,U,k,m; double score; };
struct Resultado { double lucro,dd,fitness; int trades,wins; };
int hRSI[15],hEMA=INVALID_HANDLE,hATR=INVALID_HANDLE;
MqlRates rates[];
double ema[],atr[],rsis[][15];
int minutes[],dates[],starts[];
double tickSize,pointValue,volMin,volStep,volMax;
Genes chosen;
bool eligible=false,optimizedOnce=false,blocked=false,historyOK=false;
datetime lastBar=0,currentDayStart=0;
int currentDay=0,sessionNo=-1,lastCycle=-100000,entries=0,cycles=0;
double dayEquity=0,dayRealized=0,initialBalance=0;
long blockedSignals=0,buySignals=0,sellSignals=0,orderErrors=0;
int cycleFile=INVALID_HANDLE,dailyFile=INVALID_HANDLE;
string prefix;
ulong countedOrders[];

int DateKey(datetime t) { MqlDateTime d; TimeToStruct(t+InpAjusteHorarioMin*60,d); return d.year*10000+d.mon*100+d.day; }
int Minute(datetime t) { MqlDateTime d;TimeToStruct(t+InpAjusteHorarioMin*60,d);return d.hour*60+d.min; }
datetime DayStart(datetime t) { MqlDateTime d;TimeToStruct(t+InpAjusteHorarioMin*60,d);d.hour=0;d.min=0;d.sec=0;return StructToTime(d)-InpAjusteHorarioMin*60; }
double UpTick(double x) { return MathCeil(x/tickSize-1e-9)*tickSize; }
double Price(double x) { return NormalizeDouble(MathRound(x/tickSize)*tickSize,(int)SymbolInfoInteger(_Symbol,SYMBOL_DIGITS)); }
double Volume(double x) { if(x<volMin-1e-8) return 0;return NormalizeDouble(MathFloor((MathMin(x,volMax)+1e-9)/volStep)*volStep,8); }
bool HasPosition() { for(int i=PositionsTotal()-1;i>=0;i--) if(PositionGetTicket(i)>0 && PositionGetString(POSITION_SYMBOL)==_Symbol) return true;return false; }
bool HasOrder() { for(int i=OrdersTotal()-1;i>=0;i--) if(OrderGetTicket(i)>0 && OrderGetString(ORDER_SYMBOL)==_Symbol) return true;return false; }
double Floating() {double v=0;for(int i=PositionsTotal()-1;i>=0;i--) if(PositionGetTicket(i)>0 && PositionGetString(POSITION_SYMBOL)==_Symbol && (ulong)PositionGetInteger(POSITION_MAGIC)==InpMagic) v+=PositionGetDouble(POSITION_PROFIT)+PositionGetDouble(POSITION_SWAP);return v;}
ENUM_ORDER_TYPE_FILLING Filling() {long f=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);if((f&SYMBOL_FILLING_FOK)!=0)return ORDER_FILLING_FOK;if((f&SYMBOL_FILLING_IOC)!=0)return ORDER_FILLING_IOC;return ORDER_FILLING_RETURN;}
bool Send(MqlTradeRequest &q) {MqlTradeResult a={};bool ok=OrderSend(q,a);if(!ok || (a.retcode!=TRADE_RETCODE_DONE && a.retcode!=TRADE_RETCODE_DONE_PARTIAL && a.retcode!=TRADE_RETCODE_PLACED)){orderErrors++;Print("ORDEM_FALHOU ",a.retcode," ",a.comment);return false;}return true;}
void CloseOwn(string reason) {
 for(int i=PositionsTotal()-1;i>=0;i--){ulong id=PositionGetTicket(i);if(id==0 || PositionGetString(POSITION_SYMBOL)!=_Symbol || (ulong)PositionGetInteger(POSITION_MAGIC)!=InpMagic)continue;
  MqlTick t;if(!SymbolInfoTick(_Symbol,t))continue;MqlTradeRequest q={};q.action=TRADE_ACTION_DEAL;q.position=id;q.symbol=_Symbol;q.magic=InpMagic;q.volume=PositionGetDouble(POSITION_VOLUME);
  q.type=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY?ORDER_TYPE_SELL:ORDER_TYPE_BUY;q.price=q.type==ORDER_TYPE_BUY?t.ask:t.bid;q.type_filling=Filling();q.deviation=InpDesvioPontos;q.comment=reason;Send(q);
 }
}

// Reconstroi entradas e P&L para sobreviver a reinicializacao no meio do dia.
bool DailyHistory() {
 if(!HistorySelect(currentDayStart,TimeCurrent()))return false;
 dayRealized=0;entries=0;ArrayResize(countedOrders,0);
 for(int i=0;i<HistoryDealsTotal();i++){
  ulong id=HistoryDealGetTicket(i);if(HistoryDealGetString(id,DEAL_SYMBOL)!=_Symbol || (ulong)HistoryDealGetInteger(id,DEAL_MAGIC)!=InpMagic)continue;
  dayRealized+=HistoryDealGetDouble(id,DEAL_PROFIT)+HistoryDealGetDouble(id,DEAL_COMMISSION)+HistoryDealGetDouble(id,DEAL_SWAP)+HistoryDealGetDouble(id,DEAL_FEE);
  if(HistoryDealGetInteger(id,DEAL_ENTRY)==DEAL_ENTRY_IN){ulong ord=(ulong)HistoryDealGetInteger(id,DEAL_ORDER);bool exists=false;for(int j=0;j<ArraySize(countedOrders);j++)if(countedOrders[j]==ord)exists=true;if(!exists){int n=ArraySize(countedOrders);ArrayResize(countedOrders,n+1);countedOrders[n]=ord;entries++;}}
 }
 return true;
}
void NewDay(datetime now) {
 int day=DateKey(now);if(day==currentDay)return;
 if(currentDay!=0 && dailyFile!=INVALID_HANDLE){FileWrite(dailyFile,currentDay,dayEquity,AccountInfoDouble(ACCOUNT_EQUITY),dayRealized,entries,(int)blocked);FileFlush(dailyFile);}
 currentDay=day;currentDayStart=DayStart(now);sessionNo++;blocked=false;
 historyOK=DailyHistory();dayEquity=AccountInfoDouble(ACCOUNT_EQUITY)-dayRealized-Floating();
 if(dayEquity<=0)dayEquity=AccountInfoDouble(ACCOUNT_BALANCE);
}

int OnInit() {
 if(InpSomenteTester && !MQLInfoInteger(MQL_TESTER)){Print("Este EA esta configurado exclusivamente para o Strategy Tester.");return INIT_FAILED;}
 if(_Period!=PERIOD_M5 || InpRSIPeriodo<7 || InpRSIPeriodo>21 || InpRSIInferior<=0 || InpRSIInferior>=50 || InpRSISuperior<=50 || InpRSISuperior>=100 || InpStopATR<=0 || InpAlvoStop<=0 || InpMagic==0 || InpMaxLotes<=0 || InpLoteFixo<0 || InpRiscoPct<=0 || InpRiscoPct>10 || InpPerdaDiaPct<=0 || InpGanhoDiaPct<=0 || InpMaxEntradasDia<1 || InpInicioMin<0 || InpInicioMin>=InpFimEntradasMin || InpFimEntradasMin>=InpZeragemMin || InpZeragemMin>=1440 || InpPopulacao<6 || InpGeracoes<1 || InpSementes<1 || InpSementes>3 || InpTreinoDias<2 || InpValidacaoDias<1 || InpExecucaoDias<1 || InpPaciencia<1 || InpCapitalTreino<=0 || InpCustoRoundTrip<0 || InpSlippageTicks<0 || InpMinTradesTreino<1 || InpMinTradesValidacao<1 || InpMaxDDTreino<=0 || InpMaxDDValidacao<=0) return INIT_PARAMETERS_INCORRECT;
 double brokerTick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
 tickSize=MathMax(brokerTick,InpPassoPreco);volMin=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN);volStep=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP);volMax=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);
 if(tickSize<=0 || volMin<=0 || volStep<=0)return INIT_FAILED;
 pointValue=brokerTick>0?SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_VALUE)/brokerTick:0;
 if(pointValue<=0){MqlTick t;double profit=0;if(SymbolInfoTick(_Symbol,t) && OrderCalcProfit(ORDER_TYPE_BUY,_Symbol,volMin,t.ask,t.ask+tickSize,profit))pointValue=profit/(tickSize*volMin);}
 if(pointValue<=0)return INIT_FAILED;
 for(int j=0;j<15;j++){hRSI[j]=iRSI(_Symbol,PERIOD_M5,j+7,PRICE_CLOSE);if(hRSI[j]==INVALID_HANDLE)return INIT_FAILED;}
 hEMA=iMA(_Symbol,PERIOD_M5,50,0,MODE_EMA,PRICE_CLOSE);hATR=iATR(_Symbol,PERIOD_M5,14);if(hEMA==INVALID_HANDLE || hATR==INVALID_HANDLE)return INIT_FAILED;
 chosen.n=InpRSIPeriodo;chosen.L=(int)InpRSIInferior;chosen.U=(int)InpRSISuperior;chosen.k=(int)MathRound(InpStopATR*4);chosen.m=(int)MathRound(InpAlvoStop*4);eligible=InpModo==PADRAO_FIXO;
 initialBalance=AccountInfoDouble(ACCOUNT_BALANCE);prefix="TF_"+InpIdentificador;
 if(InpExportar){int f=FileOpen(prefix+"_vizinhos.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');if(f!=INVALID_HANDLE){FileWrite(f,"ciclo","gene","passo","fitness_treino");FileClose(f);}}
 if(InpExportar){cycleFile=FileOpen(prefix+"_ciclos.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');dailyFile=FileOpen(prefix+"_diario.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');
  if(cycleFile!=INVALID_HANDLE)FileWrite(cycleFile,"execucao","treino_inicio","treino_fim","validacao_inicio","validacao_fim","elegivel","n","L","U","k","m","fitness_treino","fitness_validacao","trades_validacao","lucro_validacao","dd_validacao","avaliacoes");
  if(dailyFile!=INVALID_HANDLE)FileWrite(dailyFile,"dia","patrimonio_inicio","patrimonio_fim","resultado_realizado","entradas","trava");}
 PrintFormat("CONFIG modo=%d filtroEMA=%d symbol=%s ponto=%.4f tick=%.2f volumeMin=%.2f capital=%.2f",InpModo,(int)InpFiltroEMA,_Symbol,pointValue,tickSize,volMin,initialBalance);
 return INIT_SUCCEEDED;
}

// Apenas barras fechadas. Arrays cronologicos; nenhuma barra futura e usada.
bool LoadHistory() {
 int neededDays=InpTreinoDias+InpValidacaoDias;
 datetime until=iTime(_Symbol,PERIOD_M5,0)-1;
 int total=CopyRates(_Symbol,PERIOD_M5,until-(neededDays*3+30)*86400,until,rates);
 if(total<500)return false;
 int shift=iBarShift(_Symbol,PERIOD_M5,rates[total-1].time,true);if(shift<1)return false;
 if(CopyBuffer(hEMA,0,shift,total,ema)!=total || CopyBuffer(hATR,0,shift,total,atr)!=total)return false;
 ArrayResize(rsis,total);double tmp[];
 for(int j=0;j<15;j++){if(CopyBuffer(hRSI[j],0,shift,total,tmp)!=total)return false;for(int i=0;i<total;i++)rsis[i][j]=tmp[i];}
 ArrayResize(minutes,total);ArrayResize(dates,total);ArrayResize(starts,0);
 int prev=0;
 for(int i=0;i<total;i++){minutes[i]=Minute(rates[i].time);dates[i]=DateKey(rates[i].time);if(dates[i]!=prev){int n=ArraySize(starts);ArrayResize(starts,n+1);starts[n]=i;prev=dates[i];}}
 // Excluir o dia corrente (eventual barra anterior a 10h) da selecao.
 int nd=ArraySize(starts);if(nd>0 && dates[starts[nd-1]]==currentDay)ArrayResize(starts,nd-1);
 nd=ArraySize(starts);
 return nd>=neededDays && starts[nd-neededDays]>=250;
}

// Simulacao OHLC conservadora para fitness. Execucao externa usa o tester nativo.
Resultado Evaluate(Genes &g,int begin,int end,int minTrades,double maxDD,bool positive) {
 Resultado z;z.lucro=0;z.dd=0;z.fitness=-1e9;z.trades=0;z.wins=0;
 double equity=InpCapitalTreino,peak=equity,dayStartEquity=equity,entry=0,sl=0,tp=0,qty=0;
 int side=0,day=0,dayEntries=0;bool stopDay=false;
 double slip=InpSlippageTicks*tickSize;
 for(int i=begin;i<end;i++){
  if(dates[i]!=day){day=dates[i];dayEntries=0;stopDay=false;dayStartEquity=equity;}
  // Sinal usa t-1 e t-2, entrada na abertura t.
  if(side==0 && !stopDay && dayEntries<InpMaxEntradasDia && minutes[i]>=InpInicioMin && minutes[i]<InpFimEntradasMin && i>=2){
   double r1=rsis[i-1][g.n-7],r2=rsis[i-2][g.n-7];int signal=0;
   if(r2<=g.L && r1>g.L && (!InpFiltroEMA || rates[i-1].close>ema[i-1]))signal=1;
   if(r2>=g.U && r1<g.U && (!InpFiltroEMA || rates[i-1].close<ema[i-1]))signal=-1;
   double dist=UpTick(g.k*0.25*atr[i-1]);
   if(signal!=0 && dist>0 && atr[i-1]!=EMPTY_VALUE){
    double risk=dist*pointValue+InpCustoRoundTrip+2*slip*pointValue;
    qty=Volume(MathMin(InpMaxLotes,equity*InpRiscoPct/100/risk));if(InpLoteFixo>0)qty=Volume(MathMin(qty,InpLoteFixo));
    if(qty>=volMin){side=signal;double spread=rates[i].spread*_Point;entry=rates[i].open+(side>0?spread:0)+side*slip;sl=entry-side*dist;tp=entry+side*UpTick(dist*g.m*0.25);dayEntries++;}
   }
  }
  if(side!=0){
   double exit=0;bool leave=false;double spread=rates[i].spread*_Point;
   // Candle price is bid; buys close bid, sells close ask.
   double o=rates[i].open+(side<0?spread:0),hi=rates[i].high+(side<0?spread:0),lo=rates[i].low+(side<0?spread:0),c=rates[i].close+(side<0?spread:0);
   if(minutes[i]>=InpZeragemMin){exit=o-side*slip;leave=true;}
   else if((side>0 && lo<=sl)||(side<0 && hi>=sl)){exit=(side>0?MathMin(o,sl):MathMax(o,sl))-side*slip;leave=true;}
   else if((side>0 && hi>=tp+tickSize)||(side<0 && lo<=tp-tickSize)){exit=tp;leave=true;}
   double marked=equity+side*(c-entry)*pointValue*qty-InpCustoRoundTrip*qty;
   if(!leave && (marked-dayStartEquity<=-dayStartEquity*InpPerdaDiaPct/100 || marked-dayStartEquity>=dayStartEquity*InpGanhoDiaPct/100)){exit=c-side*slip;leave=true;stopDay=true;}
   if(!leave && (i==end-1 || dates[i+1]!=day)){exit=c-side*slip;leave=true;}
   if(leave){double pnl=side*(exit-entry)*pointValue*qty-InpCustoRoundTrip*qty;equity+=pnl;z.trades++;if(pnl>0)z.wins++;side=0;marked=equity;}
   peak=MathMax(peak,marked);if(peak>0)z.dd=MathMax(z.dd,(peak-marked)/peak*100);
  }
  if(equity-dayStartEquity<=-dayStartEquity*InpPerdaDiaPct/100 || equity-dayStartEquity>=dayStartEquity*InpGanhoDiaPct/100)stopDay=true;
  peak=MathMax(peak,equity);if(peak>0)z.dd=MathMax(z.dd,(peak-equity)/peak*100);
  if(equity<=0 || z.dd>maxDD){z.lucro=equity-InpCapitalTreino;return z;}
 }
 z.lucro=equity-InpCapitalTreino;
 if(z.trades>=minTrades && z.dd<=maxDD && (!positive || z.lucro>0))z.fitness=100*z.lucro/InpCapitalTreino-InpPesoDD*z.dd;
 return z;
}
int RandomInt(int lo,int hi){return lo+(int)(MathRand()%(hi-lo+1));}
double Random01(){return (double)MathRand()/32768.0;}
void RandomGenes(Genes &g){g.n=RandomInt(7,21);g.L=RandomInt(20,40);g.U=RandomInt(60,80);g.k=RandomInt(4,12);g.m=RandomInt(4,12);g.score=-1e9;}
bool Same(Genes &a,Genes &b){return a.n==b.n && a.L==b.L && a.U==b.U && a.k==b.k && a.m==b.m;}
void Sort(Genes &p[]){for(int i=0;i<ArraySize(p)-1;i++)for(int j=i+1;j<ArraySize(p);j++)if(p[j].score>p[i].score){Genes t=p[i];p[i]=p[j];p[j]=t;}}
int Tournament(Genes &p[]){int a=RandomInt(0,ArraySize(p)-1);for(int j=0;j<2;j++){int b=RandomInt(0,ArraySize(p)-1);if(p[b].score>p[a].score)a=b;}return a;}
void Child(Genes &a,Genes &b,Genes &c){c=a;if(Random01()<0.8){if(Random01()<0.5)c.n=b.n;if(Random01()<0.5)c.L=b.L;if(Random01()<0.5)c.U=b.U;if(Random01()<0.5)c.k=b.k;if(Random01()<0.5)c.m=b.m;}if(Random01()<0.2){Genes v;RandomGenes(v);if(Random01()<0.2)c.n=v.n;if(Random01()<0.2)c.L=v.L;if(Random01()<0.2)c.U=v.U;if(Random01()<0.2)c.k=v.k;if(Random01()<0.2)c.m=v.m;}c.score=-1e9;}
void AddBest(Genes &pool[],Genes &g){for(int i=0;i<ArraySize(pool);i++)if(Same(pool[i],g))return;int n=ArraySize(pool);ArrayResize(pool,n+1);pool[n]=g;}

bool Optimize() {
 if(!LoadHistory())return false;
 int nd=ArraySize(starts),tr=starts[nd-InpTreinoDias-InpValidacaoDias],va=starts[nd-InpValidacaoDias];
 int end=ArraySize(rates);for(int i=starts[nd-1];i<end;i++)if(dates[i]==currentDay){end=i;break;}
 Genes candidates[];int evaluations=0;
 for(int seed=1;seed<=InpSementes;seed++){
  MathSrand(seed*11);Genes pop[],next[],hall[];ArrayResize(pop,InpPopulacao);ArrayResize(next,InpPopulacao);
  for(int j=0;j<InpPopulacao;j++){RandomGenes(pop[j]);if(j==0){pop[j].n=InpRSIPeriodo;pop[j].L=(int)InpRSIInferior;pop[j].U=(int)InpRSISuperior;pop[j].k=(int)MathRound(InpStopATR*4);pop[j].m=(int)MathRound(InpAlvoStop*4);}Resultado z=Evaluate(pop[j],tr,va,InpMinTradesTreino,InpMaxDDTreino,false);pop[j].score=z.fitness;evaluations++;AddBest(hall,pop[j]);}
  Sort(pop);Sort(hall);if(ArraySize(hall)>5)ArrayResize(hall,5);int stale=0;double best=pop[0].score;
  for(int gen=0;gen<InpGeracoes && stale<InpPaciencia && !IsStopped();gen++){
   next[0]=pop[0];next[1]=pop[1];
   for(int j=2;j<InpPopulacao;j++){int a=Tournament(pop),b=Tournament(pop);Child(pop[a],pop[b],next[j]);Resultado z=Evaluate(next[j],tr,va,InpMinTradesTreino,InpMaxDDTreino,false);next[j].score=z.fitness;evaluations++;AddBest(hall,next[j]);}
   for(int j=0;j<InpPopulacao;j++)pop[j]=next[j];Sort(pop);Sort(hall);if(ArraySize(hall)>5)ArrayResize(hall,5);
   if(pop[0].score>best+1e-9){best=pop[0].score;stale=0;}else stale++;
  }
  for(int j=0;j<ArraySize(hall);j++)if(hall[j].score>-1e8)AddBest(candidates,hall[j]);
 }
 eligible=false;Resultado bestVal;bestVal.fitness=-1e9;bestVal.dd=1e9;bestVal.trades=0;bestVal.lucro=0;
 for(int j=0;j<ArraySize(candidates);j++){
  Resultado z=Evaluate(candidates[j],va,end,InpMinTradesValidacao,InpMaxDDValidacao,true);
  if(z.fitness<=-1e8)continue;
  if(!eligible || z.fitness>bestVal.fitness+1e-9 || (MathAbs(z.fitness-bestVal.fitness)<1e-9 && (z.dd<bestVal.dd || (z.dd==bestVal.dd && z.trades<bestVal.trades)))){chosen=candidates[j];bestVal=z;eligible=true;}
 }
 cycles++;optimizedOnce=true;lastCycle=sessionNo;
 if(eligible && InpExportar){
  int f=FileOpen(prefix+"_vizinhos.csv",FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');
  if(f!=INVALID_HANDLE){if(FileSize(f)==0)FileWrite(f,"ciclo","gene","passo","fitness_treino");FileSeek(f,0,SEEK_END);
   for(int gene=0;gene<5;gene++)for(int step=-1;step<=1;step+=2){Genes v=chosen;
    if(gene==0)v.n+=step;if(gene==1)v.L+=step;if(gene==2)v.U+=step;if(gene==3)v.k+=step;if(gene==4)v.m+=step;
    if(v.n<7||v.n>21||v.L<20||v.L>40||v.U<60||v.U>80||v.k<4||v.k>12||v.m<4||v.m>12)continue;
    Resultado z=Evaluate(v,tr,va,InpMinTradesTreino,InpMaxDDTreino,false);FileWrite(f,cycles,gene,step,z.fitness);
   }FileClose(f);
  }
 }
 PrintFormat("CICLO %d %s elegivel=%d avaliacoes=%d candidatos=%d n=%d L=%d U=%d k=%.2f m=%.2f val=%.2f",cycles,TimeToString(TimeCurrent(),TIME_DATE),eligible,evaluations,ArraySize(candidates),chosen.n,chosen.L,chosen.U,chosen.k*0.25,chosen.m*0.25,bestVal.fitness);
 if(cycleFile!=INVALID_HANDLE){FileWrite(cycleFile,TimeToString(TimeCurrent(),TIME_DATE),TimeToString(rates[tr].time,TIME_DATE),TimeToString(rates[va-1].time,TIME_DATE),TimeToString(rates[va].time,TIME_DATE),TimeToString(rates[end-1].time,TIME_DATE),(int)eligible,eligible?chosen.n:0,eligible?chosen.L:0,eligible?chosen.U:0,eligible?chosen.k*0.25:0,eligible?chosen.m*0.25:0,eligible?chosen.score:0,eligible?bestVal.fitness:0,bestVal.trades,bestVal.lucro,bestVal.dd,evaluations);FileFlush(cycleFile);}
 return true;
}

void Enter(int side,double atrValue) {
 MqlTick t;if(!SymbolInfoTick(_Symbol,t) || t.ask<=0 || t.bid<=0 || t.ask<t.bid)return;
 double stop=UpTick((InpModo==PADRAO_FIXO?InpStopATR:chosen.k*0.25)*atrValue);
 if(stop<=0)return;double target=UpTick(stop*(InpModo==PADRAO_FIXO?InpAlvoStop:chosen.m*0.25));
 double price=side>0?t.ask:t.bid,sl=Price(price-side*stop),tp=Price(price+side*target);
 double minDist=MathMax(tickSize,SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL)*_Point);
 if((side>0 && (sl>t.bid-minDist || tp<t.bid+minDist)) || (side<0 && (sl<t.ask+minDist || tp>t.ask-minDist))){blockedSignals++;return;}
 double risk=0;if(!OrderCalcProfit(side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,_Symbol,volMin,price,sl,risk))return;
 risk=MathAbs(risk)/volMin+InpCustoRoundTrip+2*InpSlippageTicks*tickSize*pointValue;
 double qty=Volume(MathMin(InpMaxLotes,AccountInfoDouble(ACCOUNT_EQUITY)*InpRiscoPct/100/risk));if(InpLoteFixo>0)qty=Volume(MathMin(qty,InpLoteFixo));
 double margin=0;while(qty>=volMin){if(OrderCalcMargin(side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,_Symbol,qty,price,margin) && margin<=AccountInfoDouble(ACCOUNT_MARGIN_FREE))break;qty=Volume(qty-volStep);}
 if(qty<volMin){blockedSignals++;return;}
 MqlTradeRequest q={};MqlTradeCheckResult check={};q.action=TRADE_ACTION_DEAL;q.symbol=_Symbol;q.magic=InpMagic;q.volume=qty;q.type=side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;q.price=price;q.sl=sl;q.tp=tp;q.deviation=InpDesvioPontos;q.type_filling=Filling();q.comment="RSI_GA";
 if(!OrderCheck(q,check)){blockedSignals++;Print("CHECK_FALHOU ",check.comment);return;}
 Send(q);historyOK=DailyHistory();
}
void OnTick() {
 datetime now=TimeCurrent();NewDay(now);
 // Nao deixar posicoes herdadas do dia anterior; retentar fechamentos em ticks futuros.
 for(int i=PositionsTotal()-1;i>=0;i--)if(PositionGetTicket(i)>0 && PositionGetString(POSITION_SYMBOL)==_Symbol && (ulong)PositionGetInteger(POSITION_MAGIC)==InpMagic && DateKey((datetime)PositionGetInteger(POSITION_TIME))!=currentDay){CloseOwn("Carry_involuntario");return;}
 int m=Minute(now);
 if(m>=InpZeragemMin){CloseOwn("Zeragem_horario");return;}
 if(!historyOK){historyOK=DailyHistory();if(!historyOK)return;}
 double today=dayRealized+Floating();
 if(today<=-dayEquity*InpPerdaDiaPct/100 || today>=dayEquity*InpGanhoDiaPct/100)blocked=true;
 if(blocked){CloseOwn("Trava_diaria");return;}
 datetime bar=iTime(_Symbol,PERIOD_M5,0);if(bar==0 || bar==lastBar)return;
 lastBar=bar;
 if(now<InpInicioExecucao || m<InpInicioMin || m>=InpFimEntradasMin)return;
 if(InpModo!=PADRAO_FIXO && (!optimizedOnce || (InpModo==GENETICO_ADAPTATIVO && sessionNo-lastCycle>=InpExecucaoDias))){
  if(HasPosition() || HasOrder())return;
  if(!Optimize()){eligible=false;Print("Historico/indicadores insuficientes para ciclo em ",TimeToString(now));return;}
 }
 if(!eligible || HasPosition() || HasOrder() || entries>=InpMaxEntradasDia)return;
 int n=InpModo==PADRAO_FIXO?InpRSIPeriodo:chosen.n;double low=InpModo==PADRAO_FIXO?InpRSIInferior:chosen.L,high=InpModo==PADRAO_FIXO?InpRSISuperior:chosen.U;
 double r[2],ma[1],av[1];
 // O tester calcula indicadores sob demanda: solicitar buffers ANTES de BarsCalculated.
 if(CopyBuffer(hRSI[n-7],0,1,2,r)!=2 || CopyBuffer(hEMA,0,1,1,ma)!=1 || CopyBuffer(hATR,0,1,1,av)!=1 || BarsCalculated(hEMA)<250 || av[0]<=0 || av[0]==EMPTY_VALUE)return;
 double c=iClose(_Symbol,PERIOD_M5,1);
 if(r[0]<=low && r[1]>low && (!InpFiltroEMA || c>ma[0])){buySignals++;Enter(1,av[0]);}
 else if(r[0]>=high && r[1]<high && (!InpFiltroEMA || c<ma[0])){sellSignals++;Enter(-1,av[0]);}
}
void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,const MqlTradeResult &result) {if(trans.type==TRADE_TRANSACTION_DEAL_ADD)historyOK=DailyHistory();}
double OnTester() {
 if(InpExportar && HistorySelect(0,TimeCurrent())){
  int f=FileOpen(prefix+"_negocios.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');
  if(f!=INVALID_HANDLE){FileWrite(f,"ticket","ordem","posicao","hora","entrada","tipo","volume","preco","lucro","comissao","taxa","swap","motivo","sl","tp");
   for(int i=0;i<HistoryDealsTotal();i++){ulong d=HistoryDealGetTicket(i);if(HistoryDealGetString(d,DEAL_SYMBOL)!=_Symbol || (ulong)HistoryDealGetInteger(d,DEAL_MAGIC)!=InpMagic)continue;
    ulong o=(ulong)HistoryDealGetInteger(d,DEAL_ORDER);
    FileWrite(f,d,o,HistoryDealGetInteger(d,DEAL_POSITION_ID),TimeToString((datetime)HistoryDealGetInteger(d,DEAL_TIME),TIME_DATE|TIME_SECONDS),HistoryDealGetInteger(d,DEAL_ENTRY),HistoryDealGetInteger(d,DEAL_TYPE),HistoryDealGetDouble(d,DEAL_VOLUME),HistoryDealGetDouble(d,DEAL_PRICE),HistoryDealGetDouble(d,DEAL_PROFIT),HistoryDealGetDouble(d,DEAL_COMMISSION),HistoryDealGetDouble(d,DEAL_FEE),HistoryDealGetDouble(d,DEAL_SWAP),HistoryDealGetInteger(d,DEAL_REASON),HistoryOrderGetDouble(o,ORDER_SL),HistoryOrderGetDouble(o,ORDER_TP));
   }FileClose(f);
  }
  MqlRates audit[];int n=CopyRates(_Symbol,PERIOD_M5,InpInicioExecucao-270*86400,TimeCurrent(),audit);
  f=FileOpen(prefix+"_barras.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');
  if(f!=INVALID_HANDLE){FileWrite(f,"hora","abertura","maxima","minima","fechamento","volume_ticks","volume_real","spread");for(int i=0;i<n;i++)FileWrite(f,TimeToString(audit[i].time,TIME_DATE|TIME_MINUTES),audit[i].open,audit[i].high,audit[i].low,audit[i].close,audit[i].tick_volume,audit[i].real_volume,audit[i].spread);FileClose(f);}
 }
 double profit=TesterStatistics(STAT_PROFIT),dd=TesterStatistics(STAT_EQUITY_DDREL_PERCENT),trades=TesterStatistics(STAT_TRADES),wins=TesterStatistics(STAT_PROFIT_TRADES);
 double fit=100*profit/TesterStatistics(STAT_INITIAL_DEPOSIT)-InpPesoDD*dd;
 PrintFormat("RESULTADO lucro=%.2f PF=%.4f DD=%.4f trades=%.0f acerto=%.2f ciclos=%d erros=%d",profit,TesterStatistics(STAT_PROFIT_FACTOR),dd,trades,trades>0?100*wins/trades:0,cycles,orderErrors);
 PrintFormat("SINAIS compras=%d vendas=%d bloqueados=%d",buySignals,sellSignals,blockedSignals);
 if(InpExportar){int f=FileOpen(prefix+"_resumo.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';');if(f!=INVALID_HANDLE){FileWrite(f,"modo","lucro_tester","fator_lucro","drawdown_pct","trades","acerto_pct","compras","vendas","ciclos","sinais_bloqueados","erros_ordem","fitness");FileWrite(f,(int)InpModo,profit,TesterStatistics(STAT_PROFIT_FACTOR),dd,trades,trades>0?100*wins/trades:0,TesterStatistics(STAT_LONG_TRADES),TesterStatistics(STAT_SHORT_TRADES),cycles,blockedSignals,orderErrors,fit);FileClose(f);}}
 return trades>0?fit:-1e9;
}
void OnDeinit(const int reason) {
 if(dailyFile!=INVALID_HANDLE){FileWrite(dailyFile,currentDay,dayEquity,AccountInfoDouble(ACCOUNT_EQUITY),dayRealized,entries,(int)blocked);FileClose(dailyFile);}
 if(cycleFile!=INVALID_HANDLE)FileClose(cycleFile);
 for(int j=0;j<15;j++)if(hRSI[j]!=INVALID_HANDLE)IndicatorRelease(hRSI[j]);if(hEMA!=INVALID_HANDLE)IndicatorRelease(hEMA);if(hATR!=INVALID_HANDLE)IndicatorRelease(hATR);
}
