# TikTok e YouTube Shorts in automatico

Preparata il 22/12/2026. **Stato: costruita e provata con un Buffer finto, SPENTA.** Mancano gli account, la chiave e la prova vera (sotto).

## Come funziona
I reel sono gli stessi di Instagram, con lo stesso calendario. GitHub consegna a **Buffer** i video delle 24 ore successive, e Buffer li pubblica all'ora giusta, anche a PC spento. Instagram resta sul suo sistema: se Buffer si ferma, Instagram continua.

- **Reel nuovi:** stessa ora di Instagram (16:00).
- **Due video al giorno** (deciso dall'utente il 22/12/2026) finché non si è recuperato tutto Instagram: alle 12:30 un reel già uscito, alle 16:00 quello nuovo. Se quel giorno non c'è un reel nuovo, alle 16:00 ne esce un altro già uscito. Si parte dal più visto (la frizione). Finito il recupero, resta solo il reel nuovo.
- **YouTube, un video al giorno alle 16:00** (dal 23/12/2026): il piano gratuito di Buffer accetta [uno Short ogni 24 ore per canale](https://support.buffer.com/en-us/articles/temporary-youtube-shorts-limits-Ao73PFhXaG) (3 a pagamento) e rifiuta gli altri. Il limite è temporaneo. I video caricati a mano da YouTube Studio non contano; vanno segnati in `pubblicazione/pubblicati_social.json` con stato `sent`, altrimenti escono due volte.
- **Testo:** `pubblicazione/didascalia_social.txt`, uguale a quello di Instagram ma senza @. La prima riga è la domanda del reel, che su YouTube fa anche da titolo.
- **Etichetta IA:** come su Instagram (`etichetta_ia` nella scheda).
- **Copertina:** Buffer non accetta le nostre. TikTok usa il fotogramma a 1,5 secondi, YouTube ne sceglie uno.

## Perché Buffer
- **TikTok** non approva le app fatte per caricare video sul proprio profilo, e senza approvazione i video restano privati ([regole, lette il 22/12/2026](https://developers.tiktok.com/doc/content-sharing-guidelines)). Serve quindi un servizio già approvato.
- **YouTube** si potrebbe fare anche da soli, ma con Buffer basta una chiave per tutti e due.
- Il **piano gratuito** ha 3 canali, 10 post in coda per canale e l'API ([prezzi](https://buffer.com/pricing)). A noi ne servono circa 2 in coda. L'alternativa Upload-Post include TikTok solo a pagamento (24 $ al mese).

## Cosa devi fare tu, una volta sola
1. **Crea i due profili**, se non ci sono: TikTok e un canale YouTube. Per YouTube conviene un **canale nuovo dentro il tuo account Google** (youtube.com/channel_switcher → Crea un canale), non quello personale: nome e cronologia restano separati. Quando colleghi Buffer scegli quel canale. Usa il nome **meccanico.spiega**, perché la firma @MECCANICO.SPIEGA è dentro ogni video. Il profilo TikTok deve essere **pubblico**.
2. **Crea un account su buffer.com**, piano Free, e collega i due profili.
3. **Crea la chiave:** publish.buffer.com/settings/api. Attiva i permessi account:read, posts:read, posts:write, **assets:read e assets:write** (senza gli ultimi due i video non si caricano). Se chiede una scadenza, scegli la più lunga e segnatela.
4. **Salva la chiave** dalla cartella `meccanico-instagram`. **Mai in chat né nei file.**

```powershell
python -X utf8 pubblicazione/imposta_buffer.py
```

Lo script mostra i canali trovati e chiede se sono quelli del meccanico.

## Prova vera, senza pubblicare
Dopo il push dei file e con la chiave salvata. Crea una **bozza** in Buffer per ogni canale:

```powershell
gh workflow run social.yml -R carnedasosa/meccanico-instagram -f cosa=prova -f reel=11-frizione
```

Guarda le bozze su Buffer, poi cancellale.

## Accendere e spegnere
In `pubblicazione/social.json`, per ogni piattaforma, `"dal"` è il giorno di partenza (`"2026-12-27"`). Vuoto = spenta. Poi commit e push. Le due piattaforme sono indipendenti.

Per vedere prima cosa uscirebbe:

```powershell
python -X utf8 pubblicazione/altri_social.py --piano 7
```

- `"orari_recupero"`: i posti della giornata (due orari = due video al giorno in tutto); lista vuota = niente recupero.
- `"escludi"`: reel da non portare, per esempio `["09-freni"]`.
- `"titoli"`: titolo dei reel la cui caption non comincia con una domanda.

## Attenzione
- **Un reel tolto o spostato nel calendario** può essere già stato consegnato a Buffer (fino a 24 ore prima): va tolto o spostato **anche lì**.
- **TikTok personale o Business:** la [pagina TikTok di Buffer](https://buffer.com/tiktok) dice che vanno bene tutti e due, la pagina dei prezzi cita solo i profili Business per l'uscita automatica. Si parte col personale. Se Buffer lo rifiuta, si passa a Business dalle impostazioni di TikTok (gratis, ma i Business sono esclusi dal [programma a pagamento per i creator](https://support.tiktok.com/it/business-and-creator/creator-rewards-program/creator-rewards-program)).

## Se qualcosa va storto
Il giro «TikTok e YouTube» su GitHub diventa rosso e dice cosa è successo. Esiti e link sono in `pubblicazione/pubblicati_social.json`.
- **Canale scollegato:** ricollegalo su publish.buffer.com; il giro dopo riparte da solo.
- **Un video non pubblicato:** guarda prima il motivo e controlla sul profilo che non sia uscito, poi

```powershell
gh workflow run social.yml -R carnedasosa/meccanico-instagram -f cosa=riprova -f reel=NN-nome
```

- **Fermare tutto:** `gh workflow disable social.yml -R carnedasosa/meccanico-instagram`, e svuota la coda in Buffer.
