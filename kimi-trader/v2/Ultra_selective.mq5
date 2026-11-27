//+------------------------------------------------------------------+
//|                              XAUUSD_UltraSelective_75WR.mq5      |
//|  Goal: 75% Win Rate via Extreme Selectivity                      |
//+------------------------------------------------------------------+
#property copyright "Ultra-Selective Gold Scalper"
#property version   "2.00"
#property strict

//--- INPUTS
input group "=== Timeframe Filters ==="
input int    InpFastEMA      = 9;
input int    InpMediumEMA    = 21;
input int    InpSlowEMA      = 200;
input int    InpH1EMA        = 50;      // H1 trend proxy on M5 chart
input int    InpDailyEMA     = 20;      // Daily trend filter

input group "=== RSI ==="
input int    InpRSIPeriod    = 14;
input int    InpRSILongMin   = 55;
input int    InpRSILongMax   = 70;
input int    InpRSIShortMin  = 30;
input int    InpRSIShortMax  = 45;

input group "=== MACD ==="
input int    InpMACDFast     = 8;
input int    InpMACDSlow     = 17;
input int    InpMACDSignal   = 9;

input group "=== ADX & Volume ==="
input int    InpADXPeriod    = 14;
input double InpADXMin       = 25.0;
input int    InpVolPeriod    = 20;
input double InpVolMult      = 1.0;

input group "=== Risk Management ==="
input double InpRiskPercent  = 2.0;
input double InpSL_ATR       = 1.0;     // Tight stop
input double InpTP_ATR       = 1.2;     // Modest target (1:1.2)
input double InpBE_ATR       = 0.8;     // Breakeven trigger
input int    InpATRPeriod    = 14;
input int    InpMaxBars      = 8;       // Time stop
input double InpSpreadMax    = 40;

//+------------------------------------------------------------------+
//|                                                                  |
//+------------------------------------------------------------------+
input group "=== Session Filter (GMT) ==="
input int    InpStartHour    = 14;      // 14:00 = skip first NY hour
input int    InpEndHour      = 17;      // 17:00 = end of overlap

//--- Handles
int hFast, hMedium, hSlow, hH1, hDaily, hRSI, hMACD, hATR, hADX, hVol;
double bufFast[], bufMed[], bufSlow[], bufH1[], bufDaily[], bufRSI[];
double bufMACDMain[], bufMACDSig[], bufMACDHist[], bufATR[], bufADX[];
double bufVol[], bufVolMA[];

//+------------------------------------------------------------------+
int OnInit()
  {
   hFast    = iMA(_Symbol, PERIOD_M5, InpFastEMA,    0, MODE_EMA, PRICE_CLOSE);
   hMedium  = iMA(_Symbol, PERIOD_M5, InpMediumEMA,  0, MODE_EMA, PRICE_CLOSE);
   hSlow    = iMA(_Symbol, PERIOD_M5, InpSlowEMA,    0, MODE_EMA, PRICE_CLOSE);
   hH1      = iMA(_Symbol, PERIOD_M5, InpH1EMA,      0, MODE_EMA, PRICE_CLOSE);
   hDaily   = iMA(_Symbol, PERIOD_D1, InpDailyEMA,    0, MODE_EMA, PRICE_CLOSE);
   hRSI     = iRSI(_Symbol, PERIOD_M5, InpRSIPeriod, PRICE_CLOSE);
   hMACD    = iMACD(_Symbol, PERIOD_M5, InpMACDFast, InpMACDSlow, InpMACDSignal, PRICE_CLOSE);
   hATR     = iATR(_Symbol, PERIOD_M5, InpATRPeriod);
   hADX     = iADX(_Symbol, PERIOD_M5, InpADXPeriod);
   hVol     = iVolumes(_Symbol, PERIOD_M5, VOLUME_TICK);

   if(hFast<0 || hMedium<0 || hSlow<0 || hH1<0 || hDaily<0 ||
      hRSI<0 || hMACD<0 || hATR<0 || hADX<0 || hVol<0)
     {
      Print("Indicator init failed: ", GetLastError());
      return INIT_FAILED;
     }

   ArraySetAsSeries(bufFast, true);
   ArraySetAsSeries(bufMed, true);
   ArraySetAsSeries(bufSlow, true);
   ArraySetAsSeries(bufH1, true);
   ArraySetAsSeries(bufDaily, true);
   ArraySetAsSeries(bufRSI, true);
   ArraySetAsSeries(bufMACDMain, true);
   ArraySetAsSeries(bufMACDSig, true);
   ArraySetAsSeries(bufMACDHist, true);
   ArraySetAsSeries(bufATR, true);
   ArraySetAsSeries(bufADX, true);
   ArraySetAsSeries(bufVol, true);

   Print("=== Ultra-Selective XAUUSD M5 Initialized ===");
   Print("Target: 75% Win Rate via Multi-Timeframe + ADX + Volume + Pullback");
   return INIT_SUCCEEDED;
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   IndicatorRelease(hFast);
   IndicatorRelease(hMedium);
   IndicatorRelease(hSlow);
   IndicatorRelease(hH1);
   IndicatorRelease(hDaily);
   IndicatorRelease(hRSI);
   IndicatorRelease(hMACD);
   IndicatorRelease(hATR);
   IndicatorRelease(hADX);
   IndicatorRelease(hVol);
  }

//+------------------------------------------------------------------+
void OnTick()
  {
//--- Session filter (GMT hours on broker server)
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(dt.hour < InpStartHour || dt.hour >= InpEndHour)
      return;

//--- Spread filter
   if(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpSpreadMax)
      return;

//--- Copy buffers
   if(CopyBuffer(hFast, 0, 0, 4, bufFast) < 4)
      return;
   if(CopyBuffer(hMedium, 0, 0, 4, bufMed) < 4)
      return;
   if(CopyBuffer(hSlow, 0, 0, 2, bufSlow) < 2)
      return;
   if(CopyBuffer(hH1, 0, 0, 2, bufH1) < 2)
      return;
   if(CopyBuffer(hDaily, 0, 0, 2, bufDaily) < 2)
      return;
   if(CopyBuffer(hRSI, 0, 0, 3, bufRSI) < 3)
      return;
   if(CopyBuffer(hMACD, 0, 0, 3, bufMACDMain) < 3)
      return;
   if(CopyBuffer(hMACD, 1, 0, 3, bufMACDSig) < 3)
      return;
   if(CopyBuffer(hMACD, 2, 0, 3, bufMACDHist) < 3)
      return;
   if(CopyBuffer(hATR, 0, 0, 2, bufATR) < 2)
      return;
   if(CopyBuffer(hADX, 0, 0, 2, bufADX) < 2)
      return;
   if(CopyBuffer(hVol, 0, 0, 22, bufVol) < 22)
      return;

   double close = iClose(_Symbol, PERIOD_M5, 0);
   double close_prev = iClose(_Symbol, PERIOD_M5, 1);
   double low = iLow(_Symbol, PERIOD_M5, 0);
   double high = iHigh(_Symbol, PERIOD_M5, 0);

   double fast0=bufFast[0], fast1=bufFast[1], fast2=bufFast[2];
   double med0=bufMed[0], med1=bufMed[1], med2=bufMed[2];
   double slow0=bufSlow[0], h1_0=bufH1[0], daily0=bufDaily[0];
   double rsi0=bufRSI[0], rsi1=bufRSI[1];
   double macd_hist0=bufMACDHist[0], macd_hist1=bufMACDHist[1];
   double atr=bufATR[0], adx=bufADX[0];

// Volume MA
   double vol_ma = 0;
   for(int i=1; i<=InpVolPeriod; i++)
      vol_ma += bufVol[i];
   vol_ma /= InpVolPeriod;
   double vol0 = bufVol[0];

//--- Higher timeframe alignment
   bool dailyBull = close > daily0;
   bool dailyBear = close < daily0;
   bool h1Bull = close > h1_0;
   bool h1Bear = close < h1_0;

//--- Crossover detection (need 3 bars for confirmation)
   bool bullishCross = (fast2 <= med2) && (fast1 > med1) && (fast0 > med0);
   bool bearishCross = (fast2 >= med2) && (fast1 < med1) && (fast0 < med0);

//--- Pullback to EMA9
   bool pullbackLong = low <= fast0 + 0.3 * atr;
   bool pullbackShort = high >= fast0 - 0.3 * atr;

//--- Momentum slopes
   bool rsiRising = rsi0 > rsi1;
   bool rsiFalling = rsi0 < rsi1;
   bool macdRising = macd_hist0 > macd_hist1;
   bool macdFalling = macd_hist0 < macd_hist1;

//--- ADX & Volume
   bool adxOk = adx >= InpADXMin;
   bool volOk = vol0 >= vol_ma * InpVolMult;

//--- Check positions
   bool hasLong=false, hasShort=false;
   ulong beTicket=0;
   double beEntry=0, beSL=0, beTP=0, beSize=0;
   datetime beTime;
   int beBars=0;
   bool beTriggered=false;

   for(int i=PositionsTotal()-1; i>=0; i--)
     {
      ulong t=PositionGetTicket(i);
      if(PositionGetString(POSITION_SYMBOL)!=_Symbol)
         continue;
      if(PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY)
        {
         hasLong=true;
         beTicket=t;
         beEntry=PositionGetDouble(POSITION_PRICE_OPEN);
         beSL=PositionGetDouble(POSITION_SL);
         beTP=PositionGetDouble(POSITION_TP);
         beSize=PositionGetDouble(POSITION_VOLUME);
         beTime=(datetime)PositionGetInteger(POSITION_TIME);
         beBars=iBarShift(_Symbol,PERIOD_M5,beTime);
        }
      else
        {
         hasShort=true;
        }
     }

//--- BREAKEVEN MANAGEMENT
   if(hasLong && !beTriggered)
     {
      double beLevel = beEntry + InpBE_ATR * atr;
      if(close >= beLevel)
        {
         ModifyPosition(beTicket, beEntry + 2*_Point, beTP);
        }
     }

//--- EXIT: Opposite signal flip (only if strong)
   if(hasLong && bearishCross && dailyBear && h1Bear && macdFalling)
     {
      ClosePosition(POSITION_TYPE_BUY);
      Sleep(100);
     }
   if(hasShort && bullishCross && dailyBull && h1Bull && macdRising)
     {
      ClosePosition(POSITION_TYPE_SELL);
      Sleep(100);
     }

//--- TIME STOP (close if held > MaxBars)
   if(hasLong && (iBarShift(_Symbol,PERIOD_M5,beTime) - beBars) >= InpMaxBars)
     {
      ClosePosition(POSITION_TYPE_BUY);
     }

//--- ENTRY: LONG
   if(!hasLong && !hasShort && bullishCross && dailyBull && h1Bull && adxOk && volOk &&
      pullbackLong && rsiRising && macdRising &&
      rsi0 > InpRSILongMin && rsi0 < InpRSILongMax &&
      macd_hist0 > 0 && close > slow0)
     {
      double price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double sl = NormalizeDouble(price - InpSL_ATR * atr, _Digits);
      double tp = NormalizeDouble(price + InpTP_ATR * atr, _Digits);
      double lots = CalcLots(price, sl);
      OpenOrder(ORDER_TYPE_BUY, lots, price, sl, tp);
     }

//--- ENTRY: SHORT
   if(!hasShort && !hasLong && bearishCross && dailyBear && h1Bear && adxOk && volOk &&
      pullbackShort && rsiFalling && macdFalling &&
      rsi0 < InpRSIShortMax && rsi0 > InpRSIShortMin &&
      macd_hist0 < 0 && close < slow0)
     {
      double price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double sl = NormalizeDouble(price + InpSL_ATR * atr, _Digits);
      double tp = NormalizeDouble(price - InpTP_ATR * atr, _Digits);
      double lots = CalcLots(price, sl);
      OpenOrder(ORDER_TYPE_SELL, lots, price, sl, tp);
     }
  }

//+------------------------------------------------------------------+
double CalcLots(double entry, double sl)
  {
   double tickSize = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickVal  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double lotStep  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double minLot   = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot   = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);

   if(tickSize==0 || tickVal==0)
      return 0;

   double riskAmt = AccountInfoDouble(ACCOUNT_BALANCE) * (InpRiskPercent/100.0);
   double dist = MathAbs(entry - sl);
   double ticks = dist / tickSize;
   double lots = riskAmt / (ticks * tickVal);

   lots = MathFloor(lots / lotStep) * lotStep;
   lots = MathMax(lots, minLot);
   lots = MathMin(lots, maxLot);
   return lots;
  }

//+------------------------------------------------------------------+
void OpenOrder(ENUM_ORDER_TYPE type, double lots, double price, double sl, double tp)
  {
   if(lots <= 0)
      return;
   MqlTradeRequest req;
   MqlTradeResult res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action = TRADE_ACTION_DEAL;
   req.symbol = _Symbol;
   req.volume = lots;
   req.type = type;
   req.price = price;
   req.sl = sl;
   req.tp = tp;
   req.deviation = 20;
   req.magic = 999888;
   req.comment = "UltraSelective75";

   if(!OrderSend(req, res))
      Print("OrderSend failed: ", GetLastError());
   else
      Print((type==ORDER_TYPE_BUY?"BUY":"SELL"), " | Lots:", lots,
            " | Price:", price, " | SL:", sl, " | TP:", tp);
  }

//+------------------------------------------------------------------+
void ClosePosition(ENUM_POSITION_TYPE type)
  {
   for(int i=PositionsTotal()-1; i>=0; i--)
     {
      ulong t=PositionGetTicket(i);
      if(PositionGetString(POSITION_SYMBOL)!=_Symbol)
         continue;
      if(PositionGetInteger(POSITION_TYPE)!=type)
         continue;

      MqlTradeRequest req;
      MqlTradeResult res;
      ZeroMemory(req);
      ZeroMemory(res);
      req.action = TRADE_ACTION_DEAL;
      req.position = t;
      req.symbol = _Symbol;
      req.volume = PositionGetDouble(POSITION_VOLUME);
      req.deviation = 20;
      req.magic = 999888;

      if(type==POSITION_TYPE_BUY)
        { req.type=ORDER_TYPE_SELL; req.price=SymbolInfoDouble(_Symbol,SYMBOL_BID); }
      else
        { req.type=ORDER_TYPE_BUY; req.price=SymbolInfoDouble(_Symbol,SYMBOL_ASK); }

      OrderSend(req, res);
     }
  }

//+------------------------------------------------------------------+
bool ModifyPosition(ulong ticket, double sl, double tp)
  {
   MqlTradeRequest req;
   MqlTradeResult res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action = TRADE_ACTION_SLTP;
   req.position = ticket;
   req.symbol = _Symbol;
   req.sl = sl;
   req.tp = tp;
   return OrderSend(req, res);
  }
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
