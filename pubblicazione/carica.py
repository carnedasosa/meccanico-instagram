#!/usr/bin/env python3
"""Prepara la pubblicazione di @meccanico.spiega: mette in calendario i reel pronti.

Legge, nella cartella del progetto (quella sopra meccanico-instagram/):
  didascalia.txt                         la didascalia: {domanda} diventa la domanda del reel, il resto è fisso (regola 6 del format)
  video/NN-nome/pubblicazione.json       una scheda per reel, la scrive chi finisce il reel

Formato di pubblicazione.json (i percorsi sono relativi alla cartella del reel):
  {
    "quando": "2026-11-20T18:00",          # ora italiana; vuoto = non ancora in calendario
    "video": "03-abs.mp4",                 # il master finale (mai il -GIUNTA-LOOP)
    "copertina": "03-copertina.png",       # PNG o JPEG: il PNG viene convertito
    "meccanico_ok": false,                 # true dopo la revisione del meccanico (reel della routine automatica: revisione dopo l'uscita, dal 3/12/2026)
    "etichetta_ia": true,                  # facoltativo: dichiarazione IA di Instagram (default qui sotto)
    "domanda": "Perché devi premere la frizione?",  # prima riga della didascalia (sostituisce {domanda})
    "caption": "",                         # facoltativo: se vuoto si usa didascalia.txt
    "primo_commento": ""                   # facoltativo: serve il permesso instagram_business_manage_comments
  }

Un reel entra in calendario solo se: meccanico_ok è true, "quando" c'è, video e copertina esistono,
il video è H264/HEVC tra 3 s e 15 min. Gli altri vengono saltati con il motivo.
Per ogni reel pronto:
  - copia il video in pubblicazione/video/<cartella>.mp4 (ffmpeg: video invariato, audio AAC 128 kbps, moov all'inizio);
  - copia la copertina in pubblicazione/jpg/<cartella>-cover.jpg (converte il PNG in JPEG);
  - scrive la voce in pubblicazione/calendario.json (id = nome della cartella) e rigenera caption.md.
Si può rilanciare quante volte si vuole. I reel già in pubblicati.json non si toccano.

Uso (dalla cartella meccanico-instagram, su Windows con -X utf8):
  python -X utf8 pubblicazione/carica.py --dry-run     # solo rapporto, non copia e non scrive nulla
  python -X utf8 pubblicazione/carica.py               # copia e scrive (poi: git add, commit, push)
  python -X utf8 pubblicazione/carica.py --radice esempio   # prova con i dati FINTI di esempio/
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
VIDEO_OUT = HERE / "video"
JPG_OUT = HERE / "jpg"
CAL_OUT = HERE / "calendario.json"
CAP_OUT = HERE / "caption.md"
STATO = HERE / "pubblicati.json"

FUSO = "Europe/Rome"
MAX_MB = 95                 # GitHub rifiuta i file da 100 MiB in su
ETICHETTA_IA_DEFAULT = True # la voce è sintetica (Gemini TTS): Instagram mostra «Info IA». Si cambia per reel.


def carica_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))   # -sig: accetta anche i file salvati con il BOM (Blocco note, PowerShell)


def ffprobe(path):
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
             "-of", "json", str(path)], capture_output=True, text=True, timeout=60, check=True).stdout
        return json.loads(out)
    except Exception:
        return None


def tipo_immagine(path):
    testa = Path(path).read_bytes()[:8]
    if testa.startswith(b"\xff\xd8"):
        return "jpg"
    if testa.startswith(b"\x89PNG"):
        return "png"
    return "?"


def dentro(base, rel):
    """Il file rel dentro base, oppure None (niente percorsi che escono dalla cartella)."""
    if not rel:
        return None
    cand = (base / rel).resolve()
    return cand if cand.is_relative_to(base.resolve()) and cand.is_file() else None


def controlla_reel(cartella, didascalia, avvisi):
    """Ritorna (reel, None) se pronto, oppure (None, motivo)."""
    nome = cartella.name
    pj = cartella / "pubblicazione.json"
    if not pj.exists():
        return None, "manca pubblicazione.json"
    try:
        p = carica_json(pj)
    except Exception as e:
        return None, f"pubblicazione.json non valido: {e}"
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", nome):
        return None, f"nome di cartella non valido: {nome!r}"
    if p.get("meccanico_ok") is not True:
        return None, "manca la revisione del meccanico (meccanico_ok non è true)"
    quando = (p.get("quando") or "").strip()
    if not quando:
        return None, "nessuna data (\"quando\" vuoto)"
    try:
        datetime.fromisoformat(quando)
    except ValueError:
        return None, f"data non valida: {quando!r} (formato 2026-11-20T18:00)"

    testo = (p.get("caption") or "").strip()
    if not testo:
        domanda = (p.get("domanda") or "").strip()
        if "{domanda}" in didascalia and not domanda:
            return None, "manca \"domanda\" in pubblicazione.json (la prima riga della didascalia)"
        testo = didascalia.replace("{domanda}", domanda)
    if not testo:
        return None, "nessuna caption e didascalia.txt vuota o mancante"
    if len(testo) > 2200:
        return None, f"caption di {len(testo)} caratteri (massimo 2200)"
    if testo.count("#") > 30:
        return None, "più di 30 hashtag"

    if "GIUNTA-LOOP" in str(p.get("video", "")).upper():
        return None, "il video indicato è il controllo del loop (-GIUNTA-LOOP), non il reel"
    video = dentro(cartella, p.get("video"))
    if not video:
        return None, f"video non trovato ({p.get('video') or 'percorso mancante'})"
    if "PROVA" in video.name.upper():
        avvisi.append(f"{nome}: il video è ancora quello di prova ({video.name}). Se è il definitivo, rinominalo")
    cover = dentro(cartella, p.get("copertina"))
    if not cover:
        return None, f"copertina non trovata ({p.get('copertina') or 'percorso mancante'})"
    if tipo_immagine(cover) == "?":
        return None, "la copertina non è né JPEG né PNG"

    mb = video.stat().st_size / 1e6
    if mb > MAX_MB:
        return None, f"video di {mb:.0f} MB: GitHub rifiuta i file da 100 MiB in su"
    info = ffprobe(video)
    if info:
        flussi = {s["codec_type"]: s for s in info.get("streams", []) if "codec_type" in s}
        durata = float(info.get("format", {}).get("duration", 0) or 0)
        v = flussi.get("video", {})
        if v.get("codec_name") not in ("h264", "hevc"):
            return None, f"codec video {v.get('codec_name')}: Instagram vuole H264 o HEVC"
        if not 3 <= durata <= 900:
            return None, f"durata {durata:.1f} s: i reel via API vanno da 3 s a 15 minuti"
        if not 60 <= durata <= 100:
            avvisi.append(f"{nome}: durata {durata:.1f} s, il format chiede 70-95 s")
        if "audio" not in flussi:
            avvisi.append(f"{nome}: il video non ha audio")
        if (v.get("width"), v.get("height")) != (1080, 1920):
            avvisi.append(f"{nome}: formato {v.get('width')}x{v.get('height')}, i reel sono 1080x1920")
    else:
        avvisi.append(f"{nome}: ffprobe non disponibile o video illeggibile, durata e codec non controllati")
    ia = p.get("etichetta_ia", ETICHETTA_IA_DEFAULT)
    return {"id": nome, "video": video, "cover": cover, "quando": quando, "caption": testo,
            "etichetta_ia": bool(ia), "primo_commento": (p.get("primo_commento") or "").strip()}, None


def copia_video(src, dst, dry):
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return "già aggiornato"
    if dry:
        return "da copiare"
    ff = shutil.which("ffmpeg")
    if ff:
        r = subprocess.run([ff, "-y", "-v", "error", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", str(dst)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return "copiato con ffmpeg (AAC 128 kbps, faststart)"
        dst.unlink(missing_ok=True)
        print(f"   ffmpeg non è riuscito ({r.stderr.strip()[:200]}): copia semplice", file=sys.stderr)
    shutil.copy2(src, dst)
    return "copiato (copia semplice: controlla che il moov sia all'inizio e l'audio AAC)"


def copia_cover(src, dst, dry):
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return "già aggiornata"
    if dry:
        return "da copiare"
    if tipo_immagine(src) == "png":
        from PIL import Image
        Image.open(src).convert("RGB").save(dst, "JPEG", quality=92, optimize=True, progressive=True)
        return "convertita da PNG"
    shutil.copy2(src, dst)
    return "copiata"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="solo rapporto: non copia e non scrive")
    ap.add_argument("--radice", help="cartella del progetto (default: la cartella sopra meccanico-instagram)")
    args = ap.parse_args()

    radice = Path(args.radice).resolve() if args.radice else REPO.parent
    finto = "esempio" in radice.parts
    if finto:
        print("*** ATTENZIONE: dati d'esempio FINTI. Uso solo --dry-run con questi. ***")
        if not args.dry_run:
            sys.exit("Con i dati d'esempio si usa solo --dry-run.")
    did_path = radice / "didascalia.txt"
    didascalia = did_path.read_text(encoding="utf-8").strip() if did_path.exists() else ""
    tz = ZoneInfo(FUSO)
    pubblicati = carica_json(STATO) if STATO.exists() else {}
    esistente = {x["id"]: x for x in carica_json(CAL_OUT).get("post", [])} if CAL_OUT.exists() else {}

    avvisi, pronti, saltati, gia = [], [], [], []
    if not didascalia:
        avvisi.append(f"manca {did_path.name}: ogni reel ha bisogno della sua caption in pubblicazione.json")
    for cartella in sorted(d for d in (radice / "video").glob("*") if d.is_dir()):
        if cartella.name in pubblicati:
            gia.append(cartella.name)
            continue
        reel, motivo = controlla_reel(cartella, didascalia, avvisi)
        if motivo:
            saltati.append((cartella.name, motivo))
        else:
            pronti.append(reel)

    print(f"\nProgetto: {radice}\n")
    if args.dry_run:
        print("(prova: non copio e non scrivo nulla)\n")
    adesso = datetime.now(tz)
    nuove = []
    for r in sorted(pronti, key=lambda e: e["quando"]):
        v_out = VIDEO_OUT / f"{r['id']}.mp4"
        c_out = JPG_OUT / f"{r['id']}-cover.jpg"
        if not args.dry_run:
            VIDEO_OUT.mkdir(exist_ok=True)
            JPG_OUT.mkdir(exist_ok=True)
        rv = copia_video(r["video"], v_out, args.dry_run)
        rc = copia_cover(r["cover"], c_out, args.dry_run)
        if datetime.fromisoformat(r["quando"]).replace(tzinfo=tz) <= adesso:
            avvisi.append(f"{r['id']}: l'ora {r['quando']} è già passata, uscirebbe al primo giro dopo il push")
        print(f"PRONTO  {r['id']:<24} {r['quando']}  IA: {'sì' if r['etichetta_ia'] else 'no'}  video: {rv}; copertina: {rc}")
        nuove.append({"id": r["id"], "quando": r["quando"], "video": f"{r['id']}.mp4",
                      "copertina": f"{r['id']}-cover.jpg", "caption": r["caption"],
                      "etichetta_ia": r["etichetta_ia"], "primo_commento": r["primo_commento"]})
    for c in gia:
        print(f"GIÀ USCITO  {c}: non lo tocco")
    for nome, motivo in saltati:
        print(f"SALTATO {nome:<24} → {motivo}")
    for a in avvisi:
        print(f"AVVISO  {a}")
    print(f"\nRiassunto: {len(nuove)} pronti, {len(saltati)} saltati, {len(gia)} già usciti.")

    if args.dry_run:
        return
    # Tiene i reel già usciti, aggiunge o aggiorna quelli pronti. Quelli saltati escono dal calendario.
    voci = {k: v for k, v in esistente.items() if k in pubblicati}
    for n in nuove:
        voci[n["id"]] = n
    out = {"fuso_orario": FUSO, "post": sorted(voci.values(), key=lambda x: x["quando"])}
    CAL_OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    righe = ["# @meccanico.spiega: calendario e caption", "",
             "Generato da `pubblicazione/carica.py`: non modificarlo a mano, cambia `pubblicazione.json` del reel e rilancia.", "",
             "| Quando | Reel | Stato |", "|---|---|---|"]
    for x in out["post"]:
        righe.append(f"| {x['quando']} | {x['id']} | {'pubblicato' if x['id'] in pubblicati else 'in calendario'} |")
    for x in out["post"]:
        righe += ["", f"## {x['id']}", "", "```", x["caption"], "```"]
        if x.get("primo_commento"):
            righe += ["", "Primo commento:", "", "```", x["primo_commento"], "```"]
    CAP_OUT.write_text("\n".join(righe) + "\n", encoding="utf-8")
    print(f"Scritti {CAL_OUT.relative_to(REPO)} e {CAP_OUT.relative_to(REPO)}. Ora: git add, commit e push.")


if __name__ == "__main__":
    main()
