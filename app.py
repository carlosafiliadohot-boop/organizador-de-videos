import os
import io
import re
import gc
import json
import math
import hmac
import time
import uuid
import base64
import shutil
import zipfile
import tempfile
import threading
import subprocess
import unicodedata
from urllib.parse import quote
import requests
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Estúdio Pro Ultimate v4.2 — Automação de Vídeos IA", page_icon="🎬", layout="wide")

@st.cache_resource
def get_render_semaphore():
    return threading.Semaphore(2)

@st.cache_resource
def get_ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

# ================= AUTENTICAÇÃO SAAS (SECRETS + SUPABASE AUTOMÁTICO) =================
def verify_supabase_subscriber(email, password):
    try:
        sb_url = str(st.secrets.get("SUPABASE_URL", "")).strip().rstrip("/")
        sb_key = str(st.secrets.get("SUPABASE_KEY", "")).strip()
        if not sb_url or not sb_key:
            return False
        headers = {"apikey": sb_key, "Authorization": f"Bearer {sb_key}"}
        r = requests.get(
            f"{sb_url}/rest/v1/assinantes",
            headers=headers,
            params={"email": f"eq.{email}", "ativo": "eq.true", "select": "senha"},
            timeout=8
        )
        if r.status_code == 200 and r.json():
            db_pass = str(r.json()[0].get("senha", "")).strip()
            return bool(db_pass and hmac.compare_digest(password, db_pass))
    except Exception:
        pass
    return False

def check_saas_login():
    if st.session_state.get("authenticated", False):
        return

    admin_email, admin_pass = "", ""
    subscribers = {}
    has_supabase = False
    try:
        admin_email = str(st.secrets.get("ADMIN_EMAIL", "admin")).strip().lower()
        admin_pass = str(st.secrets.get("ADMIN_PASS", "")).strip()
        raw_subs = st.secrets.get("ASSINANTES", {})
        subscribers = {str(k).strip().lower(): str(v).strip() for k, v in dict(raw_subs).items()}
        has_supabase = bool(st.secrets.get("SUPABASE_URL", ""))
    except Exception:
        pass

    if not admin_pass and not subscribers and not has_supabase:
        st.warning("⚠️ Configure `ADMIN_EMAIL`, `ADMIN_PASS` e `[ASSINANTES]` em Manage app -> Settings -> Secrets!")
        st.stop()

    c1, c2, c3 = st.columns([1, 1.3, 1])
    with c2:
        st.markdown("## 🎬 Área de Membros — Estúdio Pro Ultimate")
        st.caption("Entre com o e-mail e a senha da sua assinatura ativa.")
        with st.form("saas_login_form"):
            u_email = st.text_input("📧 E-mail de acesso:", placeholder="seuemail@exemplo.com").strip().lower()
            u_pass = st.text_input("🔑 Senha:", type="password", placeholder="Sua senha")
            submit = st.form_submit_button("Acessar Estúdio", type="primary", use_container_width=True)

            if submit:
                p_clean = u_pass.strip()
                if admin_pass and hmac.compare_digest(u_email, admin_email) and hmac.compare_digest(p_clean, admin_pass):
                    st.session_state["authenticated"] = True
                    st.session_state["user_role"] = "admin"
                    st.session_state["user_email"] = u_email
                    st.rerun()
                elif (u_email in subscribers and hmac.compare_digest(p_clean, subscribers[u_email])) or verify_supabase_subscriber(u_email, p_clean):
                    st.session_state["authenticated"] = True
                    st.session_state["user_role"] = "subscriber"
                    st.session_state["user_email"] = u_email
                    st.rerun()
                else:
                    st.error("❌ E-mail ou senha inválidos (ou assinatura inativa).")
    st.stop()

check_saas_login()
# =====================================================================================

DEFAULT_CHAR_A = (
    "52-year-old Brazilian rural father, tanned skin, clean-shaven cheeks with thick dark-gray mustache, "
    "beige straw hat and solid navy-blue button-up shirt with rolled sleeves"
)
DEFAULT_CHAR_B = (
    "22-year-old Brazilian young woman, warm olive skin, shoulder-length dark brown curly hair, "
    "mustard-yellow ribbed t-shirt under a classic medium-blue denim jacket"
)
DEFAULT_VOICE_A = "adult male baritone voice (110 Hz), natural expressive delivery"
DEFAULT_VOICE_B = "young adult female voice (205 Hz), clear natural delivery"

for k_def, v_def in {
    "saved_script": "",
    "auto_cast_dna": "",
    "seo_kit_output": "",
    "auto_duration_min": 1,
    "dna_char_a": DEFAULT_CHAR_A,
    "dna_char_b": DEFAULT_CHAR_B,
    "dna_single_char": "",
    "voice_char_a": DEFAULT_VOICE_A,
    "voice_char_b": DEFAULT_VOICE_B,
    "uploader_reset_id": 0,
    "custom_audio_1to1_lock": False,
    "_pending_cast_sync": {},
    "stock_broll_zip_bytes": None,
    "stock_broll_summary": "",
    "direct_custom_mp4_bytes": None
}.items():
    if k_def not in st.session_state:
        st.session_state[k_def] = v_def

if st.session_state.get("_pending_cast_sync"):
    for _pk, _pv in st.session_state["_pending_cast_sync"].items():
        st.session_state[_pk] = _pv
    st.session_state["_pending_cast_sync"] = {}

LANGUAGES = {
    "🇧🇷 Português (Brasil)": {
        "sr_code": "pt-BR",
        "whisper_code": "pt",
        "name_en": "Brazilian Portuguese (pt-BR)",
        "end_keywords": [
            "grande abraco", "visitaria primeiro", "proximo video", "proximo dossie",
            "comente aqui", "ate a proxima", "qual dessas", "inscreva se",
            "ate o proximo video", "clique e compartilhe", "curta e compartilhe"
        ]
    },
    "🇪🇸 Espanhol (Latino/Neutro)": {
        "sr_code": "es-MX",
        "whisper_code": "es",
        "name_en": "Latin American Spanish (es-419)",
        "end_keywords": ["gran abrazo", "proximo video", "deja tu comentario", "hasta la proxima", "cual elegirias", "suscribete", "comparte"]
    },
    "🇺🇸 Inglês (EUA)": {
        "sr_code": "en-US",
        "whisper_code": "en",
        "name_en": "American English (en-US)",
        "end_keywords": ["next video", "leave a comment", "let us know in the comments", "thanks for watching", "see you next time", "subscribe", "like and share"]
    },
    "🇫🇷 Francês (França)": {
        "sr_code": "fr-FR",
        "whisper_code": "fr",
        "name_en": "French (fr-FR)",
        "end_keywords": ["prochaine video", "laissez un comentario", "a bientot", "merci d avoir regarde", "abonnez vous"]
    },
    "🇮🇹 Italiano (Itália)": {
        "sr_code": "it-IT",
        "whisper_code": "it",
        "name_en": "Italian (it-IT)",
        "end_keywords": ["prossimo video", "lascia un comentario", "a presto", "grazie per aver guardato", "iscriviti"]
    }
}

STYLE_PRESETS = {
    "Cinematográfico Realista 4K": (
        "Photorealistic 4K cinema B-roll footage, natural daylight, strictly authentic Brazilian inland geography and period-accurate details, single continuous camera shot, zero text, zero signs, zero banners, zero TV presenters on screen."
    ),
    "Cartoon 3D Pixar": (
        "High-end 3D stylized animated feature film look, vibrant colors, soft global illumination, fictional animated characters wearing strictly period-accurate clothing faithful to the story era (zero modern caps or anachronistic clothes), single continuous shot, zero text on screen."
    ),
    "Boneco Palito 2D": (
        "2D flat minimalist vector animation, consistent simple white stick figure characters dressed for the story context, clean background, single continuous shot, zero text on screen."
    ),
    "Personalizado (Definir abaixo)": ""
}


# ================= NÚCLEO COMPLETO ESTÚDIO PRO v4.2 (BLINDADO CONTRA CORTE) =================
import zlib as _zlib
_CORE_V42_B64 = (
    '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'
)
exec(compile(_zlib.decompress(base64.b64decode(_CORE_V42_B64)).decode('utf-8'), '<estudio_pro_v42>', 'exec'), globals())
# FIM DO ARQUIVO SAAS ULTIMATE v4.2 COMPLETO
