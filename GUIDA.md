# @meccanico.spiega: pubblicazione automatica su Instagram

Preparata il 17/11/2026. Stesso metodo di Wine Life, @glispiegoni e Il Conto (copiato da `serie-documentario/il-conto-instagram`): un repository GitHub **pubblico** con video, copertine e calendario; GitHub Actions ogni 30 minuti pubblica via API i reel arrivati alla loro ora; un'attività di Windows fa da riserva, perché il cron di GitHub in pratica gira ogni 4-8 ore.

(@lino.cedolino usa un altro sistema, che gira sul PC: `PROFILO-TIKTOK-2/automazione`. Qui non c'entra.)

**Stato al 3/12/2026:** repository creato, token salvato e controllato (valido per @meccanico.spiega), **workflow acceso**. Il calendario è vuoto, quindi non esce niente finché un reel non ha `meccanico_ok: true` e una data. I reel escono alle **16:00** (nella scheda `"quando": "AAAA-MM-GGT16:00"`). Token generato il 3/12/2026: **rinnovalo entro il 25/01/2027**. Attività di Windows create e provate il 3/12.

## Mappa

```
pubblicazione/
  carica.py          legge ../video/NN-nome/pubblicazione.json e ../didascalia.txt, mette in calendario i reel pronti
  publish.py         pubblica i reel arrivati alla loro ora (--due), --post ID, --check, --token, --dry-run
  imposta_token.py   salva il token nei Secrets del repo senza mostrarlo (accetta solo @meccanico.spiega)
  insights.py        numeri del profilo per il pannello social (non pubblica)
  commenti.py        legge i commenti di un reel via API (solo lettura, si lancia dal PC)
  calendario.json    il calendario (lo scrive carica.py)
  caption.md         lo stesso calendario in chiaro (lo scrive carica.py)
  pubblicati.json    i reel già usciti (lo scrive il bot: niente esce due volte)
  video/  jpg/       i file che Instagram scarica da raw.githubusercontent.com
esempio/             dati FINTI per provare carica.py
.github/workflows/pubblica.yml   il giro (cron ai minuti 7 e 37)
.github/workflows/commenti.yml   la lettura dei commenti (solo a mano, la lancia commenti.py)
windows/giro.ps1     riserva su Windows: lancia il giro e apre una finestra se fallisce
```

## La scheda di ogni reel

Ogni cartella `video/NN-nome/` ha un `pubblicazione.json`:

```json
{
  "quando": "2026-11-20T18:00",
  "video": "03-abs-FINALE.mp4",
  "copertina": "03-copertina.png",
  "meccanico_ok": false,
  "etichetta_ia": true,
  "domanda": "Perché devi premere la frizione?",
  "caption": "",
  "primo_commento": ""
}
```

- **`meccanico_ok`**: finché non è `true`, il reel **non entra in calendario**. Va messo `true` solo dopo la revisione del meccanico (regola del progetto), tranne che per i reel della produzione automatica: dal 3/12/2026, per decisione dell'utente, la routine lo mette `true` da sola e il meccanico rivede il reel dopo l'uscita (campo `revisione_meccanico`, ignorato da `carica.py`; procedura in `../PRODUZIONE-AUTOMATICA.md`).
- **`quando`**: ora italiana. Vuoto = non in calendario.
- **`video`**: il master finale. Dopo l'approvazione si rinomina da `-PROVA.mp4` a `-FINALE.mp4` (`video/LEGGIMI.md`) e si aggiorna qui. Il `-GIUNTA-LOOP.mp4` viene rifiutato; un nome con `PROVA` dà solo un avviso.
- **`domanda`**: la prima riga della didascalia, cioè l'hook del reel scritto come domanda. **Obbligatoria** dal 22/12/2026: senza, `carica.py` salta il reel.
- **`caption`**: vuota = si usa `didascalia.txt`, dove `{domanda}` viene sostituito con la domanda del reel e il resto è uguale per tutti (versione scelta dall'utente il 22/12/2026). Se la riempi, vale quella e la domanda non serve.
- **`etichetta_ia`**: impostata a `true` di default perché la voce è sintetica (Gemini TTS), come per Lino e Il Conto: Instagram mostra «Info IA». È una scelta tua: con `false` il parametro non viene mandato.
- **`primo_commento`**: facoltativo, serve il permesso `instagram_business_manage_comments`.

## Il flusso per ogni reel

1. Il meccanico ha approvato: nella scheda `meccanico_ok: true` e la data in `quando`.
2. Prova a secco, dalla cartella `meccanico-instagram`:

```bash
python -X utf8 pubblicazione/carica.py --dry-run
```

3. Se dice PRONTO: `python -X utf8 pubblicazione/carica.py`, poi `git add -A`, commit e push. **Dal push il reel esce da solo alla sua ora.**

Attenzione: il repo è pubblico, quindi un video è visibile su GitHub dal push, prima dell'uscita.

## Cosa devi fare tu, una volta sola

### 1. Profilo professionale
App Instagram → Impostazioni e attività → Tipo di account e strumenti → **Passa a un account professionale** → Creator. Senza, l'API non funziona. Non serve una Pagina Facebook.

### 2. Tester nell'app Meta «wine-life»
1. developers.facebook.com → app **«wine-life»** → **Casi d'uso** → **Personalizza** → **Configurazione dell'API con Instagram Login**.
2. Nel riquadro «Genera i token d'accesso» → **Aggiungi account** → entra con @meccanico.spiega.
3. Nell'app Instagram di @meccanico.spiega accetta l'invito: Impostazioni → App e siti web → **Inviti tester**. Se non compare, nella scheda **Ruoli** dell'app controlla che sia di tipo «Instagram Tester» e reinvialo (con Il Conto è servito, perché l'invito era partito prima del passaggio a professionale).

### 3. Il repository (lo crea Claude quando dai il via)

Da fare **subito prima del token**: senza token ogni giro su GitHub risulta rosso (il passo dei numeri si ferma con «Manca IG_ACCESS_TOKEN»). Per questo il workflow si spegne appena creato il repo e si riaccende dopo il token.

```bash
gh repo create carnedasosa/meccanico-instagram --public --source=. --push
gh workflow disable pubblica.yml -R carnedasosa/meccanico-instagram
```

### 4. Il token
1. Nel pannello: **Genera token** accanto a meccanico.spiega. **Non incollarlo in chat né in nessun file.**
2. Nella cartella `meccanico-instagram`:

```bash
python pubblicazione/imposta_token.py
```

Poi riaccendi il workflow:

```bash
gh workflow enable pubblica.yml -R carnedasosa/meccanico-instagram
```

Il token dura **60 giorni**: segnati la scadenza. Meta a volte lo invalida prima (errore 190): si rigenera e si rilancia lo stesso script.

### 5. Verifica finale (non pubblica niente)
Con almeno un reel in calendario e il token salvato:

```bash
gh workflow run pubblica.yml -R carnedasosa/meccanico-instagram -f post=03-abs -f verifica=true
```

Instagram scarica il video, risponde `FINISHED`, ma non lo pubblica.

## Riserva su Windows (attiva dal 3/12/2026)
Due attività lanciano `windows/giro.ps1`, che avvia il giro su GitHub e **apre una finestra «Meccanico Spiega» se fallisce**:

- **«Meccanico - pubblica reel»**, ogni giorno alle **16:05 e 16:35**: pubblica solo il reel già arrivato alla sua ora; `pubblicati.json` impedisce che esca due volte.
- **«Meccanico - controlla token»**, ogni giorno alle **9:30**: controlla solo il token. Se compare la finestra, hai tempo fino alle 16:00 per rigenerarlo.

Il PC deve essere acceso, con la tua sessione aperta; altrimenti le attività partono appena rientri. Storico in `%LOCALAPPDATA%\meccanico-giro.log`. Se cambi l'ora dei reel, cambia anche l'ora delle attività; se sposti la cartella, vanno ricreate. Per toglierle:

```powershell
Unregister-ScheduledTask -TaskName "Meccanico - pubblica reel"
Unregister-ScheduledTask -TaskName "Meccanico - controlla token"
```

## Leggere i commenti (dal 18/12/2026)
Si leggono con la chiamata a Instagram, **non aprendo Chrome**:

```powershell
python -X utf8 pubblicazione/commenti.py
```

Senza altro legge l'ultimo reel uscito; per un altro reel si aggiunge `--reel` con il codice o il link. Mostra commenti, risposte, mi piace e segna quelli «SENZA TUA RISPOSTA». Non scrive niente su Instagram.

Il token sta solo nei Secrets, quindi la lettura la fa GitHub. Il repo è pubblico: i commenti escono cifrati con una chiave usa e getta creata sul PC, e il file viene cancellato da GitHub appena scaricato.

## Fermare tutto
- `gh workflow disable pubblica.yml -R carnedasosa/meccanico-instagram` (riaccendere: `enable`).
- Un reel da non far uscire: `meccanico_ok: false` o `quando` vuoto nella scheda, poi rilancia `carica.py` e fai push.

## Regole
- Il token non va mai in chat, nei file o nei commit: solo nei Secrets, tramite `imposta_token.py`.
- Commit con l'email noreply `170640320+carnedasosa@users.noreply.github.com` (già impostata in questa cartella).
- Claude chiede prima di: pubblicare subito un reel, cancellarne uno dal calendario, cambiare l'ora di uno già in calendario.
