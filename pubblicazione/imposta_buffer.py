#!/usr/bin/env python3
"""Salva la chiave di Buffer nei Secrets del repo, senza mostrarla e senza scriverla in nessun file.

Mostra i canali TikTok e YouTube trovati e chiede conferma prima di salvare.
Uso (dalla cartella meccanico-instagram):  python -X utf8 pubblicazione/imposta_buffer.py
"""
import getpass
import os
import subprocess
import sys

from altri_social import PIATTAFORME, Errore, canali, graphql

REPO = "carnedasosa/meccanico-instagram"

chiave = getpass.getpass("Incolla la chiave di Buffer e premi Invio (non si vede): ").strip()
if not chiave:
    sys.exit("Nessuna chiave inserita.")
os.environ["BUFFER_API_KEY"] = chiave
try:
    organizzazioni = graphql("query { account { organizations { id name } } }")["account"]["organizations"]
    trovati = [(o, c) for o in organizzazioni for c in canali(o["id"]) if c["service"] in PIATTAFORME]
except Errore as e:
    sys.exit(f"{e}\nNiente salvato.")
if not trovati:
    sys.exit("In questo account Buffer non ci sono canali TikTok o YouTube. Collegali e riprova. Niente salvato.")

scelti = {}
for org, c in trovati:
    nome = c["displayName"] or c["name"]
    if c["service"] in scelti:
        print(f"Salto {c['service']} «{nome}»: ne hai già scelto uno.")
    elif c["isDisconnected"] or c["isLocked"]:
        print(f"Salto {c['service']} «{nome}»: è scollegato o bloccato in Buffer.")
    elif input(f"{c['service']}: «{nome}» è il profilo del meccanico? [s/N] ").strip().lower() == "s":
        scelti[c["service"]] = (org["id"], c["id"])
if not scelti:
    sys.exit("Nessun canale scelto, niente salvato.")
if len({o for o, _ in scelti.values()}) > 1:
    sys.exit("TikTok e YouTube sono in due organizzazioni Buffer diverse: mettili nella stessa. Niente salvato.")

segreti = {"BUFFER_API_KEY": chiave, "BUFFER_ORG_ID": next(iter(scelti.values()))[0]}
segreti |= {f"BUFFER_{p.upper()}_ID": cid for p, (_, cid) in scelti.items()}
for nome, valore in segreti.items():
    subprocess.run(["gh", "secret", "set", nome, "-R", REPO], input=valore, text=True, check=True)
print("Fatto: salvati " + ", ".join(segreti))
