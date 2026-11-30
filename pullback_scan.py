"""Pullback-in-uptrend scanner (checklist, NOT tested). 1,000+ liquid NSE stocks (docs/live_base.json) par daily data (Yahoo).
Filter: EMA20>EMA50 aur close>EMA50 (uptrend), 10-din ke high se -3% se -9% neeche (pullback), RSI 38-58, EMA20 ke paas (-1% se +6%).
Output: stop = 2 ATR, T1 = 1.5R, qty (Rs800 risk). Use: python3 pullback_scan.py"""
import concurrent.futures as cf
import json
import sys
import time
import urllib.request

import pandas as pd

RISK = 800.0


def one(s):
    try:
        u = 'https://query2.finance.yahoo.com/v8/finance/chart/%s.NS?range=1y&interval=1d' % s.replace('&', '%26')
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15).read().decode())['chart']['result'][0]
        q = r['indicators']['quote'][0]
        df = pd.DataFrame({'h': q['high'], 'l': q['low'], 'c': q['close'], 'v': q['volume']}).dropna()
        if len(df) < 80:
            return None
        c = df.c
        e20, e50 = c.ewm(span=20, adjust=False).mean(), c.ewm(span=50, adjust=False).mean()
        d = c.diff()
        up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        rsi = (100 - 100 / (1 + up / dn)).iloc[-1]
        pc = c.shift(1)
        tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
        atr = tr[-14:].mean()
        last = c.iloc[-1]
        return dict(s=s, last=last, rsi=rsi, pull=(last / df.h[-10:].max() - 1) * 100, near20=(last / e20.iloc[-1] - 1) * 100,
                    up=bool(e20.iloc[-1] > e50.iloc[-1] and last > e50.iloc[-1]), atr=atr,
                    val=float((df.v[-20:] * c[-20:]).mean()) / 1e7, d20=(last / c.iloc[-21] - 1) * 100)
    except Exception:
        return None


def main():
    syms = list(json.load(open('docs/live_base.json'))['syms'])
    t0 = time.time()
    rows = []
    with cf.ThreadPoolExecutor(20) as ex:
        futs = [ex.submit(one, s) for s in syms]
        for f in cf.as_completed(futs, timeout=165):
            x = f.result()
            if x:
                rows.append(x)
    print('%d/%d stock load hue (%.0fs)' % (len(rows), len(syms), time.time() - t0))
    c = [x for x in rows if x['up'] and -9 <= x['pull'] <= -3 and 38 <= x['rsi'] <= 58 and -1 <= x['near20'] <= 6 and x['val'] >= 3.0]
    c.sort(key=lambda x: (-x['val']))
    print('uptrend + pullback + liquid (avg value >= Rs3 cr/din): %d' % len(c))
    for x in c[:15]:
        r = 2 * x['atr']
        q = int(RISK // r)
        print('%-11s %8.1f | high se %+.1f%% | RSI %2.0f | EMA20 se %+.1f%% | 20d %+.0f%% | stop %.1f T1 %.1f | qty %d (~Rs%d) | val %.0f cr' % (
            x['s'], x['last'], x['pull'], x['rsi'], x['near20'], x['d20'], x['last'] - r, x['last'] + 1.5 * r, q, q * x['last'], x['val']))


if __name__ == '__main__':
    main()
