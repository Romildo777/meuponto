#!/usr/bin/env python3
"""Gera o data.js criptografado do site "Meu ponto".

Uso: python3 gerar.py entrada.json SENHA saida/data.js

entrada.json:
{
  "salario": 2985, "divisores": [220, 210, 200], "adic_extra": 0.5, "adic_noturno": 0.2,
  "jornadas": ["8:00", "8:24", "8:00"], "jornada_sabado": "4:00",
  "dias": [{"data": "2026-12-09", "batidas": ["13:40:55", "18:42:29", "20:13:11", "23:53:58"]}, ...]
}
Datas de corte: 16/12/2026 e 16/12/2027 (EC 141/2026).

Painel "Limites de hoje" (arquivo separado, atualizado durante o dia):
python3 gerar.py --hoje 2026-12-11 SENHA hoje.js 13:50:40 19:41:19
"""
import base64, json, os, sys, datetime as dt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

CORTE1, CORTE2 = "2026-12-16", "2027-12-16"
NOMES_MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro"]
SEM = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def minutos(hms):
    p = [int(x) for x in hms.split(":")]
    return p[0] * 60 + p[1] + (p[2] / 60 if len(p) > 2 else 0)


def fmt(m, sinal=False):
    t = round(abs(m))
    s = f"{t // 60}h{t % 60:02d}"
    return (("-" if round(m) < 0 else "+") + s) if sinal else s


def brl(v):
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "R$ " + s


def periodo(data):
    return 0 if data < CORTE1 else (1 if data < CORTE2 else 2)


def noturno(a, b):
    n = 0
    for k in (-1, 0, 1):
        ws, we = k * 1440 + 22 * 60, k * 1440 + 29 * 60
        n += max(0, min(b, we) - max(a, ws))
    return n


def calcular(cfg):
    jornadas = [minutos(j) for j in cfg["jornadas"]]
    dias = sorted(cfg["dias"], key=lambda d: d["data"])
    out, debito, mes_atual = [], 0, None
    for d in dias:
        data, bt = d["data"], [minutos(x) for x in d["batidas"]]
        mes = data[:7]
        if mes != mes_atual:
            debito, mes_atual = 0, mes
        wd = dt.date.fromisoformat(data).weekday()
        rot = f"{SEM[wd]} {data[8:10]}/{data[5:7]}"
        base = {"data": data, "mes": mes, "dia": rot,
                "entrada": d["batidas"][0][:5] if bt else "",
                "saida": d["batidas"][-1][:5] if len(bt) in (2, 4) or len(bt) > 4 else ""}
        if len(bt) < 2 or len(bt) == 3:
            out.append({**base, "aberto": True})
            continue
        ent, sai = bt[0], bt[-1]
        segs = []
        if len(bt) >= 4:
            a, b = ent, bt[1]
            if b < a: b += 1440
            segs.append((a, b))
            c = bt[2] if bt[2] >= ent else bt[2] + 1440
            e = sai if sai >= ent else sai + 1440
            if e < c: e += 1440
            segs.append((c, e))
        else:
            e = sai if sai >= ent else sai + 1440
            segs.append((ent, e))
        trab = sum(b - a for a, b in segs)
        notr = sum(noturno(a, b) for a, b in segs)
        notred = round(notr * 60 / 52.5)
        p = periodo(data)
        jornada = jornadas[p]
        if p == 0 and wd == 5:  # até 15/12/2026 o sábado é de 4h (folga só no domingo)
            jornada = minutos(cfg.get("jornada_sabado", "4:00"))
        saldo = round(trab - jornada)
        if saldo < 0:
            debito -= saldo; extra = 0
        else:
            extra = max(0, saldo - debito); debito = max(0, debito - saldo)
        hora = cfg["salario"] / cfg["divisores"][p]
        out.append({**base, "aberto": False, "trab": round(trab), "saldo": saldo, "extra": extra,
                    "debito": debito, "not_rel": round(notr), "not_red": notred,
                    "rs_extra": extra / 60 * hora * (1 + cfg["adic_extra"]),
                    "rs_not": notred / 60 * hora * cfg["adic_noturno"], "div": cfg["divisores"][p]})
    meses = {}
    for r in out:
        meses.setdefault(r["mes"], []).append(r)
    resumo = []
    for mes, rs in sorted(meses.items(), reverse=True):
        f = [r for r in rs if not r["aberto"]]
        s = lambda k: sum(r[k] for r in f)
        ult = f[-1] if f else None
        div = ult["div"] if ult else cfg["divisores"][periodo(rs[-1]["data"])]
        resumo.append({
            "mes": mes, "nome": f"{NOMES_MES[int(mes[5:]) - 1]} de {mes[:4]}", "dias": len(f),
            "total": fmt(s("trab")), "extra": fmt(s("extra")), "compensar": fmt(ult["debito"] if ult else 0),
            "tem_debito": bool(ult and ult["debito"] > 0),
            "noturno": fmt(s("not_red")), "noturno_rel": fmt(s("not_rel")),
            "rs_extra": brl(s("rs_extra")), "rs_not": brl(s("rs_not")), "rs_total": brl(s("rs_extra") + s("rs_not")),
            "hora": brl(cfg["salario"] / div), "divisor": div,
            "dias_lista": [{
                "dia": r["dia"], "entrada": r["entrada"], "saida": r["saida"] or "—",
                "trab": "em aberto" if r["aberto"] else fmt(r["trab"]),
                "saldo": "" if r["aberto"] else fmt(r["saldo"], True),
                "saldo_neg": (not r["aberto"]) and r["saldo"] < 0,
                "saldo_pos": (not r["aberto"]) and r["saldo"] > 0,
                "noturno": "" if r["aberto"] or not r["not_red"] else fmt(r["not_red"]),
            } for r in reversed(rs)],
        })
    # Última saída (com segundos) para o painel calcular as 11h de descanso.
    ult_saida, ult_dia = None, None
    for d in dias:
        bt = d["batidas"]
        if len(bt) >= 2 and len(bt) != 3:
            dia = dt.date.fromisoformat(d["data"])
            if minutos(bt[-1]) < minutos(bt[0]):
                dia += dt.timedelta(days=1)
            ult_saida, ult_dia = f"{dia.isoformat()}T{bt[-1]}", d["data"]
    agora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
    return {"atualizado": agora.strftime("%d/%m/%Y às %H:%M"), "meses": resumo,
            "salario": brl(cfg["salario"]), "ultima_saida": ult_saida, "ultima_saida_dia": ult_dia}


def criptografar(obj, senha):
    salt, iv = os.urandom(16), os.urandom(12)
    it = 250000
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=it).derive(senha.encode())
    ct = AESGCM(key).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode(), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"salt": b(salt), "iv": b(iv), "it": it, "ct": b(ct)}


def ordem_turno(b):
    """Ordem dentro do turno: batidas de 00:00 a 05:59 vêm depois das da noite."""
    m = minutos(b)
    return m + 1440 if m < 360 else m


def gerar_hoje(data, batidas, senha, saida):
    """Batidas do turno (a partir de 06:00 e as da madrugada seguinte) para o painel do site."""
    dt.date.fromisoformat(data)
    for b in batidas:
        dt.time.fromisoformat(b)
    batidas = sorted(batidas, key=ordem_turno)
    try:  # se nada mudou, não regrava (evita commits à toa)
        txt = open(saida).read()
        p = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=base64.b64decode(p["salt"]),
                         iterations=p["it"]).derive(senha.encode())
        velho = json.loads(AESGCM(key).decrypt(base64.b64decode(p["iv"]), base64.b64decode(p["ct"]), None))
        if velho["data"] == data and velho["batidas"] == batidas:
            print("igual")
            return
    except Exception:
        pass
    agora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
    obj = {"data": data, "batidas": batidas, "atualizado": agora.strftime("%d/%m/%Y às %H:%M")}
    with open(saida, "w") as f:
        f.write("window.HOJE = " + json.dumps(criptografar(obj, senha)) + ";\n")
    print("ok")


if __name__ == "__main__":
    if sys.argv[1] == "--hoje":
        # python3 gerar.py --hoje AAAA-MM-DD SENHA hoje.js HH:MM:SS [HH:MM:SS ...]
        gerar_hoje(sys.argv[2], sys.argv[5:], sys.argv[3], sys.argv[4])
        sys.exit(0)
    cfg = json.load(open(sys.argv[1]))
    pacote = criptografar(calcular(cfg), sys.argv[2])
    with open(sys.argv[3], "w") as f:
        f.write("window.PONTO = " + json.dumps(pacote) + ";\n")
    print("ok")
