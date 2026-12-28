import json, os, time, urllib.request

BOOKS = ["btc_mxn", "eth_mxn"]
FEE = 0.0078          # comisión por compra y por venta
TRADE = 50.0          # RISK MANAGER: pesos por operación
STOP, TAKE = -0.03, 0.04
SHORT, LONG = 8, 32   # lecturas (2 h y 8 h)
FILE = "data.json"

def ticker(book):
    req = urllib.request.Request("https://api.bitso.com/v3/ticker/?book=" + book,
                                 headers={"User-Agent": "Friday/1.0"})
    p = json.load(urllib.request.urlopen(req, timeout=30))["payload"]
    return float(p["bid"]), float(p["ask"])

def avg(x):
    return sum(x) / len(x)

def run(d, quotes, now):
    for book, (bid, ask) in quotes.items():
        h = d["history"].setdefault(book, [])
        if h and now - h[-1][0] > 7200:      # hueco grande: empezar de nuevo
            h.clear()
        h.append([now, (bid + ask) / 2])     # SCANNER
        del h[:-2000]
        prices = [p for _, p in h]
        if len(prices) < LONG:
            d["status"][book] = f"Reuniendo datos: {len(prices)} de {LONG}"
            continue
        trend = avg(prices[-SHORT:]) / avg(prices[-LONG:]) - 1   # ANALYST
        spread = (ask - bid) / ask
        pos = d["positions"].get(book)
        if pos:
            change = bid / pos["price"] - 1
            why = ("límite de pérdida" if change <= STOP else
                   "meta de ganancia" if change >= TAKE else
                   "la tendencia se volteó" if trend < -0.003 else None)
            if why:                                              # EXECUTOR
                money = pos["units"] * bid * (1 - FEE)
                d["cash"] += money
                d["trades"].append({"t": now, "book": book, "type": "Venta", "price": bid,
                                    "result": money - pos["cost"], "why": why})
                del d["positions"][book]
            d["status"][book] = f"Comprado, va {change:+.2%}"
            continue
        # PREDICTOR: veces que el precio subió 2 h después de una tendencia similar
        cases = [prices[i+8] > prices[i] for i in range(LONG, len(prices)-8)
                 if avg(prices[i-SHORT+1:i+1]) / avg(prices[i-LONG+1:i+1]) - 1 > 0.003]
        odds = f"{sum(cases)/len(cases):.0%} en {len(cases)} casos" if cases else "sin casos aún"
        recent = [x for x in d["trades"] if x["type"] == "Venta" and now - x["t"] < 86400]
        block = ("sin tendencia clara" if trend <= 0.003 else           # SAFETY
                 "diferencia compra/venta muy alta" if spread > 0.005 else
                 "3 pérdidas en 24 h" if sum(x["result"] < 0 for x in recent) >= 3 else
                 "probabilidad baja" if len(cases) >= 30 and avg(cases) < 0.5 else
                 "sin dinero suficiente" if d["cash"] < 10 else None)
        if block:
            d["status"][book] = f"No compra: {block}"
            continue
        size = min(TRADE, d["cash"])
        units = size * (1 - FEE) / ask
        d["cash"] -= size
        d["positions"][book] = {"units": units, "price": ask, "cost": size}
        d["trades"].append({"t": now, "book": book, "type": "Compra", "price": ask,
                            "result": 0, "why": "tendencia al alza, " + odds})
        d["status"][book] = "Acaba de comprar"

    bids = {b: q[0] for b, q in quotes.items()}
    value = d["cash"] + sum(p["units"] * bids.get(b, p["price"]) * (1 - FEE)
                            for b, p in d["positions"].items())
    # comparación: comprar mitad y mitad al inicio y no tocar nada
    if not d.get("hold") and len(bids) == len(BOOKS):
        d["hold"] = {b: 50 * (1 - FEE) / quotes[b][1] for b in BOOKS}
    hold = sum(u * bids.get(b, 0) * (1 - FEE) for b, u in d.get("hold", {}).items())
    d["equity"].append([now, round(value, 2), round(hold, 2)])
    del d["equity"][:-3000]
    d["updated"] = now

def main():
    if os.path.exists(FILE):
        d = json.load(open(FILE))
    else:
        d = {"cash": 100.0, "positions": {}, "trades": [], "history": {}, "equity": [], "status": {}}
    quotes = {b: ticker(b) for b in BOOKS}
    run(d, quotes, int(time.time()))
    json.dump(d, open(FILE, "w"))

if __name__ == "__main__":
    main()
