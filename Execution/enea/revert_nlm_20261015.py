import shutil
from pathlib import Path
R='/Users/<USER>/Desktop/canale/'
B='/Users/<USER>/Desktop/Marco/Brain/Marco/areas/Other/canale/'
M='2026-10-15 23:26 (RIPRISTINO pipeline NotebookLM, HyperFrames in STANDBY)'
TXT=f"""## {M}
**Decisione di Marco: annulla e sostituisce la voce "2026-10-15 (Standard HyperFrames long+Short)".**
- Il nuovo formato HyperFrames (slideshow illustrato e infografica dinamica) NON è ancora pronto.
- Routine «Canale pipeline Dom/Mer 11» e produzioni standard: **vecchia pipeline tutta NotebookLM**. Video lungo, Short e infografica sono quelli NLM. `/pulizia` taglia solo watermark/outro NLM, con la voce di chiusura intatta. Sottotitoli IT + EN/ES/FR/DE come file separati, mai impressi. Marco approva prima di caricare o programmare (YT 9, IG 10, Short/Reel 12).
- Flag nell'orchestrator: `VIDEO_ENGINE` (env, default `notebooklm`). Con `VIDEO_ENGINE=hyperframes` si riattiva il promemoria HYPERFRAMES_NEXT. Non usarlo finché Marco non lo dice.
- Restano attive le regole di narrazione nel prompt NLM (NARRATION_NO_SCREEN): la voce non fa riferimento a ciò che si vede, numeri detti in modo generale e approssimato, nessuna citazione di sezioni, tabelle, capitoli o figure del paper.
- **STANDBY, non cancellare:** box `/workspace/canale/templates/{{hf_engine.py,short_hyperframes_v8,long_hyperframes_v8}}`, `/workspace/hyperframes_test/proj_edilizia*`, `/workspace/canale/Temp/enea/hyperframes_edilizia/`.
- Nei prossimi giorni si lavora sulla qualità del formato. Banco di prova: Dipoppa «Edilizia e migranti: così la mafia sale al Nord». Marco ha approvato la qualità delle immagini dello Short slideshow v2 e del lungo slideshow. La prova a infografica dinamica non lo convince ancora. Si sostituirà la pipeline solo quando lungo e corto saranno stabili e a Marco piaceranno.
- **Regole emerse per il nuovo formato:** transizioni morbide e di tanti tipi (mai due che si alternano). La panoramica segue il verso di lettura dell'immagine (di solito da sinistra a destra). Il crop resta sulla parte dell'immagine che corrisponde alla frase detta. Nessuna cifra scritta nelle immagini (i numeri solo nella voce). Nessun testo o sottotitolo impresso nel video. I personaggi hanno sempre il volto disegnato. Stile unico per paper, contenuto concreto. Storyboard approvato da Marco prima delle immagini.
"""
def app(p):
    p=Path(p)
    if not p.exists(): print('MISSING',p); return
    s=p.read_text()
    if M in s: print('ALREADY',p); return
    p.write_text(s+'\n\n'+TXT+'\n'); print('APPENDED',p)
for f in ['canale_DECISIONS.md','canale_LOG.md','canale_AGENT_MEMORY.md','canale_CURRENT_STATE.md','canale_INDEX.md','wiki/canale_INDEX.md','wiki/workflows/INDEX.md','wiki/workflows/produzione.md','wiki/workflows/shorts.md','wiki/workflows/weekly-automation.md','wiki/sops/enea_produzione_video.md','wiki/workflows/short_hyperframes.md']:
    app(B+f)
for f in ['.agents/workflows/produzione.md','.agents/workflows/shorts.md','.agents/workflows/pulizia.md','.agents/workflows/upload.md','Directives/enea/produzione_video.md']:
    p=Path(R+f)
    if p.exists() and M not in p.read_text():
        shutil.copy2(p,str(p)+'.bak_20261015_nlm'); app(p)
p=Path(R+'Execution/enea/notebooklm_orchestrator.py')
s=p.read_text()
if 'VIDEO_ENGINE' not in s:
    shutil.copy2(p,str(p)+'.bak_20261015_nlm')
    s=s.replace("HYPERFRAMES_STANDARD (2026-10-15): dei video NLM si usa SOLO l'audio della narrazione;\nlong e Short finali si fanno con HyperFrames dopo gli storyboard approvati da Marco.\nL'infografica NLM resta quella pubblicata.",
      "VIDEO_ENGINE (2026-10-15 23:26): default 'notebooklm' = vecchia pipeline, long+Short+infografica NLM.\nHyperFrames in STANDBY: VIDEO_ENGINE=hyperframes riattiva solo il promemoria HYPERFRAMES_NEXT.",1)
    s=s.replace('    write_hyperframes_next(target_dir, clean_title)\n',
      '    if os.environ.get("VIDEO_ENGINE", "notebooklm").lower() == "hyperframes":\n        write_hyperframes_next(target_dir, clean_title)\n',1)
    if '\nimport os' not in s and not s.startswith('import os'):
        s=s.replace('\nimport ','\nimport os\nimport ',1)
    p.write_text(s); print('PATCHED',p)
import py_compile; py_compile.compile(str(p),doraise=True); print('COMPILE OK')
