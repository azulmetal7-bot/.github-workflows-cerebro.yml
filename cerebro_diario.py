import json, datetime, urllib.request

MONEDAS = ["BTC", "ETH", "SOL", "XRP", "LINK", "UNI"]
H, PRUDENCIA, UMBRAL = 90, 3, 3
ARCHIVO = "cerebro.json"

def pedir(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)

def historia(m):
    cierres, fin = [], None
    while True:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={m}USDT&interval=1d&limit=1000"
        v = pedir(url + (f"&endTime={fin}" if fin else ""))
        if not v:
            break
        cierres = [float(k[4]) for k in v if k[6] < datetime.datetime.now().timestamp() * 1000] + cierres
        if len(v) < 1000:
            break
        fin = v[0][0] - 1
    return cierres

def estados(c, i):
    """Cómo se veía la moneda el día i, usando solo datos hasta ese día."""
    p = c[i]
    m200 = sum(c[i-199:i+1]) / 200
    m50 = sum(c[i-49:i+1]) / 50
    caida = 1 - p / max(c[max(0, i-364):i+1])
    return [
        "sobre su promedio de 200 días" if p > m200 else "bajo su promedio de 200 días",
        "tendencia media al alza" if m50 > m200 else "tendencia media a la baja",
        "cerca de su máximo anual" if caida < .15 else "muy lejos de su máximo anual" if caida > .5 else "a media caída del máximo anual",
        "recalentada" if p / m200 > 1.4 else "castigada" if p / m200 < .8 else "en temperatura normal",
    ]

def aprender(c):
    """Recorre la historia en orden: opina con lo que ya sabía y después se califica."""
    memoria, total, subio, nota = {}, 0, 0, [0, 0, 0]  # nota: aciertos, opiniones, esperado al azar
    def opinar(est):
        if not total:
            return 0
        base = subio / total
        v = []
        for e in est:
            n, s = memoria.get(e, (0, 0))
            ne = n / H  # los días seguidos se parecen: casos independientes aproximados
            v.append((s / n - base) * ne / (ne + PRUDENCIA) if n else 0)
        return 100 * sum(v) / len(v)
    vistos = {}
    for i in range(199, len(c)):
        vistos[i] = estados(c, i)
        j = i - H  # recién hoy se sabe cómo terminó el día j
        if j in vistos:
            r = int(c[i] > c[j])
            total, subio = total + 1, subio + r
            for e in vistos[j]:
                n, s = memoria.get(e, (0, 0))
                memoria[e] = (n + 1, s + r)
        op = opinar(vistos[i])
        if i + H < len(c) and abs(op) >= UMBRAL:
            sube = c[i+H] > c[i]
            base = subio / total
            nota[0] += int(sube == (op > 0))
            nota[1] += 1
            nota[2] += base if op > 0 else 1 - base
    return op, vistos[len(c)-1], nota, (subio / total if total else .5)

def calificar(diario, c, hoy):
    """Pone nota a lo que opinó en vivo hace 90 días o más."""
    for e in diario:
        pasados = (hoy - datetime.date.fromisoformat(e["d"])).days - H
        if "r" not in e and 0 <= pasados < len(c):
            e["r"] = int(c[-1 - pasados] > e["p"])
    ev = [e for e in diario if "r" in e and abs(e["op"]) >= UMBRAL]
    if not ev:
        return {"n": 0, "acc": 0, "dif": 0}
    ok = sum(e["r"] == (e["op"] > 0) for e in ev)
    azar = sum(e["base"] if e["op"] > 0 else 1 - e["base"] for e in ev)
    return {"n": len(ev), "acc": round(100 * ok / len(ev)), "dif": round(100 * (ok - azar) / len(ev))}

def main():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {"monedas": {}, "diario": {}}
    hoy = datetime.datetime.now(datetime.timezone.utc).date()
    for m in MONEDAS:
        c = historia(m)
        if len(c) < 600:
            continue
        op, est, (ok, n, azar), base = aprender(c)
        diario = data["diario"].setdefault(m, [])
        vivo = calificar(diario, c, hoy)
        if not diario or diario[-1]["d"] != hoy.isoformat():
            diario.append({"d": hoy.isoformat(), "p": c[-1], "op": round(op, 2), "base": round(base, 3)})
        ver, cls = ("Viento a favor", "up") if op >= UMBRAL else ("Viento en contra", "dn") if op <= -UMBRAL else ("Sin ventaja clara", "w")
        # aprende de sus errores: si en vivo no le gana al azar, deja de opinar
        callado = vivo["n"] >= 90 and vivo["dif"] <= 0
        if callado:
            ver, cls = "Sin ventaja clara", "w"
        # opina y anota más seguido, pero solo muestra viento si su historia le gana al azar
        if not (n >= 180 and ok > azar):
            ver, cls = "Sin ventaja clara", "w"
        o = data["monedas"].get(m, {})
        cambio = {"antes": o["ver"], "cambio": hoy.isoformat()} if o and o["ver"] != ver else {k: o[k] for k in ("antes", "cambio") if k in o}
        data["monedas"][m] = {"ver": ver, "cls": cls, "est": ", ".join(est), "day": hoy.isoformat(), "n": n,
            "acc": round(100 * ok / n) if n else 0, "dif": round(100 * (ok - azar) / n) if n else 0,
            "vivo": vivo, "callado": callado, **cambio}
    data["actualizado"] = hoy.isoformat()
    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

if __name__ == "__main__":
    main()
