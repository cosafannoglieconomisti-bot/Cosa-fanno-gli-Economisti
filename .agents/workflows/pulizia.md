---
description: Workflow /pulizia — watermark: lungo blurring delogo, Short crop+scale, titolo slide se errato, trim NLM-outro-only (no voice cut), short, metadata
---

Post-processing di video + infografica NotebookLM. **Non** fa upload né cleanup finale (quello è `/upload`).

## Checklist long

1. Pipeline attiva (`/paper` + copertina approvata).
2. Input in `~/Downloads`: `*_raw.mp4` + infografica.
3. Pulizia del lungo (non usare `video_cleaner.py` così com'è: applica ancora il fill solido):
   - **Watermark**: sul video LUNGO sempre blurring (`delogo`) stretto sul solo watermark; mai riquadro solido, mai crop/scale. Box misurato sul raw (mediana di molti fotogrammi). Negli ultimi video pubblicati (sprechi v3 15/11, turnout 19/11, empatia 26/11) il badge era nella stessa posizione e si è usato `delogo=x=1155:y=697:w=120:h=16`.
   - **Titolo slide iniziale**: se il titolo mostrato da NotebookLM non è quello approvato, sostituirlo scrivendo sopra il titolo esatto (Instrument Serif Regular 84 px, stroke 1,4–1,6, nero, una riga centrata sulla baseline del titolo vecchio; sfondo a griglia ricostruito; overlay solo per la durata della slide). Metodo e script: `title_build.py` di turnout 19/11 e empatia 26/11.
   - **Trim outro (2026-10-07)**: tagliare **SOLO** i frame del bumper/logo NotebookLM; **mai** la voce di chiusura; preferire sotto-taglio; RMS solo fallback. Ispezionare coda audio/frame (anche 3.25s può essere troppo).
   - Infografica: `clean_infographic.py` → `infografica_cleaned.png`.
   - Whisper IT + traduzioni EN/ES/FR/DE in `international/`.
   - `video_metadata.md` con **tag specifici di contenuto**. Vietati generici canale/journal-as-hashtag. **Non** lasciare che `video_processor.py` sovrascriva il testo approvato: backup e ripristino obbligatori.
4. Gate: se rigeneri l’infografica, fai approvare a Marco prima di procedere.

## Checklist short (default 1/paper)

1. Input: `{clean_title}_short1_raw.mp4` in Downloads (da `/produzione --with-short`, nlm≥0.11.7).
2. Pulizia Short/Reel **non** con fill solido e **non** con delogo: crop leggero + scale lanczos a 720x1280 per avere schermo pieno senza bande e senza watermark (approvato da Marco 15/11/2026). Misurare sul raw cornice/filetti e posizione del badge, poi crop 9:16 (es. sprechi: 676x1202@(22,30); turnout: 668x1188@(26,38)) e trim solo outro NLM, voce di chiusura intatta.
3. Output: `{clean_title}_short1_cleaned.mp4` + `Cleaned/[Titolo]/shorts/international/`.
4. Tracking nested: `shorts[{angle, status: Cleaned, …}]` sotto la riga long.

```bash
# Esempio lungo (delogo + eventuale overlay titolo + trim), non ./workflow pulizia se lo script fa ancora fill solido.
# Esempio short:
ffmpeg -i short1_raw.mp4 -vf "crop=668:1188:26:26,scale=720:1280:flags=lanczos" -t <cut> -c:v libx264 -pix_fmt yuv420p -c:a copy short1_cleaned.mp4
```

## File Python
1. `Execution/enea/video_processor.py`
2. `Execution/enea/video_cleaner.py` (trim; ⚠️ applica ancora il fill solido: per il lungo usare delogo stretto e per lo Short crop+scale, finché lo script non viene aggiornato)
3. `Execution/enea/short_assets.py`
4. `Execution/enea/clean_infographic.py`

## 2026-12-03 — Allineamento alla procedura realmente usata

Il testo precedente di questo file (cover/fill **solido** campionato anche per il lungo e per lo Short) contraddiceva ciò che è stato fatto e approvato negli ultimi video (sprechi v3 15/11, turnout 19/11, empatia 26/11) e il Brain `wiki/workflows/pulizia.md` aggiornato il 15/11/2026. Prevale la procedura reale: blurring `delogo` sul lungo, crop+scale sullo Short, titolo slide corretto con overlay Instrument Serif se NotebookLM ha scritto un titolo diverso. Backup di questa versione solita: `pulizia.md.bak_20261203_watermark`. `video_cleaner.py` non è stato modificato in questa data e va aggirato.

