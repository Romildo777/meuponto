#!/usr/bin/env python3
"""Atualiza vagas.js (aba "Vagas" do site, criptografado com a senha do site) a partir das vagas do dia.

Uso: python3 gerar_vagas.py entrada_vagas.json SENHA vagas.js
Ver o que ja esta publicado: python3 gerar_vagas.py --ler SENHA vagas.js
Entrada: {"data":"AAAA-MM-DD","hora":"HH:MM","vagas":[{"cargo","empresa","tipo","pagamento","horario",
          "resumo","combina","ia","atencao","publicada","link","mensagem"}]}  (no maximo 6, a melhor primeiro)
Junta com as vagas dos dias anteriores (sem repetir link) e tira as vistas ha mais de 10 dias.
"""
import base64, datetime as dt, json, os, sys
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from gerar import criptografar
CAMPOS = ["cargo", "empresa", "tipo", "pagamento", "horario", "resumo", "combina", "ia", "atencao", "publicada", "link", "mensagem"]
PRE = "window.VAGAS = "


def ler(arq, senha):
    if not os.path.exists(arq):
        return {"vagas": []}
    p = json.loads(open(arq, encoding="utf-8").read().strip()[len(PRE):].rstrip(";"))
    if "ct" not in p:
        return p
    d = lambda k: base64.b64decode(p[k])
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=d("salt"), iterations=p["it"]).derive(senha.encode())
    return json.loads(AESGCM(key).decrypt(d("iv"), d("ct"), None))


if sys.argv[1] == "--ler":
    print(json.dumps(ler(sys.argv[3], sys.argv[2]), ensure_ascii=False, indent=1)); sys.exit()
ent = json.load(open(sys.argv[1], encoding="utf-8")); senha, saida = sys.argv[2], sys.argv[3]
hoje = dt.date.fromisoformat(ent["data"])
novas = []
for v in ent.get("vagas", [])[:6]:
    v = {c: str(v.get(c) or "").strip() for c in CAMPOS}
    if not v["link"].startswith("https://") or not v["cargo"] or not v["empresa"] or not v["resumo"]:
        sys.exit("vaga invalida (precisa de cargo, empresa, resumo e link https): " + repr(v["cargo"]))
    novas.append(v)
antigas = ler(saida, senha)["vagas"]
vistas = {v["link"]: v["vista"] for v in antigas}
for v in novas:  # vaga repetida mantem o dia em que apareceu primeiro
    v["vista"] = vistas.get(v["link"], ent["data"])
links = {v["link"] for v in novas}
todas = [v for v in novas + [v for v in antigas if v["link"] not in links] if (hoje - dt.date.fromisoformat(v["vista"])).days <= 10]
todas.sort(key=lambda v: v["vista"], reverse=True)
with open(saida, "w", encoding="utf-8") as f:
    f.write(PRE + json.dumps(criptografar({"data": ent["data"], "hora": ent["hora"], "vagas": todas}, senha)) + ";\n")
print("ok", len([v for v in novas if v["link"] not in vistas]), "novas,", len(todas), "no total")
