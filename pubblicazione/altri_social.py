#!/usr/bin/env python3
"""Porta i reel di @meccanico.spiega su TikTok e YouTube Shorts tramite Buffer.

Non tocca Instagram: legge calendario.json e pubblicati.json, scrive solo pubblicati_social.json.
Ogni giro consegna a Buffer i video delle prossime 24 ore, con l'ora di uscita: a pubblicare
all'ora giusta è Buffer, quindi i ritardi del cron di GitHub non contano.
Regolazioni in social.json, testo in didascalia_social.txt, guida in ../GUIDA-TIKTOK-YOUTUBE.md.

Variabili d'ambiente (non servono con --piano):
  BUFFER_API_KEY, BUFFER_ORG_ID, BUFFER_TIKTOK_ID, BUFFER_YOUTUBE_ID   (le salva imposta_buffer.py)

Uso:
  python altri_social.py --piano 7       # cosa uscirebbe nei prossimi 7 giorni, senza rete
  python altri_social.py --controlla     # la chiave e i canali funzionano? Non pubblica
  python altri_social.py --prova ID      # carica il reel come BOZZA in Buffer, non pubblica
  python altri_social.py --giro          # quello che fa GitHub: aggiorna gli esiti e programma
  python altri_social.py --riprova ID    # dimentica gli invii falliti di quel reel, così il giro li rifà
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
STATO = HERE / "pubblicati_social.json"
API = "https://api.buffer.com"
CARICA = "https://uploads.buffer.com/uploads"
PIATTAFORME = ("tiktok", "youtube")
ORIZZONTE = timedelta(hours=24)
MARGINE = timedelta(minutes=10)
CATEGORIA_YOUTUBE = "2"      # Autos & Vehicles
COPERTINA_TIKTOK_MS = 1500   # Buffer non accetta copertine nostre: si sceglie un fotogramma dell'hook


class Errore(Exception):
    pass


def leggi(nome, vuoto=None):
    f = HERE / nome
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else vuoto


def salva(stato):
    STATO.write_text(json.dumps(stato, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------- Buffer ----------

def richiesta(url, dati, intestazioni, attesa):
    chiave = os.environ["BUFFER_API_KEY"]
    req = urllib.request.Request(url, data=dati, method="POST", headers={
        "Authorization": f"Bearer {chiave}", "User-Agent": "reel-publisher/1.0", **intestazioni})
    try:
        with urllib.request.urlopen(req, timeout=attesa) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        corpo = e.read().decode(errors="replace")[:300].replace(chiave, "[chiave]")
        raise Errore(f"Buffer ha risposto {e.code}: {corpo}")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise Errore(f"Buffer non raggiungibile o risposta non leggibile: {e}")


def graphql(query, **variabili):
    r = richiesta(API, json.dumps({"query": query, "variables": variabili}).encode(),
                  {"Content-Type": "application/json"}, 60)
    if r.get("errors"):
        raise Errore("Buffer: " + "; ".join(str(e.get("message")) for e in r["errors"])[:300])
    return r["data"]


def canali(org):
    q = """query($org: OrganizationId!) { channels(input: {organizationId: $org}) {
             id name displayName service isDisconnected isLocked } }"""
    return graphql(q, org=org)["channels"]


def carica_video(percorso):
    def b64(s):
        return base64.b64encode(s.encode()).decode()
    dati = percorso.read_bytes()
    r = richiesta(CARICA, dati, {
        "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(dati)),
        "Upload-Metadata": f"filename {b64(percorso.name)},organizationId {b64(os.environ['BUFFER_ORG_ID'])}"}, 600)
    if r.get("status") != "ready":
        raise Errore(f"video caricato ma in stato {r.get('status')}")
    return r["id"]


def cerca_post(canale, testo):
    """Un post vivo con lo stesso testo già su Buffer (giro precedente interrotto prima di salvare lo stato).

    L'API non ha una chiave contro i doppioni: senza questo controllo un video potrebbe uscire due volte.
    """
    q = """query($org: OrganizationId!, $c: [ChannelId!], $da: DateTime, $dopo: String) {
             posts(first: 50, after: $dopo, input: {organizationId: $org, filter: {channelIds: $c, startDate: $da}}) {
               edges { node { id text status dueAt } } pageInfo { hasNextPage endCursor } } }"""
    da = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    dopo = None
    while True:
        r = graphql(q, org=os.environ["BUFFER_ORG_ID"], c=[canale], da=da, dopo=dopo)["posts"]
        for e in r["edges"] or []:
            n = e["node"]
            if (n["text"] or "").strip() == testo.strip() and n["status"] in ("scheduled", "sending", "sent"):
                return n
        if not r["pageInfo"]["hasNextPage"]:
            return None
        dopo = r["pageInfo"]["endCursor"]


def crea_post(piattaforma, canale, reel, asset, quando=None):
    """quando = datetime; None = bozza, che Buffer non pubblica."""
    video = {"id": asset}
    if piattaforma == "tiktok":
        video["metadata"] = {"thumbnailOffset": COPERTINA_TIKTOK_MS}
        meta = {"tiktok": {"isAiGenerated": reel["ia"]}}
    else:
        meta = {"youtube": {"title": reel["titolo"], "categoryId": CATEGORIA_YOUTUBE, "privacy": "public",
                            "type": "short", "madeForKids": False, "isAiGenerated": reel["ia"]}}
    dati = {"channelId": canale, "text": reel["testo"], "schedulingType": "automatic",
            "assets": [{"video": video}], "metadata": meta}
    if quando:
        dati |= {"mode": "customScheduled",
                 "dueAt": quando.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    else:
        dati |= {"mode": "addToQueue", "saveToDraft": True}
    q = """mutation($i: CreatePostInput!) { createPost(input: $i) {
             ... on PostActionSuccess { post { id status } } ... on MutationError { message } } }"""
    r = graphql(q, i=dati)["createPost"]
    if not r.get("post"):
        raise Errore(f"Buffer ha rifiutato il post: {r.get('message')}")
    return r["post"]["id"]


def leggi_post(post_id):
    q = """query($id: PostId!) { post(input: {id: $id}) { status externalLink error { message } } }"""
    return graphql(q, id=post_id)["post"]


# ---------- cosa esce e quando ----------

def prepara(post, cfg):
    """Titolo e testo del reel. Il titolo è in social.json, oppure la prima riga della caption (la domanda)."""
    titolo = cfg["titoli"].get(post["id"])
    if not titolo:
        riga = post["caption"].strip().splitlines()[0]
        titolo = re.sub(r"^[^\w«\"+]+", "", riga).strip()
        if not titolo.endswith("?"):
            raise Errore(f"{post['id']}: la caption non comincia con una domanda, aggiungi il titolo in social.json")
    if len(titolo) > 100 or "<" in titolo or ">" in titolo:
        raise Errore(f"{post['id']}: titolo non valido per YouTube (massimo 100 caratteri, senza < e >)")
    testo = (HERE / "didascalia_social.txt").read_text(encoding="utf-8").strip().replace("{domanda}", titolo)
    return {"titolo": titolo, "testo": testo, "ia": bool(post.get("etichetta_ia", True))}


def visualizzazioni(usciti):
    per_media = {p["media_id"]: p.get("visualizzazioni") or 0 for p in (leggi("insights.json") or {}).get("post", [])}
    return {k: per_media.get(v.get("media_id"), 0) for k, v in usciti.items()}


def da_programmare(cfg, imp, cal, usciti, fatti, adesso):
    """[(id, ora di uscita)] per una piattaforma nelle prossime 24 ore. Pura: niente rete, niente file."""
    if not imp.get("dal"):
        return []
    tz = adesso.tzinfo
    dal = date.fromisoformat(imp["dal"])
    liberi = [p for p in cal if p["id"] not in fatti and p["id"] not in cfg["escludi"]]
    ora = {p["id"]: datetime.fromisoformat(p["quando"]).replace(tzinfo=tz) for p in liberi}
    esce = []

    nuovi = sorted((p for p in liberi if ora[p["id"]].date() >= dal), key=lambda p: ora[p["id"]])
    in_ritardo = [p for p in nuovi if ora[p["id"]] < adesso + MARGINE]
    for p in in_ritardo[:1]:     # uno per giro: gli arretrati non escono tutti insieme
        esce.append((p["id"], adesso + MARGINE))
    esce += [(p["id"], ora[p["id"]]) for p in nuovi if adesso + MARGINE <= ora[p["id"]] <= adesso + ORIZZONTE]

    # I posti della giornata rimasti liberi vanno ai reel già usciti, finché ce ne sono.
    orari = imp.get("orari_recupero") or []
    viste = visualizzazioni(usciti)
    vecchi = sorted((p for p in liberi if ora[p["id"]].date() < dal and p["id"] in usciti),
                    key=lambda p: (-viste.get(p["id"], 0), p["quando"]))
    impegni = [datetime.fromisoformat(v["quando"]) for v in fatti.values()] + [q for _, q in esce]
    impegni += [ora[p["id"]] for p in nuovi if ora[p["id"]] > adesso + ORIZZONTE]
    for giorno in (adesso.date(), adesso.date() + timedelta(days=1)):
        for n, orario in enumerate(orari):
            posto = datetime.combine(giorno, time.fromisoformat(orario), tz)
            # Dal secondo posto in poi si decide più tardi: potrebbe ancora arrivare un reel nuovo per quel giorno.
            limite = ORIZZONTE if n == 0 else ORIZZONTE / 2
            pieno = sum(q.date() == giorno for q in impegni) >= len(orari)
            if vecchi and giorno >= dal and adesso + MARGINE <= posto <= adesso + limite \
                    and not pieno and posto not in impegni:
                esce.append((vecchi.pop(0)["id"], posto))
                impegni.append(posto)
    return sorted(esce, key=lambda x: x[1])


def voce(post_id, quando, recupero, stato="scheduled"):
    return {"post_id": post_id, "quando": quando.isoformat(timespec="minutes"), "recupero": recupero, "stato": stato}


def aggiorna_esiti(stato, adesso):
    """Chiede a Buffer com'è andata. Ritorna i problemi nuovi (ognuno segnalato una volta sola)."""
    problemi = []
    for piattaforma in PIATTAFORME:
        for rid, v in stato.get(piattaforma, {}).items():
            if v["stato"] in ("sent", "error") or datetime.fromisoformat(v["quando"]) > adesso:
                continue
            try:
                p = leggi_post(v["post_id"])
            except Errore as e:
                problemi.append(f"{piattaforma} {rid}: non riesco a leggere l'esito ({e})")
                continue
            if not p:
                problemi.append(f"{piattaforma} {rid}: il post non è più su Buffer")
                v["stato"] = "error"
                continue
            v["stato"] = p["status"]
            if p.get("externalLink"):
                v["link"] = p["externalLink"]
            if p["status"] == "error":
                v["errore"] = (p.get("error") or {}).get("message", "sconosciuto")
                problemi.append(f"{piattaforma} {rid}: NON pubblicato: {v['errore']}")
            print(f"{piattaforma} {rid}: {v['stato']} {v.get('link', '')}")
    return problemi


# ---------- comandi ----------

def richiedi_variabili(piattaforme):
    mancanti = [v for v in ["BUFFER_API_KEY", "BUFFER_ORG_ID"] + [f"BUFFER_{p.upper()}_ID" for p in piattaforme]
                if not os.environ.get(v)]
    if mancanti:
        sys.exit("Mancano: " + ", ".join(mancanti) + ". Lancia pubblicazione/imposta_buffer.py")


def canale_di(p):
    return os.environ[f"BUFFER_{p.upper()}_ID"]


def controlla(piattaforme):
    """Ritorna {piattaforma: problema} per i canali che non possono pubblicare."""
    visti = {c["id"]: c for c in canali(os.environ["BUFFER_ORG_ID"])}
    rotti = {}
    for p in piattaforme:
        c = visti.get(canale_di(p))
        if not c or c["service"] != p:
            rotti[p] = "canale non trovato in Buffer"
        elif c["isDisconnected"] or c["isLocked"]:
            rotti[p] = "canale scollegato o bloccato: ricollegalo su publish.buffer.com"
        else:
            print(f"{p}: ok ({c['displayName'] or c['name']})")
    return rotti


def giro(cfg, cal, usciti, tz):
    accese = [p for p in PIATTAFORME if cfg[p].get("dal")]
    if not accese:
        print("TikTok e YouTube sono spenti (\"dal\" vuoto in social.json).")
        return
    richiedi_variabili(accese)
    adesso = datetime.now(tz)
    stato = leggi(STATO.name, {})
    problemi = aggiorna_esiti(stato, adesso)
    salva(stato)
    rotti = controlla(accese)
    problemi += [f"{p}: {m}" for p, m in rotti.items()]
    per_id = {p["id"]: p for p in cal}
    asset = {}      # lo stesso video serve a tutte e due le piattaforme: si carica una volta
    for p in accese:
        if p in rotti:
            continue
        fatti = stato.setdefault(p, {})
        for rid, quando in da_programmare(cfg, cfg[p], cal, usciti, fatti, adesso):
            recupero = per_id[rid]["quando"][:10] < cfg[p]["dal"]
            try:
                reel = prepara(per_id[rid], cfg)
                gia = cerca_post(canale_di(p), reel["testo"])
                if gia:
                    print(f"{p} {rid}: era già su Buffer, non lo rimando")
                    if gia.get("dueAt"):
                        quando = datetime.fromisoformat(gia["dueAt"].replace("Z", "+00:00")).astimezone(tz)
                    fatti[rid] = voce(gia["id"], quando, recupero, gia["status"])
                else:
                    if rid not in asset:
                        asset[rid] = carica_video(HERE / "video" / per_id[rid]["video"])
                    fatti[rid] = voce(crea_post(p, canale_di(p), reel, asset[rid], quando), quando, recupero)
                    print(f"{p} {rid}: programmato per {quando:%d/%m %H:%M}")
                salva(stato)
            except (Errore, OSError) as e:
                problemi.append(f"{p} {rid}: {e}")
    if problemi:
        sys.exit("PROBLEMI:\n- " + "\n- ".join(problemi))


def piano(cfg, cal, usciti, tz, giorni):
    """Simula i giri dei prossimi giorni. Dove 'dal' è vuoto finge un avvio da domani."""
    adesso = datetime.now(tz)
    for p in PIATTAFORME:
        imp = dict(cfg[p])
        nota = ""
        if not imp.get("dal"):
            imp["dal"] = (adesso.date() + timedelta(days=1)).isoformat()
            nota = " (SPENTO: simulazione come se partisse domani)"
        print(f"\n{p.upper()}{nota}")
        fatti = dict((leggi(STATO.name, {})).get(p, {}))
        finti = dict(usciti)
        for ore in range(0, giorni * 24, 4):
            t = adesso + timedelta(hours=ore)
            finti = {x["id"]: {} for x in cal if datetime.fromisoformat(x["quando"]).replace(tzinfo=tz) <= t} | finti
            for rid, quando in da_programmare(cfg, imp, cal, finti, fatti, t):
                post = next(x for x in cal if x["id"] == rid)
                rec = post["quando"][:10] < imp["dal"]
                fatti[rid] = voce("finto", quando, rec)
                print(f"  {quando:%d/%m %H:%M}  {'recupero' if rec else 'nuovo   '}  {rid:<22} {prepara(post, cfg)['titolo']}")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--giro", action="store_true")
    g.add_argument("--controlla", action="store_true")
    g.add_argument("--piano", type=int, metavar="GIORNI")
    g.add_argument("--prova", metavar="ID")
    g.add_argument("--riprova", metavar="ID")
    a = ap.parse_args()
    cfg, c = leggi("social.json"), leggi("calendario.json")
    cal, usciti, tz = c["post"], leggi("pubblicati.json", {}), ZoneInfo(c["fuso_orario"])
    try:
        if a.piano:
            piano(cfg, cal, usciti, tz, a.piano)
        elif a.giro:
            giro(cfg, cal, usciti, tz)
        elif a.riprova:
            stato = leggi(STATO.name, {})
            tolti = [p for p in PIATTAFORME if stato.get(p, {}).get(a.riprova, {}).get("stato") == "error"]
            for p in tolti:
                del stato[p][a.riprova]
            salva(stato)
            print(f"{a.riprova}: " + (f"si riprova su {', '.join(tolti)}" if tolti else "nessun invio fallito"))
        else:
            presenti = [p for p in PIATTAFORME if os.environ.get(f"BUFFER_{p.upper()}_ID")] or list(PIATTAFORME)
            richiedi_variabili(presenti)
            rotti = controlla(presenti)
            if rotti:
                sys.exit("; ".join(f"{p}: {m}" for p, m in rotti.items()))
            if a.prova:
                post = next((x for x in cal if x["id"] == a.prova), None)
                if not post:
                    sys.exit(f"{a.prova} non è in calendario")
                reel = prepara(post, cfg)
                asset = carica_video(HERE / "video" / post["video"])
                for p in presenti:
                    crea_post(p, canale_di(p), reel, asset)
                    print(f"{p}: bozza creata in Buffer, NON pubblicata")
    except Errore as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
