#!/usr/bin/env python3
"""Legge i commenti (e le risposte) di un reel via API di Instagram, senza aprire il browser.

Non scrive e non cancella niente su Instagram: fa solo letture.

Il token sta solo nei Secrets di GitHub, quindi la lettura la fa GitHub Actions
(.github/workflows/commenti.yml) e questo script, sul PC, la lancia e mostra il risultato.
Il repo è pubblico: per questo i commenti viaggiano cifrati con una chiave creata al momento
sul PC e buttata subito dopo. Nei log di GitHub finiscono solo i conteggi.

Uso (dalla cartella meccanico-instagram):
  python -X utf8 pubblicazione/commenti.py                     ultimo reel uscito
  python -X utf8 pubblicazione/commenti.py --reel DhDdbbZKfF7  un reel preciso (codice o link)
  python -X utf8 pubblicazione/commenti.py --json              dati grezzi invece del testo
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

REPO = "carnedasosa/meccanico-instagram"
WORKFLOW = "commenti.yml"
PROFILO = "meccanico.spiega"
CAMPI = "id,text,timestamp,username,like_count,from"
PAGINE_MASSIME = 40   # 50 commenti per pagina


# ---------- parte che gira su GitHub ----------

def leggi(reel):
    from insights import chiedi
    utente = os.environ["IG_USER_ID"]
    campi = "id,permalink,timestamp,like_count,comments_count"
    pagina = chiedi(f"{utente}/media", fields=campi, limit=50)
    media = pagina.get("data", [])
    if reel:
        media = [m for m in media if f"/{reel}/" in (m.get("permalink") or "")]
    if not media:
        sys.exit("Reel non trovato tra gli ultimi 50.")
    m = media[0]

    commenti, dopo = [], None
    for _ in range(PAGINE_MASSIME):
        extra = {"after": dopo} if dopo else {}
        p = chiedi(f"{m['id']}/comments", fields=f"{CAMPI},replies.limit(50){{{CAMPI}}}", limit=50, **extra)
        commenti += p.get("data", [])
        # Cursore "after", mai l'URL "next": contiene il token.
        nuovo = p.get("paging", {}).get("cursors", {}).get("after")
        if not p.get("data") or not nuovo or nuovo == dopo:
            break
        dopo = nuovo
    visti = {c["id"]: c for c in commenti}
    for c in visti.values():
        c["replies"] = (c.get("replies") or {}).get("data", [])
    # Instagram manda le risposte due volte: dentro il commento e anche da sole nell'elenco.
    # Quelle da sole hanno nome e mi piace giusti: le metto al posto di quelle annidate.
    annidate = set()
    for c in visti.values():
        annidate |= {x["id"] for x in c["replies"]}
        c["replies"] = [{k: v for k, v in visti.get(x["id"], x).items() if k != "replies"} for x in c["replies"]]
    return {"reel": m, "commenti": [c for c in visti.values() if c["id"] not in annidate]}


def su_github(reel, cert, uscita):
    from insights import ErroreApi
    try:
        dati = leggi(reel)
    except ErroreApi as e:
        sys.exit(f"Instagram ha risposto con un errore: {e}")
    risposte = sum(len(c["replies"]) for c in dati["commenti"])
    print(f"Letti {len(dati['commenti'])} commenti e {risposte} risposte; "
          f"Instagram ne conta {dati['reel'].get('comments_count')}.")
    subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "-out", uscita, cert],
                   input=json.dumps(dati, ensure_ascii=False).encode("utf-8"), check=True)


# ---------- parte che gira sul PC ----------

def trova_openssl():
    candidati = [shutil.which("openssl")]
    git = shutil.which("git")
    if git:
        radice = Path(git).resolve().parents[1]
        candidati += [radice / "usr/bin/openssl.exe", radice / "mingw64/bin/openssl.exe",
                      radice.parent / "usr/bin/openssl.exe"]
    for c in candidati:
        if c and Path(c).exists():
            return str(c)
    sys.exit("Non trovo openssl (di solito arriva con Git per Windows).")


def gh(*arg):
    r = subprocess.run(["gh", *arg], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit(f"gh {arg[0]} {arg[1]}: {r.stderr.strip()}")
    return r.stdout


def scarica(reel):
    openssl = trova_openssl()
    giro = uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory() as t:
        chiave, cert = str(Path(t, "k.pem")), str(Path(t, "c.pem"))
        conf = Path(t, "o.cnf")
        conf.write_text("[req]\ndistinguished_name=d\nprompt=no\n[d]\nCN=commenti\n", encoding="ascii")
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", str(conf),
                        "-keyout", chiave, "-out", cert], check=True, capture_output=True)
        pubblica = base64.b64encode(Path(cert).read_bytes()).decode()
        gh("workflow", "run", WORKFLOW, "-R", REPO, "-f", f"reel={reel}", "-f", f"cert={pubblica}", "-f", f"giro={giro}")
        print("Lettura avviata su GitHub, aspetto…", file=sys.stderr)

        run = None
        for _ in range(90):
            time.sleep(4)
            elenco = json.loads(gh("run", "list", "-R", REPO, "-w", WORKFLOW, "-L", "10",
                                   "--json", "databaseId,displayTitle,status,conclusion"))
            run = next((r for r in elenco if giro in r["displayTitle"]), None)
            if run and run["status"] == "completed":
                break
        else:
            sys.exit("Il giro su GitHub non è finito in 6 minuti: riprova più tardi.")
        numero = str(run["databaseId"])
        if run["conclusion"] != "success":
            log = gh("run", "view", numero, "-R", REPO, "--log")
            righe = [r.split("\t")[-1] for r in log.splitlines() if "Instagram" in r or "Error" in r or "Reel non" in r]
            sys.exit("Lettura fallita:\n" + "\n".join(righe[-8:]))

        gh("run", "download", numero, "-R", REPO, "-n", "commenti", "-D", t)
        # Il file è cifrato e scade da solo in un giorno, ma non serve più: via subito.
        for a in json.loads(gh("api", f"repos/{REPO}/actions/runs/{numero}/artifacts"))["artifacts"]:
            gh("api", "-X", "DELETE", f"repos/{REPO}/actions/artifacts/{a['id']}")
        r = subprocess.run([openssl, "cms", "-decrypt", "-binary", "-inform", "DER", "-in", str(Path(t, "commenti.cms")),
                            "-inkey", chiave, "-recip", cert], check=True, capture_output=True)
        return json.loads(r.stdout.decode("utf-8"))


def riga(c, rientro=""):
    testo = (c.get("text") or "").replace("\n", " ")
    nome = c.get("username") or (c.get("from") or {}).get("username") or "(nome non disponibile)"
    return f"{rientro}{c.get('timestamp', '')[:16]}  @{nome}  [{c.get('like_count', 0)} mi piace]  {testo}"


def mostra(d):
    m, commenti = d["reel"], d["commenti"]
    risposte = sum(len(c["replies"]) for c in commenti)
    print(f"{m['permalink']}  uscito {m['timestamp'][:16]} (ora UTC), {m.get('like_count')} mi piace")
    print(f"{len(commenti)} commenti + {risposte} risposte (Instagram ne conta {m.get('comments_count')})\n")
    for c in sorted(commenti, key=lambda c: -(c.get("like_count") or 0)):
        mio = any(r.get("username") == PROFILO for r in c["replies"])
        print(riga(c) + ("" if mio or c.get("username") == PROFILO else "  << SENZA TUA RISPOSTA"))
        for r in sorted(c["replies"], key=lambda r: r.get("timestamp", "")):
            print(riga(r, "    ↳ "))


def main():
    a = argparse.ArgumentParser(description="Legge i commenti di un reel via API.")
    a.add_argument("--reel", default="", help="codice o link del reel (vuoto = l'ultimo uscito)")
    a.add_argument("--json", action="store_true", help="stampa i dati grezzi")
    a.add_argument("--su-github", nargs=2, metavar=("CERT", "USCITA"), help=argparse.SUPPRESS)
    arg = a.parse_args()
    trovato = re.search(r"/(?:p|reel|reels)/([\w-]+)", arg.reel)
    reel = trovato.group(1) if trovato else arg.reel.strip()
    if not re.fullmatch(r"[\w-]*", reel):
        sys.exit("Codice del reel non valido.")
    if arg.su_github:
        return su_github(reel, *arg.su_github)
    dati = scarica(reel)
    if arg.json:
        print(json.dumps(dati, ensure_ascii=False, indent=2))
    else:
        mostra(dati)


if __name__ == "__main__":
    main()
