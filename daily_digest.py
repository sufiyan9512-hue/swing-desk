"""Roz 15:20 IST ka ek Telegram message: holdings ka status + gehre dip ka naya setup hai ya nahi.
Holdings ki list holdings.json me (qty, avg, stop, time_stop) - badlo jab bhi trade ho.
GEHRA DIP (pullback_backtest.py, 990 stock, 7 saal): uptrend (EMA20>EMA50, close>EMA50) me 10-din ke high se -8% se -15% neeche, RSI<=45.
Backtest: ~+1.1%/trade, 53% win, 10 din hold, stop 3 ATR. Survivorship/tuning bias hai: 4 hafte PAPER trade karo.
Use: python3 daily_digest.py           # message print
     python3 daily_digest.py --notify  # Telegram par bhi bhejo
Koi order nahi lagta."""
import concurrent.futures as cf
import datetime
import json
import sys

import bullbear
import pullback_scan

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
RISK = 800.0


def deep_dips():
    syms = list(json.load(open('docs/live_base.json'))['syms'])
    rows = []
    with cf.ThreadPoolExecutor(20) as ex:
        for x in ex.map(pullback_scan.one, syms):
            if x and x['up'] and -15 <= x['pull'] <= -8 and x['rsi'] <= 45 and x['val'] >= 3.0:
                rows.append(x)
    rows.sort(key=lambda x: -x['val'])
    return rows, len(syms)


def build():
    today = datetime.datetime.now(IST).date()
    lines = ['DIGEST %s' % today.strftime('%d %b')]
    hold = json.load(open('holdings.json', encoding='utf-8'))
    pnl = 0.0
    lines.append('HOLDINGS:')
    for hd in hold:
        try:
            x = bullbear.check(hd['sym'])
            last = x['last']
        except Exception:
            lines.append(' %s: data nahi mila' % hd['sym'])
            continue
        p = (last - hd['avg']) * hd['qty']
        pnl += p
        act = 'HOLD'
        if last < hd['stop']:
            act = 'STOP TUTA (close %.0f < %.0f): NIKALO' % (last, hd['stop'])
        elif (last - hd['stop']) / last < 0.02:
            act = 'stop se paas (%.0f), dhyan' % hd['stop']
        if hd.get('time_stop') and hd['time_stop'] <= str(today) and last >= hd['stop']:
            act = 'TIME STOP aaj/beet gaya: NIKALO'
        lines.append(' %s %.1f P&L %+.0f -> %s' % (hd['sym'], last, p, act))
    lines.append(' Total %+.0f' % pnl)
    own = {h['sym'] for h in hold}
    try:
        rows, n = deep_dips()
    except Exception as e:
        rows, n = [], 0
        lines.append('GEHRA DIP scan fail: %s' % str(e)[:60])
    rows = [x for x in rows if x['s'] not in own]
    lines.append('GEHRA DIP SETUP (%d stock scan, paper trade pehle):' % n)
    if not rows:
        lines.append(' Koi nahi. Kuch mat lo.')
    for x in rows[:6]:
        r = 3 * x['atr']
        q = int(RISK // r) if r else 0
        lines.append(' %s %.1f | high se %+.1f%% RSI %.0f | stop %.1f (3ATR) | 10 din hold | qty %d (~Rs%d)' % (
            x['s'], x['last'], x['pull'], x['rsi'], x['last'] - r, q, q * x['last']))
    lines.append('Order nahi lagta. Risk max Rs800/trade.')
    return '\n'.join(lines)


if __name__ == '__main__':
    msg = build()
    print(msg)
    if '--notify' in sys.argv:
        import live
        url, key = live.page_config()
        print(live.notify(url, key, msg))
