//+------------------------------------------------------------------+
//|                                              4H_Range_Scalper.mq5|
//|                                                      Antigravity |
//+------------------------------------------------------------------+
#property copyright "Antigravity"
#property link      ""
#property version   "1.00"

#include <Trade\Trade.mqh>

//--- input parameters
input double   InpLotSize           = 0.1;      // Lot Size
input int      InpNYStartHourBroker = 7;        // Broker Hour for NY 00:00 (e.g. UTC+3 is usually 7)
input int      InpNYEndHourBroker   = 11;       // Broker Hour for NY 04:00 (e.g. UTC+3 is usually 11)
input int      InpEndOfDayHour      = 23;       // Broker Hour to stop taking trades
input ulong    InpMagicNumber       = 123456;   // Magic Number

CTrade trade;

int current_range_day = -1;
double range_high = 0;
double range_low = 0;

enum ENUM_BREAKOUT_STATE {
   STATE_NONE = 0,
   STATE_SHORT = 1,
   STATE_LONG = 2
};

ENUM_BREAKOUT_STATE breakout_state = STATE_NONE;
double breakout_extreme = 0;
datetime last_bar_time = 0;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagicNumber);
   Print("4H Range Scalper Initialized for ", _Symbol);
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   Print("4H Range Scalper Deinitialized");
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   MqlDateTime current_time;
   TimeCurrent(current_time);
   
   // Check end of day - reset state for tomorrow
   if(current_time.hour >= InpEndOfDayHour)
   {
      breakout_state = STATE_NONE;
      return;
   }
   
   // Ensure the 4H range is established once the timeframe passes
   if(current_time.hour >= InpNYEndHourBroker && current_range_day != current_time.day_of_year)
   {
      datetime start_time, end_time;
      
      MqlDateTime dt_start = current_time;
      dt_start.hour = InpNYStartHourBroker;
      dt_start.min = 0; dt_start.sec = 0;
      start_time = StructToTime(dt_start);
      
      MqlDateTime dt_end = current_time;
      dt_end.hour = InpNYEndHourBroker;
      dt_end.min = 0; dt_end.sec = 0;
      end_time = StructToTime(dt_end);
      
      double high[], low[];
      ArraySetAsSeries(high, true);
      ArraySetAsSeries(low, true);
      
      int copied_h = CopyHigh(_Symbol, PERIOD_M5, start_time, end_time, high);
      int copied_l = CopyLow(_Symbol, PERIOD_M5, start_time, end_time, low);
      
      if(copied_h > 0 && copied_l > 0)
      {
         range_high = high[ArrayMaximum(high, 0, copied_h)];
         range_low = low[ArrayMinimum(low, 0, copied_l)];
         current_range_day = current_time.day_of_year;
         breakout_state = STATE_NONE;
         PrintFormat("New 4H Range Established: High=%f, Low=%f", range_high, range_low);
      }
   }
   
   // Monitor 5-minute candle closes
   datetime current_bar_time = iTime(_Symbol, PERIOD_M5, 0);
   if(current_bar_time == last_bar_time) return;
   
   // Only process if we have a valid range for today
   if(current_range_day == current_time.day_of_year && range_high > 0)
   {
      double c_close = iClose(_Symbol, PERIOD_M5, 1); // Last closed candle
      double c_high = iHigh(_Symbol, PERIOD_M5, 1);
      double c_low = iLow(_Symbol, PERIOD_M5, 1);
      
      // Wait for Breakout
      if(breakout_state == STATE_NONE)
      {
         if(c_close > range_high)
         {
            breakout_state = STATE_SHORT;
            breakout_extreme = c_high;
            Print("Breakout High - Waiting for Short Re-entry. Extreme: ", breakout_extreme);
         }
         else if(c_close < range_low)
         {
            breakout_state = STATE_LONG;
            breakout_extreme = c_low;
            Print("Breakout Low - Waiting for Long Re-entry. Extreme: ", breakout_extreme);
         }
      }
      // Track breakout extreme and check for Short Re-entry
      else if(breakout_state == STATE_SHORT)
      {
         if(c_high > breakout_extreme) 
            breakout_extreme = c_high;
         
         if(c_close < range_high) // Re-entered range
         {
            double entry = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = breakout_extreme;
            double risk = sl - entry;
            double tp = entry - (2 * risk); // 1:2 RR
            
            if(risk > 0)
            {
               Print("Executing Short Entry. SL: ", sl, " TP: ", tp);
               trade.Sell(InpLotSize, _Symbol, entry, sl, tp, "4H Range Short");
            }
            breakout_state = STATE_NONE; // Reset after setup triggers
         }
      }
      // Track breakout extreme and check for Long Re-entry
      else if(breakout_state == STATE_LONG)
      {
         if(c_low < breakout_extreme) 
            breakout_extreme = c_low;
         
         if(c_close > range_low) // Re-entered range
         {
            double entry = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = breakout_extreme;
            double risk = entry - sl;
            double tp = entry + (2 * risk); // 1:2 RR
            
            if(risk > 0)
            {
               Print("Executing Long Entry. SL: ", sl, " TP: ", tp);
               trade.Buy(InpLotSize, _Symbol, entry, sl, tp, "4H Range Long");
            }
            breakout_state = STATE_NONE; // Reset after setup triggers
         }
      }
   }
   
   last_bar_time = current_bar_time;
}
//+------------------------------------------------------------------+
