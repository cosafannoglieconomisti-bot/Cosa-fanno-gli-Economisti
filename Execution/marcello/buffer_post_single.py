"""
buffer_post_single.py — Posta UN singolo video su Buffer (Instagram; Facebook sospeso).

Formato didascalia (SOP Marcello — CONTRATTO IMMUTABILE):
  [Titolo del VIDEO YouTube — esattamente come su YouTube]
  [Autori], [Journal] ([Anno])

  [Prima parte descrizione YouTube — frase "Lo studio \"TITOLO PAPER ACCADEMICO\"..."]

  ▶ https://www.youtube.com/watch?v=[VIDEO_ID]

  #tag1 #tag2 #tag3

NOTA: la riga 1 è SEMPRE il titolo del VIDEO, non il titolo accademico del paper.
Il titolo del paper accademico appare solo all'interno della descrizione ("Lo studio...").
Rego SOP: il campo "Lo studio\"...\"" nel video_metadata.md DEVE contenere
il titolo ACCADEMICO REALE del paper, non il titolo del video.

USAGE:
  python3 buffer_post_single.py --platform instagram   # default: infografica
  python3 buffer_post_single.py --platform instagram --content-type reel --folder-name X
  python3 buffer_post_single.py --dry-run
  python3 buffer_post_single.py --video-id XYZ
  python3 buffer_post_single.py --hour 10
  python3 buffer_post_single.py --platform facebook --force-facebook  # solo deroga esplicita

REEL: Buffer rifiuta youtube.com/shorts come media.
Via principale (decisione 2026-11-20): hosta il file su GitHub raw
https://raw.githubusercontent.com/MarcoLeMoglie/canale-buffer-assets/main/...
(repo MarcoLeMoglie/canale-buffer-assets, di nuovo pubblico) e passa --video-url.
Subito dopo la pubblicazione del Reel, cancella dal repo ogni file caricato
(non lasciare media vecchi su GitHub).
Fallback: litter.catbox.moe (HTTPS video/mp4 diretto) se GitHub raw non è usabile.
Buffer non legge files.catbox.moe.
Helper: upload_short_mp4_public() / --upload-local PATH (litterbox, solo fallback).
Tag: usa SOLO quelli specifici da metadata (no generici di canale/journal).
GraphQL reel e' best-effort / dry-run friendly.
"""
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[2]

import os
import re
import sys
import json
import time
import pickle
import argparse
import requests
import subprocess
import urllib.parse
from datetime import datetime, timezone, timedelta
from googleapiclient.discovery import build
from google.auth.transport.requests import Request

from dotenv import load_dotenv

# ── Config ──────────────────────────────────────────────────────────────────
# Carica segreti da .env
env_path = os.path.join(os.path.dirname(__file__), "..", "credentials", ".env")
load_dotenv(env_path)

BUFFER_ACCESS_TOKEN = os.getenv("BUFFER_ACCESS_TOKEN")
FB_PROFILE_ID       = os.getenv("FB_PROFILE_ID")
IG_PROFILE_ID       = os.getenv("IG_PROFILE_ID")
BUFFER_ORG_ID       = os.getenv("BUFFER_ORG_ID")

BUFFER_GRAPHQL_URL  = "https://api.buffer.com/graphql"
# Via principale media Reel (2026-11-20): GitHub raw di questo repo pubblico.
# Dopo la pubblicazione del Reel cancellare dal repo ogni file caricato.
# Litterbox = fallback; Buffer non legge files.catbox.moe.
REPO_BASE_URL       = "https://raw.githubusercontent.com/MarcoLeMoglie/canale-buffer-assets/main"
HISTORY_DIR         = str(REPO_ROOT / 'Temp' / 'marcello')
CLEANED_DIR         = str(REPO_ROOT / 'Cleaned')
TOKEN_FILE          = str(REPO_ROOT / 'Execution' / 'credentials' / 'token.pickle')
TRACKING_FILE       = str(REPO_ROOT / 'Cleaned' / 'video_tracking.json')
# Decisione 2026-08-31: /upload pubblica YouTube + Instagram; Facebook e' sospeso.
FACEBOOK_PUBLICATION_SUSPENDED = True
# ─────────────────────────────────────────────────────────────────────────────


def refuse_suspended_facebook(force_facebook: bool = False) -> None:
    if not FACEBOOK_PUBLICATION_SUSPENDED:
        return
    if force_facebook:
        print("⚠️ Deroga --force-facebook: pubblicazione Facebook comunque eseguita.")
        return
    print("❌ Facebook e' sospeso (decisione 2026-08-31). /upload pubblica solo YouTube + Instagram.")
    print("   Per un post FB eccezionale: --platform facebook --force-facebook")
    sys.exit(1)


def get_youtube_service():
    with open(TOKEN_FILE, "rb") as f:
        creds = pickle.load(f)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def load_history(platform="facebook"):
    history_file = os.path.join(HISTORY_DIR, f"{platform}_history.json")
    if os.path.exists(history_file):
        with open(history_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"posted_videos": []}


def save_history(history, platform="facebook"):
    history_file = os.path.join(HISTORY_DIR, f"{platform}_history.json")
    os.makedirs(os.path.dirname(history_file), exist_ok=True)
    with open(history_file, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=4, ensure_ascii=False)


def is_short(title: str) -> bool:
    return "#shorts" in title.lower() or "shorts" in title.lower()


def find_infographic_asset(folder_path: str) -> str | None:
    """Cerca un'infografica (PNG) nella cartella del paper."""
    # Priorità a nomi specifici
    priorities = ["infografica.png", "infografica_cleaned.png", "infografica_quadrata.png", "infografica_verticale.png"]
    for p in priorities:
        if os.path.exists(os.path.join(folder_path, p)):
            return p
    # Fallback: primo PNG non thumbnail/cover
    for f in os.listdir(folder_path):
        if f.endswith(".png") and "thumb" not in f.lower() and "cover" not in f.lower() and "copertina" not in f.lower():
            return f
    return None



# Tag generici vietati in caption Reel/post (policy contenuti-specifici).
FORBIDDEN_HASHTAGS = {
    "cosafannoglieconomisti",
    "apsr",
    "ricercaaccademica",
    "americaneconomicreview",
    "quarterlyjournalofeconomics",
    "journalofpoliticaleconomy",
    "econometrica",
    "reviewofeconomicstudies",
}


def filter_content_tags(tags: str) -> str:
    """Tieni solo hashtag specifici; rimuovi canale/journal generici."""
    kept = []
    seen = set()
    for token in (tags or "").split():
        raw = token.strip()
        if not raw:
            continue
        if not raw.startswith("#"):
            raw = f"#{raw}"
        key = raw.lstrip("#").lower()
        if key in FORBIDDEN_HASHTAGS or key in seen:
            continue
        # journal-name-as-hashtag grezzo: stringhe lunghe senza cifre spesso sono journal
        if len(key) > 28 and not any(ch.isdigit() for ch in key):
            continue
        seen.add(key)
        kept.append(raw)
    return " ".join(kept)


def upload_short_mp4_public(local_path: str, expire: str = "72h") -> str:
    """Fallback: carica un mp4 locale su litter.catbox.moe e restituisce URL HTTPS diretto.

    Via principale Reel (decisione 2026-11-20): GitHub raw
    https://raw.githubusercontent.com/MarcoLeMoglie/canale-buffer-assets/main/...
    e, dopo la pubblicazione, cancellare il file dal repo.
    Questa helper resta solo il fallback Litterbox se GitHub raw non è usabile.
    Buffer non legge files.catbox.moe.
    NON usare youtube.com/shorts come media URL: Buffer lo rifiuta.
    """
    path = Path(local_path)
    if not path.exists():
        raise FileNotFoundError(f"MP4 assente per host pubblico: {local_path}")
    if expire not in {"1h", "12h", "24h", "72h"}:
        expire = "72h"
    print(f"☁️ Upload litter.catbox ({expire}): {path.name} ({path.stat().st_size // (1024*1024)} MB)...")
    with open(path, "rb") as handle:
        response = requests.post(
            "https://litterbox.catbox.moe/resources/internals/api.php",
            data={"reqtype": "fileupload", "time": expire},
            files={"fileToUpload": (path.name, handle, "video/mp4")},
            timeout=600,
        )
    response.raise_for_status()
    url = (response.text or "").strip()
    if not url.startswith("https://"):
        raise RuntimeError(f"Upload litter.catbox fallito: {url[:200]}")
    print(f"✅ URL pubblico Reel: {url}")
    return url


def find_local_short_mp4(folder_path: str, angle: str = "1") -> str | None:
    """Trova *_short*_cleaned.mp4 nella cartella progetto (root o shorts/)."""
    folder = Path(folder_path)
    if not folder.is_dir():
        return None
    patterns = [
        f"*short{angle}_cleaned.mp4",
        f"*short{angle}*_cleaned.mp4",
        "*_short*_cleaned.mp4",
    ]
    for base in (folder, folder / "shorts"):
        if not base.is_dir():
            continue
        for pattern in patterns:
            matches = sorted(base.glob(pattern))
            if matches:
                return str(matches[0])
    return None


def find_reel_video_url(
    folder_name: str,
    tracking: dict | None = None,
    *,
    local_mp4: str | None = None,
    prefer_host: bool = True,
) -> str | None:
    """URL pubblico Reel: preferisci HTTPS diretto (litter.catbox), NON youtube shorts page.

    Ordine:
      1) local_mp4 / file locale → upload litter.catbox
      2) tracking shorts[].public_mp4_url se già hostato
      3) None (chiamante deve passare --video-url)
    """
    if prefer_host and local_mp4 and Path(local_mp4).exists():
        try:
            return upload_short_mp4_public(local_mp4)
        except Exception as exc:
            print(f"⚠️ Host litter.catbox fallito: {exc}")

    tracking = tracking or {}
    entry = tracking.get(folder_name, {}) if folder_name else {}
    shorts = entry.get("shorts") if isinstance(entry.get("shorts"), list) else []
    for item in shorts:
        if not isinstance(item, dict):
            continue
        hosted = item.get("public_mp4_url") or ""
        if hosted.startswith("https://") and "youtube.com" not in hosted:
            return hosted
        local = item.get("local_path") or ""
        if prefer_host and local and Path(local).exists():
            try:
                return upload_short_mp4_public(local)
            except Exception as exc:
                print(f"⚠️ Host litter.catbox (tracking path) fallito: {exc}")
    # NON fare fallback a youtube.com/shorts — Buffer lo rifiuta come media video.
    return None


def build_reel_caption(meta: dict, long_video_id: str, short_url: str = "") -> str:
    description = meta.get("description", "")
    hook = (description.split(".")[0].strip() + ".") if description else "Il paper in 60 secondi."
    parts = [hook, ""]
    if long_video_id:
        parts.append(f"Video completo: https://youtu.be/{long_video_id}")
        parts.append("")
    # short_url qui è solo link editoriale YT se passato; non usare come media Buffer
    tags = filter_content_tags(meta.get("tags", ""))
    if tags:
        parts.append(tags)
    return "\n".join(parts).strip()


def find_metadata_path(video_title: str) -> str | None:
    """Cerca il file video_metadata.md nella cartella Cleaned corrispondente al titolo video."""
    # Normalizza il titolo per il match fuzzy
    title_words = [w.lower() for w in re.split(r'[^a-zA-Zàèéìòù]+', video_title) if len(w) > 3]

    for folder in sorted(os.listdir(CLEANED_DIR)):
        if folder.startswith("."):
            continue
        folder_lower = folder.lower()
        # match: almeno 2 delle prime 3 parole significative del titolo video si trovano nel folder
        matches = sum(1 for w in title_words[:4] if w in folder_lower)
        if matches >= 2:
            candidate = os.path.join(CLEANED_DIR, folder, "video_metadata.md")
            if os.path.exists(candidate):
                return candidate
    return None


def parse_metadata(path: str) -> dict:
    """
    Estrae dal file video_metadata.md:
      - paper_title  : titolo accademico del paper (in title case, no caps lock)
      - authors      : stringa autori
      - journal      : nome della rivista
      - year         : anno di pubblicazione
      - description  : prima frase della descrizione YouTube (la frase "Lo studio…")
    """
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    result = {
        "paper_title": "",
        "authors":     "",
        "journal":     "",
        "year":        "",
        "description": "",
        "tags":        "",
    }

    # Cerca la sezione Descrizione YouTube
    desc_section = ""
    if "## Descrizione YouTube" in content:
        desc_section = content.split("## Descrizione YouTube")[1]
        # Prendi solo il primo blocco (fino a ⏰ o ## successivo)
        for sep in ["⏰", "##", "▬"]:
            if sep in desc_section:
                desc_section = desc_section.split(sep)[0]
        desc_section = desc_section.strip()
    else:
        # Formato alternativo: cerca direttamente "Lo studio"
        match = re.search(r'(Lo studio .+?)(?:\n\n|⏰|##|▬)', content, re.DOTALL)
        if match:
            desc_section = match.group(1).strip()

    # Il testo della descrizione è il primo paragrafo non vuoto
    for para in desc_section.split("\n\n"):
        para = para.strip()
        if para.startswith("Lo studio"):
            result["description"] = para
            break

    if not result["description"]:
        result["description"] = desc_section.split("\n")[0].strip()

    # Estrai titolo accademico: Lo studio "TITOLO" di AUTORI...
    desc = result["description"]

    # Titolo paper — gestisce sia virgolette ASCII (") che curly (“”)
    title_match = re.search(r'Lo studio ["\u201c]([^"\u201d]+)["\u201d]', desc)
    if title_match:
        raw_title = title_match.group(1).strip()
        # Converti in title case se tutto maiuscolo o quasi (> 50% uppercase)
        upper_ratio = sum(1 for c in raw_title if c.isupper()) / max(len(raw_title), 1)
        result["paper_title"] = raw_title.title() if upper_ratio > 0.5 else raw_title

    # Normalizza il titolo nella stringa desc per estrarre correttamente autori/journal
    def _normalize_caps_quotes(text):
        def repl(m):
            inner = m.group(1)
            up_ratio = sum(1 for c in inner if c.isupper()) / max(len(inner), 1)
            return f'"{inner.title()}"' if up_ratio > 0.5 else f'"{inner}"'
        return re.sub(r'["\u201c]([^"\u201d]+)["\u201d]', repl, text)
    
    desc_normalized = _normalize_caps_quotes(desc)
    result["description"] = desc_normalized

    # Autori: dopo chiusura virgolette e "di"
    authors_match = re.search(
        r'["\u201d]\s+di\s+([^,]+(?:,\s+[^,]+)*?)(?:,\s+pubblicato)',
        desc_normalized, re.IGNORECASE
    )
    if authors_match:
        result["authors"] = authors_match.group(1).strip()

    # Journal: dopo "su " e prima di " nel "
    journal_match = re.search(r'pubblicato su \*?([^*\n]+?)\*? nel', desc, re.IGNORECASE)
    if journal_match:
        result["journal"] = journal_match.group(1).strip()

    # Anno: "nel YYYY"
    year_match = re.search(r'\bnel\s+(\d{4})\b', desc, re.IGNORECASE)
    if year_match:
        result["year"] = year_match.group(1)

    # Tag: cerca la riga con hashtag social
    tag_line = ""
    for line in content.splitlines():
        line_stripped = line.strip()
        if re.match(r'^#[A-Za-zÀ-ÿ0-9]', line_stripped) and line_stripped.count("#") >= 2:
            tag_line = line_stripped
            break
    if not tag_line:
        hashtag_match = re.search(r'(#[A-Za-zÀ-ÿ0-9]+(?:\s+#[A-Za-zÀ-ÿ0-9]+){2,})', content)
        if hashtag_match:
            tag_line = hashtag_match.group(1).strip()
    result["tags"] = filter_content_tags(tag_line) if tag_line else ""

    return result


def build_caption(meta: dict, video_id: str, platform: str = "facebook", video_title: str = "") -> str:
    """Costruisce la didascalia nel formato SOP (Diverso per FB e IG)."""
    
    description = meta.get("description", "")
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    tags = meta.get("tags", "")

    # Formato CONTRATTO IMMUTABILE (SOP Marcello)
    parts = []
    if description:
        parts.append(description)
        parts.append("")
    
    parts.append(f"▶ {video_url}")
    parts.append("")
    
    parts.append(tags)

    return "\n".join(parts).strip()


def get_schedule_ts(hour: int = 9, days: int = 1) -> int:
    """Restituisce il timestamp Unix per X giorni nel futuro all'ora specificata (Europe/Rome)."""
    local_tz = timezone(timedelta(hours=2))  # Europe/Rome
    target_date = datetime.now(local_tz).replace(hour=hour, minute=0, second=0, microsecond=0)
    target_date += timedelta(days=days)
    return int(target_date.timestamp())


def post_to_buffer(caption: str, video_id: str, platform: str = "facebook", dry_run: bool = False, scheduled_ts: int = None, image_url: str = None, content_type: str = "post", media_video_url: str = None) -> bool:
    """Invia il post a Buffer via GraphQL API (nuovo endpoint Beta)."""
    video_url = f"https://www.youtube.com/watch?v={video_id}&t=1s"
    channel_id = IG_PROFILE_ID if platform == "instagram" else FB_PROFILE_ID

    if scheduled_ts is None:
        scheduled_ts = get_schedule_ts()

    scheduled_human = datetime.fromtimestamp(scheduled_ts, tz=timezone(timedelta(hours=2))).strftime("%Y-%m-%d %H:%M:%S (Europe/Rome)")
    # GraphQL usa ISO8601 UTC
    scheduled_iso = datetime.fromtimestamp(scheduled_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if dry_run:
        print("\n" + "="*60)
        print(f"DRY RUN — {platform.upper()} {content_type.upper()}:")
        print("="*60)
        print(caption)
        print("="*60)
        if image_url: print(f"Asset Image : {image_url}")
        if media_video_url: print(f"Asset Video : {media_video_url}")
        print(f"Link video  : {video_url}")
        print(f"Content type: {content_type}")
        print(f"Programmato : {scheduled_human}")
        if content_type == "reel" and not media_video_url:
            print("⚠️ REEL senza media_video_url HTTPS diretto (litter.catbox). Buffer rifiuta youtube.com/shorts.")
        return True

    # ── Tenta prima con GraphQL API Beta ────────────────────────────────────
    headers = {
        "Authorization": f"Bearer {BUFFER_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    # Costruisci attachmentUrl (video per FB, immagine per IG)
    attachment_url = image_url if image_url else video_url

    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            status
          }
        }
        ... on NotFoundError {
          message
        }
        ... on UnauthorizedError {
          message
        }
        ... on InvalidInputError {
          message
        }
        ... on LimitReachedError {
          message
        }
        ... on UnexpectedError {
          message
        }
      }
    }
    """

    variables = {
        "input": {
            "channelId": channel_id,
            "text": caption,
            "schedulingType": "automatic",
            "mode": "customScheduled",
            "dueAt": scheduled_iso,
        }
    }


    # Metadata specifico per piattaforma
    if platform == "instagram":
        ig_type = "reel" if content_type == "reel" else "post"
        variables["input"]["metadata"] = {
            "instagram": {
                "type": ig_type,
                "shouldShareToFeed": True,
            }
        }
    elif platform == "facebook":
        variables["input"]["metadata"] = {
            "facebook": {
                "type": "post"
            }
        }


    # Reel: video URL pubblico (YouTube Short). Post: immagine (infografica su GitHub).
    if content_type == "reel" and media_video_url:
        variables["input"]["assets"] = [
            {"video": {"url": media_video_url}}
        ]
    elif image_url:
        variables["input"]["assets"] = [
            {"image": {"url": image_url}}
        ]
    elif platform == "facebook":
        variables["input"]["assets"] = [
            {"link": {"url": video_url}}
        ]
    elif content_type == "reel":
        print("⚠️ Reel senza video URL pubblico — GraphQL probabilmente fallirà.")


    print(f"Invio a Buffer GraphQL ({platform})...")
    try:
        resp = requests.post(
            BUFFER_GRAPHQL_URL,
            json={"query": mutation, "variables": variables},
            headers=headers,
            timeout=20,
        )
        data = resp.json()

        # Controlla errori GraphQL di schema/sintassi
        if "errors" in data and resp.status_code != 200:
            print(f"❌ Errore HTTP {resp.status_code}: {resp.text[:500]}")
            return False
        if "errors" in data:
            print(f"❌ GraphQL schema errors: {data['errors']}")
            return False

        if "data" in data:
            gql_data = data["data"].get("createPost", {})
            # PostActionFailure: ha userErrors
            user_errors = gql_data.get("userErrors", [])
            if user_errors:
                print(f"❌ GraphQL userErrors: {user_errors}")
                return False
            # PostActionSuccess: ha post
            post_obj = gql_data.get("post")
            if post_obj:
                print(f"✅ Successo GraphQL! Post ID: {post_obj['id']} — programmato per {scheduled_human}")
                return True
            # Se la risposta è vuota ma status 200, considera successo parziale
            print(f"⚠️ Risposta GraphQL inattesa: {data}")
            return False

        print(f"❌ Risposta inattesa: HTTP {resp.status_code} — {resp.text[:300]}")
        return False

    except Exception as e:
        print(f"❌ Eccezione: {e}")
        return False


def run(video_id_override=None, dry_run=False, scheduled_hour=9, platform="instagram", days_ahead=1, folder_name_override=None, force_facebook=False, content_type="post", media_video_url=None, short_angle="1", image_url_override=None):
    if platform == "facebook":
        refuse_suspended_facebook(force_facebook=force_facebook)
    history = load_history(platform=platform)

    # Modalità locale: bypassa YouTube API completamente se viene fornito l'ID o se lo troviamo nel tracking
    if folder_name_override:
        metadata_path = os.path.join(CLEANED_DIR, folder_name_override, "video_metadata.md")
        if not os.path.exists(metadata_path):
            print(f"❌ Metadata non trovato in: {metadata_path}")
            return
        
        if video_id_override:
            video_id = video_id_override
        else:
            # Tenta di recuperare video_id dal tracking JSON
            if os.path.exists(TRACKING_FILE):
                with open(TRACKING_FILE, 'r', encoding='utf-8') as f:
                    tracking = json.load(f)
                video_id = tracking.get(folder_name_override, {}).get("youtube_id")
                if not video_id:
                    print(f"❌ Impossibile trovare youtube_id per '{folder_name_override}' nel registro.")
                    return
            else:
                print(f"❌ Registro tracking non trovato, impossibile recuperare video_id.")
                return
        
        video_title = folder_name_override  # usato solo per logging
        print(f"Modalità locale: {folder_name_override} ({video_id})")
    else:
        yt = get_youtube_service()
        if video_id_override:
            video_id = video_id_override
            resp = yt.videos().list(part="snippet", id=video_id).execute()
            if not resp.get("items"):
                print(f"❌ Video {video_id} non trovato.")
                return
            video_title = resp["items"][0]["snippet"]["title"]
        else:
            uploads_id = yt.channels().list(mine=True, part="contentDetails").execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
            items = yt.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=50).execute()["items"]
            video_id, video_title = None, None
            for item in items:
                vid, title = item["snippet"]["resourceId"]["videoId"], item["snippet"]["title"]
                if not is_short(title) and vid not in history["posted_videos"]:
                    video_id, video_title = vid, title
                    break
            if not video_id:
                print("❌ Nessun nuovo video da postare.")
                return

        print(f"Selezionato: {video_title} ({video_id})")
        metadata_path = find_metadata_path(video_title)
        if not metadata_path:
            print(f"❌ Metadata non trovato per: {video_title}")
            return

    meta = parse_metadata(metadata_path)
    
    # --- CONTROLLO YOUTUBE-FIRST (MANDATORIO) ---
    folder_name = os.path.basename(os.path.dirname(metadata_path)) if not folder_name_override else folder_name_override
    if os.path.exists(TRACKING_FILE):
        try:
            with open(TRACKING_FILE, 'r', encoding='utf-8') as f:
                tracking = json.load(f)
            if folder_name in tracking:
                yt_id = tracking[folder_name].get("youtube_id") or ""
                yt_status = tracking[folder_name].get("youtube_url", "")
                if not yt_id and (yt_status == "Da pubblicare" or not yt_status):
                    print(f"\n❌ BLOCCO SICUREZZA: Il video '{folder_name}' non è ancora pubblicato su YouTube.")
                    print(f"SOP: Non è possibile programmare social prima della pubblicazione YT.")
                    return
        except Exception as e:
            print(f"⚠️ Errore controllo YouTube-First: {e}")

    folder = os.path.dirname(metadata_path)
    tracking_data = {}
    if os.path.exists(TRACKING_FILE):
        try:
            with open(TRACKING_FILE, "r", encoding="utf-8") as f:
                tracking_data = json.load(f)
        except Exception:
            tracking_data = {}

    image_url = None
    resolved_media_video = media_video_url
    asset = None
    if content_type == "reel":
        if not resolved_media_video:
            local_mp4 = find_local_short_mp4(folder, angle=short_angle)
            resolved_media_video = find_reel_video_url(
                folder_name, tracking_data, local_mp4=local_mp4, prefer_host=True,
            )
        if resolved_media_video and ("youtube.com/shorts" in resolved_media_video or "youtu.be/" in resolved_media_video):
            print("❌ Buffer rifiuta URL YouTube Short come media. Serve HTTPS diretto (litter.catbox).")
            print("   Rilancia con --video-url https://litter.catbox.moe/... oppure lascia hostare il mp4 locale.")
            return
        caption = build_reel_caption(meta, video_id)
        print(f"Reel mode — media URL: {resolved_media_video or '(mancante)'}")
    else:
        caption = build_caption(meta, video_id, platform=platform, video_title=video_title)
        if platform == "instagram":
            asset = find_infographic_asset(folder)
        else:
            all_files = os.listdir(folder)
            image_files = [f for f in all_files if f.lower().endswith((".png", ".jpg", ".jpeg"))]
            for c_name in ["copertina.png", "copertina.jpg", "thumbnail.png", "cover.png", "thumbnail_definitiva.png", "cover_cleaned.png"]:
                if c_name in image_files:
                    asset = c_name
                    break
            if not asset and image_files:
                asset = image_files[0]

    if asset and content_type != "reel":
        folder_name = os.path.basename(folder)
        image_url = f"{REPO_BASE_URL}/Cleaned/{urllib.parse.quote(folder_name)}/{urllib.parse.quote(asset)}?v=2"
    if image_url_override and content_type != "reel":
        image_url = image_url_override
        print(f"🖼️ Image URL override: {image_url}")
    elif content_type != "reel":
        print(f"⚠️ Nessun asset trovato per {platform}.")

    success = post_to_buffer(
        caption, video_id, platform=platform, dry_run=dry_run,
        scheduled_ts=get_schedule_ts(hour=scheduled_hour, days=days_ahead),
        image_url=image_url, content_type=content_type, media_video_url=resolved_media_video if content_type == "reel" else None,
    )

    if success and not dry_run:
        history["posted_videos"].append(video_id)
        save_history(history, platform=platform)
        
        # AGGIORNAMENTO TRACKING CENTRALIZZATO
        folder_name = os.path.basename(os.path.dirname(metadata_path))
        if os.path.exists(TRACKING_FILE):
             try:
                 with open(TRACKING_FILE, 'r', encoding='utf-8') as f:
                     tracking = json.load(f)
                 if folder_name in tracking:
                     if content_type == "reel":
                         # Nested shorts[] — non creare riga top-level
                         try:
                             import sys as _sys
                             from pathlib import Path as _Path
                             _sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "enea"))
                             from short_assets import upsert_short_tracking
                             upsert_short_tracking(
                                 folder_name,
                                 angle=short_angle,
                                 ig_reel_url="Programmato (Reel)" if not dry_run else "Dry-run Reel",
                                 status=tracking[folder_name].get("shorts", [{}])[0].get("status", "Uploaded") if tracking[folder_name].get("shorts") else "Uploaded",
                             )
                         except Exception as reel_exc:
                             print(f"⚠️ Tracking reel nested fallito: {reel_exc}")
                             tracking[folder_name]["instagram_url"] = "Reel programmato"
                             with open(TRACKING_FILE, 'w', encoding='utf-8') as f:
                                 json.dump(tracking, f, indent=4, ensure_ascii=False)
                     else:
                         key = "facebook_cover_status" if platform == "facebook" else "instagram_url"
                         tracking[folder_name][key] = "Postato (Foto)" if not dry_run else "In Programma"
                         tracking[folder_name]["last_updated"] = datetime.now().isoformat()
                         with open(TRACKING_FILE, 'w', encoding='utf-8') as f:
                             json.dump(tracking, f, indent=4, ensure_ascii=False)
                     print(f"📊 Tracking {platform.upper()} ({content_type}) aggiornato per: {folder_name}")
             except Exception as e:
                 print(f"⚠️ Errore aggiornamento tracking: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-id", default=None)
    parser.add_argument("--folder-name", default=None, help="Nome cartella in Cleaned/ (bypassa YouTube API)")
    parser.add_argument("--dry-run",  action="store_true")
    parser.add_argument("--hour",     type=int, default=10)
    parser.add_argument("--image-url", help="Override public HTTPS image URL (e.g. litter.catbox PNG when GitHub push unavailable)")
    parser.add_argument("--days-ahead", type=int, default=1)
    parser.add_argument("--platform", choices=["facebook", "instagram"], default="instagram")
    parser.add_argument(
        "--force-facebook",
        action="store_true",
        help="Deroga esplicita: pubblica su Facebook nonostante la sospensione 2026-08-31",
    )
    parser.add_argument(
        "--content-type",
        choices=["post", "reel"],
        default="post",
        help="post=infografica (default); reel=Instagram Reel via video URL pubblico",
    )
    parser.add_argument(
        "--video-url",
        default=None,
        help="URL HTTPS diretto video/mp4 per Reel (es. litter.catbox). NON youtube.com/shorts.",
    )
    parser.add_argument(
        "--upload-local",
        default=None,
        help="MP4 locale da hostare su litter.catbox e usare come --video-url Reel",
    )
    parser.add_argument("--short-angle", default="1", help="Indice short nel tracking nested")
    args = parser.parse_args()

    media_url = args.video_url
    if args.upload_local:
        media_url = upload_short_mp4_public(args.upload_local)

    run(
        video_id_override=args.video_id,
        dry_run=args.dry_run,
        scheduled_hour=args.hour,
        platform=args.platform,
        image_url_override=getattr(args, "image_url", None),
        days_ahead=args.days_ahead,
        folder_name_override=args.folder_name,
        force_facebook=args.force_facebook,
        content_type=args.content_type,
        media_video_url=media_url,
        short_angle=args.short_angle,
    )
