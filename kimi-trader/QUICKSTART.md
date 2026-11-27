# Quick Start Guide

## 1. One-Command Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Run the EA
python fundednext_instant_scalper_ea.py
```

## 2. First-Time Checklist

- [ ] MT5 is open and connected to FundedNext
- [ ] Automated trading is enabled in MT5
- [ ] Symbol XAUUSD is visible in Market Watch
- [ ] Config `STARTING_BALANCE` matches your actual account ($2000)
- [ ] Config `SYMBOL` is correct for your broker
- [ ] You've read the full README.md
- [ ] You've run on demo for at least 1 week

## 3. Expected Behavior

| Scenario | EA Response |
|----------|-------------|
| No setup meets criteria | Silent (no log spam) |
| Good setup, score 65 | Logs signal, places trade with $5 TP |
| Excellent setup, score 85 | Logs signal, places trade with $10 TP |
| 3 trades already taken | "DAILY TRADE LIMIT" warning, no new trades |
| Equity drops near 4.5% DD | "FUNDEDNEXT BREACH" warning, all trading stops |
| Outside London/NY sessions | No trades (silent) |
| High spread (>50 pts Gold) | No trades (silent) |

## 4. Daily Routine

1. **Start MT5** and login to FundedNext
2. **Run the EA**: `python fundednext_instant_scalper_ea.py`
3. **Monitor logs**: `tail -f fundednext_ea.log`
4. **Check state**: `cat fundednext_ea_state.json`
5. **Stop with Ctrl+C** when done

## 5. Payout Strategy

FundedNext Instant pays on-demand at **5% growth** ($100 on $2K):

| Week | Target Equity | Action |
|------|--------------|--------|
| Week 1 | $2,050 | Close to payout threshold |
| Week 1+ | $2,100 | Request first payout |
| Ongoing | Grow 5% | Request payout each 5% |

**Tip**: After each payout, your trailing drawdown floor resets higher. The EA automatically tracks this.
