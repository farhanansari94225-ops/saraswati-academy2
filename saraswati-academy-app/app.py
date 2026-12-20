import os
import re
import time
import json
import html
import uuid
import requests
import xml.etree.ElementTree as ET
from datetime import datetime

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from googleapiclient.discovery import build

# ============================================================
# PAGE CONFIG (सबसे पहले आना चाहिए)
# ============================================================
st.set_page_config(
    page_title="Saraswati Digital Academy",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

load_dotenv()
API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()

CHANNEL_HANDLE = "@SaraswatiDigitalAcademy"
MAX_VIDEOS = 500

# ============================================================
# SECURITY / SANITIZATION HELPERS
# ============================================================
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9_.-]{3,50}$")
API_KEY_RE = re.compile(r"^AIza[0-9A-Za-z\-_]{20,60}$")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def sanitize_query(q: str) -> str:
    q = str(q or "").strip()
    q = re.sub(r"[\x00-\x1f<>\"'`;]", "", q)
    return q[:100]


def sanitize_handle(h: str) -> str:
    h = str(h or "").strip()
    if not h.startswith("@"):
        h = "@" + h
    return h if HANDLE_RE.match(h) else "@SaraswatiDigitalAcademy"


def valid_video_id(vid: str) -> bool:
    return bool(VIDEO_ID_RE.match(str(vid or "").strip()))


def clean_video_id(vid: str) -> str:
    if not vid:
        return ""
    vid = str(vid).strip()
    if "watch?v=" in vid:
        vid = vid.split("watch?v=")[1].split("&")[0]
    elif "embed/" in vid:
        vid = vid.split("embed/")[1].split("?")[0]
    elif "youtu.be/" in vid:
        vid = vid.split("youtu.be/")[1].split("?")[0]
    vid = vid.split("&")[0].split("?")[0].strip()
    return vid if valid_video_id(vid) else ""


# ============================================================
# PERSISTENT DATA SAVE (saraswati_state.json)
# ============================================================
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saraswati_state.json")


def load_persistent_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_persistent_state():
    if not st.session_state.get("remember_data", True):
        return
    data = {
        "favorites": sorted(list(st.session_state.get("favorites", set()))),
        "language": st.session_state.get("language", "हिंदी"),
        "theme": st.session_state.get("theme", "Light"),
        "default_view": st.session_state.get("default_view", "Grid"),
        "grid_cols": int(st.session_state.get("grid_cols", 3)),
        "videos_per_page": str(st.session_state.get("videos_per_page", "50")),
        "player_size": st.session_state.get("player_size", "Medium (320px)"),
        "autoplay": bool(st.session_state.get("autoplay", False)),
        "force_unmute": bool(st.session_state.get("force_unmute", True)),
        "show_description": bool(st.session_state.get("show_description", True)),
        "thumb_quality": st.session_state.get("thumb_quality", "High"),
        "default_sort": st.session_state.get("default_sort", "Newest first"),
        "remember_data": bool(st.session_state.get("remember_data", True)),
    }
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ============================================================
# SESSION STATE INIT + LOAD SAVED DATA
# ============================================================
DEFAULT_STATE = {
    "favorites": set(),
    "language": "हिंदी",
    "theme": "Light",
    "default_view": "Grid",
    "grid_cols": 3,
    "videos_per_page": "50",
    "player_size": "Medium (320px)",
    "autoplay": False,
    "force_unmute": True,
    "show_description": True,
    "thumb_quality": "High",
    "default_sort": "Newest first",
    "remember_data": True,
    "active_video_id": None,
    "active_video_title": "",
}

for k, v in DEFAULT_STATE.items():
    if k not in st.session_state:
        st.session_state[k] = v

_saved = load_persistent_state()
if _saved and isinstance(_saved, dict):
    if "favorites" in _saved and isinstance(_saved["favorites"], list):
        st.session_state["favorites"] = {
            str(x) for x in _saved["favorites"] if valid_video_id(str(x))
        }
    for key in [
        "language", "theme", "default_view", "grid_cols", "videos_per_page",
        "player_size", "autoplay", "force_unmute", "show_description",
        "thumb_quality", "default_sort", "remember_data",
    ]:
        if key in _saved:
            st.session_state[key] = _saved[key]

# ============================================================
# LANGUAGE & THEME HELPERS
# ============================================================
def T(hi: str, en: str) -> str:
    lang = st.session_state.get("language", "हिंदी")
    if lang == "English":
        return en
    if lang == "Hinglish":
        return f"{hi} / {en}"
    return hi


def apply_theme_css():
    if st.session_state.get("theme", "Light") == "Dark":
        st.markdown(
            """
            <style>
            .stApp { background-color: #0E1117; color: #FAFAFA; }
            section[data-testid="stSidebar"] { background-color: #161B22; }
            .stExpander { background-color: #161B22 !important; border: 1px solid #30363D !important; }
            </style>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <style>
            .stApp { background-color: #FFFFFF; color: #31333F; }
            </style>
            """,
            unsafe_allow_html=True,
        )


apply_theme_css()

# मोबाइल-फ्रेंडली CSS
st.markdown(
    """
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
    <style>
    @media (max-width: 768px) {
        .block-container { padding: 0.6rem 0.5rem 3rem 0.5rem !important; }
        h1 { font-size: 1.5rem !important; }
        h2 { font-size: 1.25rem !important; }
        h3 { font-size: 1.05rem !important; }
        .stButton>button {
            width: 100%;
            min-height: 44px;
            border-radius: 12px !important;
            font-weight: 600;
        }
        .stTabs [data-baseweb="tab"] { font-size: 12px; padding: 8px 10px; }
        img { border-radius: 10px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# RETRY HELPER
# ============================================================
def run_with_retry(func, retries=3, delay=2):
    last_err = None
    for attempt in range(retries):
        try:
            return func()
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(delay)
    raise last_err


# ============================================================
# THUMBNAIL QUALITY HELPER
# ============================================================
def get_thumb_url(video: dict) -> str:
    vid = video.get("video_id", "")
    q = st.session_state.get("thumb_quality", "High")
    if not valid_video_id(vid):
        return video.get("thumb", "")
    if q == "Low":
        return f"https://i.ytimg.com/vi/{vid}/default.jpg"
    elif q == "Medium":
        return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"
    else:
        return video.get("thumb") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"


# ============================================================
# VIDEO PLAYER HELPER (100% WORKING IFRAME + UNMUTE FIX)
# ============================================================
def show_video(video_id: str, height: int = None):
    vid = clean_video_id(video_id)
    if not vid:
        st.error(T("❌ वीडियो ID नहीं मिली", "❌ Video ID not found"))
        return

    size_map = {
        "Small (240px)": 240,
        "Medium (320px)": 320,
        "Large (420px)": 420,
    }
    if height is None:
        height = size_map.get(st.session_state.get("player_size", "Medium (320px)"), 320)
    height = max(200, min(520, int(height)))

    autoplay_flag = 1 if st.session_state.get("autoplay", False) else 0
    unmute_enabled = bool(st.session_state.get("force_unmute", True))
    mute_flag = 0 if unmute_enabled else 1

    # Autoplay + Force Unmute conflict notice
    if autoplay_flag == 1 and unmute_enabled:
        st.caption(
            T(
                "ℹ️ नोट: ब्राउज़र नीति के कारण ऑटोप्ले + आवाज़ एक साथ ब्लॉक हो सकते हैं। आवाज़ के लिए Play ▶ दबाएँ।",
                "ℹ️ Note: Browser policy may block autoplay + sound together. Press Play ▶ for sound.",
            )
        )

    embed_url = (
        f"https://www.youtube.com/embed/{vid}"
        f"?rel=0&modestbranding=1&playsinline=1&autoplay={autoplay_flag}&mute={mute_flag}"
    )

    iframe_html = f"""
    <div style="position:relative;width:100%;height:{height}px;border-radius:12px;overflow:hidden;background:#000;">
        <iframe
            src="{embed_url}"
            style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share; fullscreen"
            allowfullscreen="true">
        </iframe>
    </div>
    """
    components.html(iframe_html, height=height + 10, scrolling=False)

    c1, c2 = st.columns(2)
    with c1:
        st.link_button(
            T("▶️ YouTube पर खोलें", "▶️ Open on YouTube"),
            f"https://www.youtube.com/watch?v={vid}",
            width="stretch",
        )
    with c2:
        if st.button(T("❌ प्लेयर बंद करें", "❌ Close Player"), width="stretch"):
            st.session_state["active_video_id"] = None
            st.session_state["active_video_title"] = ""
            st.rerun()


def play_button(video: dict, key_prefix: str = "play"):
    """किसी भी वीडियो को ऊपर वाले मुख्य प्लेयर में चलाने के लिए बटन"""
    vid = video.get("video_id", "")
    if not valid_video_id(vid):
        return
    if st.button(
        T("▶️ यहाँ वीडियो चलाएँ", "▶️ Play Video Here"),
        key=f"{key_prefix}_{vid}",
        width="stretch",
    ):
        st.session_state["active_video_id"] = vid
        st.session_state["active_video_title"] = video.get("title", "")
        st.rerun()


# ============================================================
# CACHE HELPERS
# ============================================================
@st.cache_data(ttl=3600, show_spinner=False)
def get_channel_id(api_key: str, handle: str):
    def _call():
        yt = build("youtube", "v3", developerKey=api_key)
        res = yt.search().list(part="snippet", q=handle, type="channel", maxResults=1).execute()
        return res["items"][0]["snippet"]["channelId"] if res["items"] else None
    return run_with_retry(_call)


@st.cache_data(ttl=3600, show_spinner=False)
def get_channel_info(api_key: str, channel_id: str):
    def _call():
        yt = build("youtube", "v3", developerKey=api_key)
        res = yt.channels().list(
            part="snippet,statistics,contentDetails,brandingSettings",
            id=channel_id
        ).execute()
        return res["items"][0] if res["items"] else None
    return run_with_retry(_call)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_videos_api(api_key: str, channel_id: str, max_results: int = 500):
    def _call():
        yt = build("youtube", "v3", developerKey=api_key)
        ch = yt.channels().list(part="contentDetails", id=channel_id).execute()
        uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

        videos, next_token = [], None
        while len(videos) < max_results:
            pl = yt.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=uploads,
                maxResults=50,
                pageToken=next_token,
            ).execute()
            for it in pl["items"]:
                sn = it["snippet"]
                vid = sn["resourceId"]["videoId"]
                if not valid_video_id(vid):
                    continue
                videos.append({
                    "title": sn.get("title", ""),
                    "video_id": vid,
                    "published": sn.get("publishedAt", "")[:10],
                    "thumb": sn.get("thumbnails", {}).get("high", {}).get("url", ""),
                    "description": sn.get("description", ""),
                    "channel": sn.get("channelTitle", "Saraswati Digital Academy"),
                })
            next_token = pl.get("nextPageToken")
            if not next_token:
                break
        return videos
    return run_with_retry(_call)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_playlists_api(api_key: str, channel_id: str):
    def _call():
        yt = build("youtube", "v3", developerKey=api_key)
        playlists, next_token = [], None
        while True:
            pl = yt.playlists().list(
                part="snippet,contentDetails",
                channelId=channel_id,
                maxResults=50,
                pageToken=next_token,
            ).execute()
            for it in pl["items"]:
                playlists.append({
                    "id": it["id"],
                    "title": it["snippet"]["title"],
                    "count": it["contentDetails"]["itemCount"],
                    "thumb": it["snippet"]["thumbnails"]["high"]["url"],
                    "published": it["snippet"]["publishedAt"][:10],
                })
            next_token = pl.get("nextPageToken")
            if not next_token:
                break
        return playlists
    return run_with_retry(_call)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_playlist_items(api_key: str, playlist_id: str):
    def _call():
        yt = build("youtube", "v3", developerKey=api_key)
        items, next_token = [], None
        while True:
            pl = yt.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=playlist_id,
                maxResults=50,
                pageToken=next_token,
            ).execute()
            for it in pl["items"]:
                sn = it["snippet"]
                vid = sn["resourceId"]["videoId"]
                if not valid_video_id(vid):
                    continue
                items.append({
                    "title": sn.get("title", ""),
                    "video_id": vid,
                    "published": sn.get("publishedAt", "")[:10],
                    "thumb": sn.get("thumbnails", {}).get("high", {}).get("url", ""),
                    "description": sn.get("description", ""),
                })
            next_token = pl.get("nextPageToken")
            if not next_token:
                break
        return items
    return run_with_retry(_call)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_rss(handle: str):
    try:
        r = requests.get(f"https://www.youtube.com/{handle}", timeout=20)
        m = re.search(r'"channelId":"(UC[\w-]+)"', r.text)
        if not m:
            return []
        cid = m.group(1)
        rss = requests.get(
            f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}",
            timeout=20,
        )
        root = ET.fromstring(rss.content)
        ns = {
            "atom": "http://www.w3.org/2005/Atom",
            "yt": "http://www.youtube.com/xml/schemas/2015",
            "media": "http://search.yahoo.com/mrss/",
        }
        out = []
        for e in root.findall("atom:entry", ns):
            vid = e.find("yt:videoId", ns).text
            if not valid_video_id(vid):
                continue
            thumb_el = e.find("media:group/media:thumbnail", ns)
            out.append({
                "title": e.find("atom:title", ns).text or "",
                "video_id": vid,
                "published": (e.find("atom:published", ns).text or "")[:10],
                "thumb": thumb_el.attrib.get("url", "") if thumb_el is not None else "",
                "description": "",
                "channel": "Saraswati Digital Academy",
            })
        return out
    except Exception:
        return []


# ============================================================
# LOAD DATA
# ============================================================
with st.spinner("📥 Channel data load हो रहा है..."):
    channel_id, channel_info, videos, playlists = None, None, [], []
    api_failed_msg = None

    if API_KEY and API_KEY_RE.match(API_KEY):
        try:
            channel_id = get_channel_id(API_KEY, CHANNEL_HANDLE)
            if channel_id:
                channel_info = get_channel_info(API_KEY, channel_id)
                videos = fetch_videos_api(API_KEY, channel_id, MAX_VIDEOS)
                playlists = fetch_playlists_api(API_KEY, channel_id)
        except Exception as e:
            api_failed_msg = str(e)
            st.warning("⚠️ API error — RSS fallback use कर रहे हैं।")
    elif API_KEY:
        st.warning("⚠️ API Key फॉर्मेट अमान्य है — RSS fallback use कर रहे हैं।")

    if not videos:
        videos = fetch_rss(CHANNEL_HANDLE)

if not videos:
    st.error("❌ Videos load नहीं हो पाए। कृपया internet connection जाँचें।")
    st.stop()

# ============================================================
# SIDEBAR
# ============================================================
with st.sidebar:
    st.title("📚 Saraswati Digital Academy")
    st.caption(f"Channel: [{esc(CHANNEL_HANDLE)}](https://www.youtube.com/{esc(CHANNEL_HANDLE)})")

    if channel_info:
        stats = channel_info["statistics"]
        c1, c2 = st.columns(2)
        c1.metric("Subscribers", f"{int(stats.get('subscriberCount', 0)):,}")
        c2.metric("Videos", f"{int(stats.get('videoCount', 0)):,}")
    else:
        st.caption("ℹ️ RSS Fallback active")

    st.divider()
    st.subheader(T("🔍 खोजें और फ़िल्टर", "🔍 Search & Filter"))

    query = sanitize_query(
        st.text_input(
            T("टाइटल / विवरण खोजें", "Search title / description"),
            placeholder=T("जैसे: त्रिकोणमिति", "e.g. Trigonometry"),
        )
    )

    SUBJECTS = [
        "सभी", "गणित", "विज्ञान", "भौतिकी", "रसायन", "जीव विज्ञान",
        "हिंदी", "अंग्रेजी", "सामाजिक विज्ञान", "Math", "Science", "Hindi",
    ]
    subject = st.selectbox(T("विषय", "Subject"), SUBJECTS)

    YEAR_OPTS = ["सभी"] + sorted({v["published"][:4] for v in videos if v.get("published")}, reverse=True)
    year = st.selectbox(T("वर्ष", "Year"), YEAR_OPTS)

    sort_options = ["Newest first", "Oldest first", "A → Z", "Z → A"]
    default_sort_idx = sort_options.index(st.session_state.get("default_sort", "Newest first"))
    sort_by = st.radio(T("क्रम", "Sort"), sort_options, index=default_sort_idx)

    st.divider()
    st.subheader(T("⭐ पसंदीदा", "⭐ Favorites"))
    st.caption(
        T(
            f"सेव किए गए: {len(st.session_state.favorites)} वीडियो",
            f"Saved: {len(st.session_state.favorites)} videos",
        )
    )

# ============================================================
# FILTER LOGIC
# ============================================================
SUBJECT_KEYWORDS = {
    "गणित": ["गणित", "math", "maths", "त्रिकोणमिति", "बीजगणित", "रैखिक", "बहुपद", "सांख्यिकी", "ज्यामिति"],
    "विज्ञान": ["विज्ञान", "science", "भौतिकी", "रसायन", "जीव", "physics", "chemistry", "biology"],
    "भौतिकी": ["भौतिकी", "physics", "प्रकाश", "विद्युत", "धारा", "चुंबक"],
    "रसायन": ["रसायन", "chemistry", "अभिक्रिया", "अम्ल", "क्षार", "धातु", "कार्बन"],
    "जीव विज्ञान": ["जीव", "biology", "पोषण", "श्वसन", "उत्सर्जन", "जनन", "रंध्र"],
    "हिंदी": ["हिंदी", "hindi", "व्याकरण", "संधि", "समास", "अलंकार", "रस", "मुहावरे"],
    "अंग्रेजी": ["अंग्रेजी", "english", "grammar", "tense", "translation", "essay"],
    "सामाजिक विज्ञान": ["सामाजिक", "social", "इतिहास", "भूगोल", "नागरिक", "history", "geography", "civics"],
    "Math": ["math", "maths", "गणित"],
    "Science": ["science", "विज्ञान"],
    "Hindi": ["hindi", "हिंदी"],
}


def match(v):
    text = (v["title"] + " " + v.get("description", "")).lower()
    if query and query.lower() not in text:
        return False
    if subject != "सभी":
        keywords = SUBJECT_KEYWORDS.get(subject, [subject.lower()])
        if not any(k.lower() in text for k in keywords):
            return False
    if year != "सभी" and not v.get("published", "").startswith(year):
        return False
    return True


filtered = [v for v in videos if match(v)]

if sort_by == "Newest first":
    filtered.sort(key=lambda x: x.get("published", ""), reverse=True)
elif sort_by == "Oldest first":
    filtered.sort(key=lambda x: x.get("published", ""))
elif sort_by == "A → Z":
    filtered.sort(key=lambda x: x["title"].lower())
else:
    filtered.sort(key=lambda x: x["title"].lower(), reverse=True)

# ============================================================
# GLOBAL ACTIVE VIDEO PLAYER
# ============================================================
if st.session_state.get("active_video_id"):
    st.markdown("### 🎬 अभी चल रहा वीडियो")
    if st.session_state.get("active_video_title"):
        st.markdown(f"**{esc(st.session_state['active_video_title'])}**")
    show_video(st.session_state["active_video_id"])
    st.divider()

# ============================================================
# MAIN TABS
# ============================================================
tab_home, tab_videos, tab_playlists, tab_fav, tab_settings, tab_about = st.tabs(
    [
        T("🏠 होम", "🏠 Home"),
        T("🎬 वीडियो", "🎬 Videos"),
        T("📂 प्लेलिस्ट", "📂 Playlists"),
        T("⭐ पसंदीदा", "⭐ Favorites"),
        T("⚙️ सेटिंग", "⚙️ Settings"),
        T("ℹ️ ऐप के बारे में", "ℹ️ About"),
    ]
)

# ---------- HOME ----------
with tab_home:
    st.title("📚 Saraswati Digital Academy")
    st.markdown(
        T(
            "**UP Board Class 10** के लिए exam-oriented Hindi education — गणित, विज्ञान, हिंदी व्याकरण, Important Questions, MCQ, One-Shot Revision।",
            "**UP Board Class 10** exam-oriented education — Maths, Science, Hindi Grammar, Important Questions, MCQ, One-Shot Revision.",
        )
    )

    if channel_info:
        sn = channel_info["snippet"]
        st.info(f"**{esc(sn['title'])}** — {esc(sn.get('description', '')[:300])}...")

    st.subheader(T("🆕 नए वीडियो", "🆕 Latest Videos"))
    cols = st.columns(int(st.session_state.get("grid_cols", 3)))
    for i, v in enumerate(filtered[:6]):
        with cols[i % len(cols)]:
            st.image(get_thumb_url(v), width="stretch")
            st.markdown(f"**{esc(v['title'])}**")
            st.caption(f"📅 {esc(v['published'])}")
            play_button(v, key_prefix="home_play")

# ---------- VIDEOS ----------
with tab_videos:
    st.subheader(T(f"🎬 {len(filtered)} वीडियो मिले", f"🎬 {len(filtered)} videos found"))

    view_options = ["Grid", "List"]
    default_view_idx = view_options.index(st.session_state.get("default_view", "Grid"))
    view_mode = st.radio(T("व्यू", "View"), view_options, index=default_view_idx, horizontal=True)

    # Safe pagination parsing
    vpp_str = str(st.session_state.get("videos_per_page", "50"))
    if vpp_str == "All":
        page_videos = filtered
        total_pages = 1
        page_num = 1
    else:
        try:
            vpp = int(vpp_str)
            if vpp <= 0:
                vpp = 50
        except Exception:
            vpp = 50
        total_pages = max(1, (len(filtered) + vpp - 1) // vpp)
        page_num = st.number_input(
            T("पेज", "Page"), min_value=1, max_value=total_pages, value=1, step=1
        )
        start_idx = (page_num - 1) * vpp
        page_videos = filtered[start_idx:start_idx + vpp]
        st.caption(T(f"कुल {total_pages} पेज में से पेज {page_num}", f"Page {page_num} of {total_pages}"))

    if view_mode == "Grid":
        cols = st.columns(int(st.session_state.get("grid_cols", 3)))
        for i, v in enumerate(page_videos):
            with cols[i % len(cols)]:
                st.image(get_thumb_url(v), width="stretch")
                st.markdown(f"**{esc(v['title'])}**")
                st.caption(f"📅 {esc(v['published'])}")
                play_button(v, key_prefix="grid_play")

                with st.expander(T("📄 विवरण / पसंदीदा", "📄 Details / Favorite")):
                    if st.session_state.get("show_description", True):
                        st.write(esc(v.get("description", "")[:500]) or "_No description_")

                    fav_key = v["video_id"]
                    if fav_key in st.session_state.favorites:
                        if st.button(T("💔 पसंदीदा से हटाएँ", "💔 Remove from Favorites"), key=f"rm_{fav_key}"):
                            st.session_state.favorites.remove(fav_key)
                            save_persistent_state()
                            st.rerun()
                    else:
                        if st.button(T("⭐ पसंदीदा में जोड़ें", "⭐ Add to Favorites"), key=f"add_{fav_key}"):
                            st.session_state.favorites.add(fav_key)
                            save_persistent_state()
                            st.rerun()
    else:
        if page_videos:
            df = pd.DataFrame(page_videos)[["title", "published", "video_id"]].copy()
            df["url"] = df["video_id"].apply(lambda x: f"https://www.youtube.com/watch?v={x}")
            df = df[["title", "published", "url"]]

            st.dataframe(
                df,
                width="stretch",
                column_config={
                    "title": "Title",
                    "published": "Date",
                    "url": st.column_config.LinkColumn(
                        "Watch",
                        display_text="▶️ Open",
                    ),
                },
                hide_index=True,
            )

            st.divider()
            st.markdown(T("### ▶️ List View में वीडियो चुनें और चलाएँ", "### ▶️ Select video in List View to play"))
            video_map = {f"{v['title']} ({v['published']})": v for v in page_videos}
            selected_label = st.selectbox(
                T("वीडियो चुनें:", "Select video:"),
                list(video_map.keys()),
                key="list_view_player_select",
            )
            sel_v = video_map[selected_label]
            play_button(sel_v, key_prefix="list_play")
            st.link_button(
                T("▶️ YouTube पर खोलें", "▶️ Open on YouTube"),
                f"https://www.youtube.com/watch?v={sel_v['video_id']}",
                width="stretch",
            )
            if st.session_state.get("show_description", True):
                st.write(esc(sel_v.get("description", "")[:500]) or "_No description_")

            sel_fav_key = sel_v["video_id"]
            if sel_fav_key in st.session_state.favorites:
                if st.button(T("💔 पसंदीदा से हटाएँ", "💔 Remove from Favorites"), key=f"rm_list_{sel_fav_key}"):
                    st.session_state.favorites.remove(sel_fav_key)
                    save_persistent_state()
                    st.rerun()
            else:
                if st.button(T("⭐ पसंदीदा में जोड़ें", "⭐ Add to Favorites"), key=f"add_list_{sel_fav_key}"):
                    st.session_state.favorites.add(sel_fav_key)
                    save_persistent_state()
                    st.rerun()
        else:
            st.info(T("इस फ़िल्टर पर कोई वीडियो नहीं मिला।", "No videos found for this filter."))

# ---------- PLAYLISTS ----------
with tab_playlists:
    st.subheader(T("📂 प्लेलिस्ट", "📂 Playlists"))

    if not API_KEY or not API_KEY_RE.match(API_KEY):
        st.info(T("Playlists के लिए .env में सही API Key ज़रूरी है।", "Valid API Key in .env required for Playlists."))
    elif not playlists:
        st.warning(T("कोई playlist नहीं मिली।", "No playlist found."))
    else:
        for pl in playlists:
            with st.expander(f"📁 {esc(pl['title'])} ({pl['count']} videos)"):
                c1, c2 = st.columns([1, 3])
                with c1:
                    st.image(pl["thumb"], width="stretch")
                with c2:
                    st.caption(f"Published: {esc(pl['published'])}")
                    if st.button(T("▶️ प्लेलिस्ट लोड करें", "▶️ Load playlist"), key=f"pl_{pl['id']}"):
                        with st.spinner(T("Playlist load हो रही है...", "Loading playlist...")):
                            items = fetch_playlist_items(API_KEY, pl["id"])
                        for it in items[:20]:
                            st.image(it["thumb"], width=160)
                            st.markdown(f"**{esc(it['title'])}**")
                            play_button(it, key_prefix=f"pl_play_{pl['id']}")
                            st.divider()

# ---------- FAVORITES ----------
with tab_fav:
    st.subheader(T("⭐ आपके पसंदीदा वीडियो", "⭐ Your Favorites"))
    if not st.session_state.favorites:
        st.info(T("अभी कोई वीडियो पसंदीदा नहीं किया। Videos टैब से ⭐ दबाकर जोड़ें।", "No favorites yet. Tap ⭐ in Videos tab."))
    else:
        fav_videos = [v for v in videos if v["video_id"] in st.session_state.favorites]
        cols = st.columns(int(st.session_state.get("grid_cols", 3)))
        for i, v in enumerate(fav_videos):
            with cols[i % len(cols)]:
                st.image(get_thumb_url(v), width="stretch")
                st.markdown(f"**{esc(v['title'])}**")
                play_button(v, key_prefix="fav_play")
                if st.button(T("💔 हटाएँ", "💔 Remove"), key=f"rm_fav_{v['video_id']}"):
                    st.session_state.favorites.remove(v["video_id"])
                    save_persistent_state()
                    st.rerun()

# ---------- SETTINGS ----------
with tab_settings:
    st.subheader(T("⚙️ सामान्य सेटिंग्स", "⚙️ Normal Settings"))
    st.caption(T("यहाँ किए गए बदलाव अपने-आप सेव हो जाते हैं।", "Changes here are saved automatically."))

    st.selectbox(
        T("1. भाषा (Language)", "1. Language"),
        ["हिंदी", "English", "Hinglish"],
        key="language",
    )

    st.selectbox(
        T("2. थीम (Theme)", "2. Theme"),
        ["Light", "Dark"],
        key="theme",
    )

    st.selectbox(
        T("3. डिफ़ॉल्ट व्यू (Default View)", "3. Default View"),
        ["Grid", "List"],
        key="default_view",
    )

    st.selectbox(
        T("4. ग्रिड कॉलम (Grid Columns)", "4. Grid Columns"),
        [2, 3, 4],
        key="grid_cols",
    )

    st.selectbox(
        T("5. प्रति पेज वीडियो (Videos Per Page)", "5. Videos Per Page"),
        ["12", "24", "50", "100", "All"],
        key="videos_per_page",
    )

    st.selectbox(
        T("6. प्लेयर का साइज (Player Size)", "6. Player Size"),
        ["Small (240px)", "Medium (320px)", "Large (420px)"],
        key="player_size",
    )

    st.checkbox(
        T("7. ऑटोप्ले (Autoplay)", "7. Autoplay"),
        key="autoplay",
    )

    st.checkbox(
        T("8. आवाज़ 100% ऑन (Force Unmute)", "8. Force Unmute (100% Sound)"),
        key="force_unmute",
    )

    if st.session_state.get("autoplay", False) and st.session_state.get("force_unmute", True):
        st.warning(
            T(
                "⚠️ ऑटोप्ले और आवाज़ (Unmute) एक साथ चालू हैं — ब्राउज़र नियम के कारण वीडियो म्यूट होकर चल सकता है। आवाज़ के लिए Play ▶ दबाएँ या Autoplay बंद करें।",
                "⚠️ Autoplay + Force Unmute both ON — browsers may block unmuted autoplay. Press Play ▶ or turn off Autoplay.",
            )
        )

    st.checkbox(
        T("9. वीडियो विवरण दिखाएँ (Show Description)", "9. Show Video Description"),
        key="show_description",
    )

    st.selectbox(
        T("10. थंबनेल क्वालिटी (Thumbnail Quality)", "10. Thumbnail Quality"),
        ["High", "Medium", "Low"],
        key="thumb_quality",
    )

    st.divider()
    st.markdown(T("### अतिरिक्त सामान्य विकल्प", "### Extra Normal Options"))

    st.selectbox(
        T("डिफ़ॉल्ट क्रम (Default Sort)", "Default Sort"),
        ["Newest first", "Oldest first", "A → Z", "Z → A"],
        key="default_sort",
    )

    st.checkbox(
        T("ऐप बंद करने पर डेटा याद रखें (Remember Data)", "Remember Data after closing app"),
        key="remember_data",
    )

    c_save, c_reset = st.columns(2)
    with c_save:
        if st.button(T("💾 अभी सेव करें", "💾 Save Now")):
            save_persistent_state()
            st.success(T("✅ सेटिंग्स और पसंदीदा सेव हो गए!", "✅ Settings & Favorites saved!"))
    with c_reset:
        if st.button(T("🔄 डिफ़ॉल्ट पर रीसेट करें", "🔄 Reset to Defaults")):
            for k, v in DEFAULT_STATE.items():
                if k not in ("favorites", "active_video_id", "active_video_title"):
                    st.session_state[k] = v
            save_persistent_state()
            st.success(T("✅ डिफ़ॉल्ट पर सेट हो गया!", "✅ Reset to defaults!"))
            st.rerun()

    save_persistent_state()

# ---------- ABOUT ----------
with tab_about:
    st.subheader(T("ℹ️ ऐप के बारे में", "ℹ️ About this app"))
    st.markdown(
        T(
            """
            - **Channel**: Saraswati Digital Academy  
            - **Focus**: UP Board Class 10 — गणित, विज्ञान, हिंदी व्याकरण  
            - **Built with**: Streamlit + YouTube Data API v3  
            - **Fallback**: RSS feed (बिना API key भी चलता है)  
            - **Features**: Search, Subject filter, Year filter, Sort, Single Active In-App Player, Playlists, Favorites, 10 Normal Settings, Permanent Data Save  
            """,
            """
            - **Channel**: Saraswati Digital Academy  
            - **Focus**: UP Board Class 10 — Maths, Science, Hindi Grammar  
            - **Built with**: Streamlit + YouTube Data API v3  
            - **Fallback**: RSS feed (works without API key too)  
            - **Features**: Search, Subject filter, Year filter, Sort, Single Active In-App Player, Playlists, Favorites, 10 Normal Settings, Permanent Data Save  
            """,
        )
    )
    if api_failed_msg:
        st.warning(T("API attempt fail हुआ — RSS fallback चल रहा है।", "API attempt failed — using RSS fallback."))
    st.caption(f"Last loaded: {datetime.now().strftime('%d %b %Y, %I:%M %p')}")

st.divider()
st.caption("Made for Saraswati Digital Academy • Powered by Streamlit + YouTube Data API v3")