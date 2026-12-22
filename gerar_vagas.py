#!/usr/bin/env python3
"""Atualiza vagas.js (aba "Vagas" do site) a partir de um JSON com as vagas do dia.

Uso: python3 gerar_vagas.py entrada_vagas.json vagas.js
Entrada: {"data":"AAAA-MM-DD","hora":"HH:MM","mensagem":"rascunho","mensagem_para":"cargo da melhor vaga",
          "vagas":[{"cargo","empresa","tipo","pagamento","horario","resumo","ia","atencao","publicada","link"}]}
Junta com as vagas dos dias anteriores (sem repetir link) e tira as vistas ha mais de 10 dias.
O arquivo e publico: nao coloque dados pessoais aqui.
"""
import datetime as dt, json, os, sys
CAMPOS = ["cargo", "empresa", "tipo", "pagamento", "horario", "resumo", "ia", "atencao", "publicada", "link"]
PRE = "window.VAGAS = "

ent = json.load(open(sys.argv[1], encoding="utf-8")); saida = sys.argv[2]
hoje = dt.date.fromisoformat(ent["data"])
novas = []
for v in ent.get("vagas", [])[:5]:
    v = {c: str(v.get(c) or "").strip() for c in CAMPOS}
    if not v["link"].startswith("https://") or not v["cargo"] or not v["empresa"] or not v["resumo"]:
        sys.exit("vaga invalida (precisa de cargo, empresa, resumo e link https): " + repr(v["cargo"]))
    novas.append(dict(v, vista=ent["data"]))
antigo = {"vagas": []}
if os.path.exists(saida):
    antigo = json.loads(open(saida, encoding="utf-8").read().strip()[len(PRE):].rstrip(";"))
links_antigos = {v["link"]: v["vista"] for v in antigo["vagas"]}
for v in novas:  # vaga repetida mantem o dia em que apareceu primeiro
    v["vista"] = links_antigos.get(v["link"], v["vista"])
links = {v["link"] for v in novas}
resto = [v for v in antigo["vagas"] if v["link"] not in links]
todas = [v for v in novas + resto if (hoje - dt.date.fromisoformat(v["vista"])).days <= 10]
todas.sort(key=lambda v: v["vista"], reverse=True)
msg, para = str(ent.get("mensagem") or ""), str(ent.get("mensagem_para") or "")
if not novas:
    msg, para = antigo.get("mensagem", ""), antigo.get("mensagem_para", "")
pac = {"data": ent["data"], "hora": ent["hora"], "mensagem": msg, "mensagem_para": para, "vagas": todas}
open(saida, "w", encoding="utf-8").write(PRE + json.dumps(pac, ensure_ascii=False, indent=1) + ";\n")
print("ok", len([v for v in todas if v["vista"] == ent["data"]]), "novas,", len(todas), "no total")
