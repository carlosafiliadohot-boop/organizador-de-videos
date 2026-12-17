import os, io, re, json, math, hmac, base64, shutil, zipfile, tempfile, subprocess, unicodedata
import requests
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Estúdio Pro Ultimate v4.2 — Automação de Vídeos IA", page_icon="🎬", layout="wide")

@st.cache_resource
def get_ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

# ================= AUTENTICAÇÃO SAAS (SECRETS + SUPABASE) =================
def verify_supabase_subscriber(email, password):
    try:
        sb_url = str(st.secrets.get("SUPABASE_URL", "")).strip().rstrip("/")
        sb_key = str(st.secrets.get("SUPABASE_KEY", "")).strip()
        if not sb_url or not sb_key:
            return False
        r = requests.get(
            f"{sb_url}/rest/v1/assinantes",
            headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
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
    admin_email, admin_pass, subscribers, has_supabase = "", "", {}, False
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

    _, c2, _ = st.columns([1, 1.3, 1])
    with c2:
        st.markdown("## 🎬 Área de Membros — Estúdio Pro Ultimate v4.2")
        st.caption("Entre com o e-mail e a senha da sua assinatura ativa.")
        with st.form("saas_login_form"):
            u_email = st.text_input("📧 E-mail de acesso:", placeholder="seuemail@exemplo.com").strip().lower()
            u_pass = st.text_input("🔑 Senha:", type="password", placeholder="Sua senha")
            if st.form_submit_button("Acessar Estúdio", type="primary", use_container_width=True):
                p_clean = u_pass.strip()
                if admin_pass and hmac.compare_digest(u_email, admin_email) and hmac.compare_digest(p_clean, admin_pass):
                    st.session_state.update({"authenticated": True, "user_role": "admin", "user_email": u_email})
                    st.rerun()
                elif (u_email in subscribers and hmac.compare_digest(p_clean, subscribers[u_email])) or verify_supabase_subscriber(u_email, p_clean):
                    st.session_state.update({"authenticated": True, "user_role": "subscriber", "user_email": u_email})
                    st.rerun()
                else:
                    st.error("❌ E-mail ou senha inválidos (ou assinatura inativa).")
    st.stop()

check_saas_login()

DEFAULT_CHAR_A = "52-year-old Brazilian rural father, tanned skin, clean-shaven cheeks with thick dark-gray mustache, beige straw hat and solid navy-blue button-up shirt with rolled sleeves"
DEFAULT_CHAR_B = "22-year-old Brazilian young woman, warm olive skin, shoulder-length dark brown curly hair, mustard-yellow ribbed t-shirt under a classic medium-blue denim jacket"
DEFAULT_VOICE_A = "adult male baritone voice (110 Hz), natural expressive delivery"
DEFAULT_VOICE_B = "young adult female voice (205 Hz), clear natural delivery"

for k_def, v_def in {
    "saved_script": "", "auto_cast_dna": "", "seo_kit_output": "", "auto_duration_min": 1,
    "dna_char_a": DEFAULT_CHAR_A, "dna_char_b": DEFAULT_CHAR_B, "dna_single_char": "",
    "voice_char_a": DEFAULT_VOICE_A, "voice_char_b": DEFAULT_VOICE_B,
    "custom_audio_1to1_lock": False, "_pending_cast_sync": {},
    "stock_broll_zip_bytes": None, "stock_broll_summary": "", "direct_custom_mp4_bytes": None
}.items():
    if k_def not in st.session_state:
        st.session_state[k_def] = v_def

if st.session_state.get("_pending_cast_sync"):
    for _pk, _pv in st.session_state["_pending_cast_sync"].items():
        st.session_state[_pk] = _pv
    st.session_state["_pending_cast_sync"] = {}

LANGUAGES = {
    "🇧🇷 Português (Brasil)": {
        "sr_code": "pt-BR", "whisper_code": "pt", "name_en": "Brazilian Portuguese (pt-BR)",
        "end_keywords": ["grande abraco", "visitaria primeiro", "proximo video", "proximo dossie", "comente aqui", "ate a proxima", "qual dessas", "inscreva se", "ate o proximo video", "curta e compartilhe"]
    },
    "🇪🇸 Espanhol (Latino/Neutro)": {
        "sr_code": "es-MX", "whisper_code": "es", "name_en": "Latin American Spanish (es-419)",
        "end_keywords": ["gran abrazo", "proximo video", "deja tu comentario", "hasta la proxima", "cual elegirias", "suscribete", "comparte"]
    },
    "🇺🇸 Inglês (EUA)": {
        "sr_code": "en-US", "whisper_code": "en", "name_en": "American English (en-US)",
        "end_keywords": ["next video", "leave a comment", "thanks for watching", "see you next time", "subscribe", "like and share"]
    },
    "🇫🇷 Francês (França)": {
        "sr_code": "fr-FR", "whisper_code": "fr", "name_en": "French (fr-FR)",
        "end_keywords": ["prochaine video", "a bientot", "merci d avoir regarde", "abonnez vous"]
    },
    "🇮🇹 Italiano (Itália)": {
        "sr_code": "it-IT", "whisper_code": "it", "name_en": "Italian (it-IT)",
        "end_keywords": ["prossimo video", "a presto", "grazie per aver guardato", "iscriviti"]
    }
}

STYLE_PRESETS = {
    "Cinematográfico Realista 4K": "Photorealistic 4K cinema B-roll footage, natural daylight, strictly authentic Brazilian inland geography and period-accurate details, single continuous camera shot, zero text, zero signs, zero banners, zero TV presenters on screen.",
    "Cartoon 3D Pixar": "High-end 3D stylized animated feature film look, vibrant colors, soft global illumination, fictional animated characters wearing strictly period-accurate clothing faithful to the story era, single continuous shot, zero text on screen.",
    "Boneco Palito 2D": "2D flat minimalist vector animation, consistent simple white stick figure characters dressed for the story context, clean background, single continuous shot, zero text on screen.",
    "Personalizado (Definir abaixo)": ""
}

@st.cache_data
def build_chrome_extension_zip():
    manifest_dict = {
        "manifest_version": 3, "name": "Estudio Pro — Auto-Enviador Google Flow v2.0", "version": "2.0",
        "description": "Dispara automaticamente cenas em linha unica para o Google Flow.",
        "permissions": ["activeTab", "scripting", "storage"], "host_permissions": ["https://labs.google/*"],
        "content_scripts": [{"matches": ["https://labs.google/*"], "js": ["content.js"], "run_at": "document_idle"}]
    }
    js_code = """(function () {
  if (document.getElementById("estudio-pro-panel")) return;
  let isRunning = false, stopRequested = false;
  const panel = document.createElement("div");
  panel.id = "estudio-pro-panel";
  panel.style.cssText = "position:fixed;bottom:20px;right:20px;width:340px;background:#111827;color:#f9fafb;border:1px solid #374151;border-radius:12px;padding:14px;z-index:999999;font-family:system-ui,sans-serif;box-shadow:0 12px 30px rgba(0,0,0,0.55);font-size:13px;";
  panel.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><strong style="font-size:14px;color:#34d399;">Estudio Pro — Auto Flow v2.0</strong><button id="ep-min-btn" style="background:none;border:none;color:#9ca3af;cursor:pointer;font-size:16px;">—</button></div><div id="ep-body"><div style="margin-bottom:6px;color:#d1d5db;font-size:12px;">Cole abaixo o conteudo de <b>Prompts_Flow.txt</b>:</div><textarea id="ep-prompts" rows="5" placeholder="=== CENA 001 ===..." style="width:100%;box-sizing:border-box;background:#1f2937;color:#fff;border:1px solid #4b5563;border-radius:8px;padding:8px;font-size:12px;"></textarea><div style="display:flex;justify-content:space-between;align-items:center;margin:8px 0;"><label style="font-size:12px;color:#d1d5db;">Pausa entre cenas (seg):</label><input id="ep-delay" type="number" min="6" max="120" value="16" style="width:60px;background:#1f2937;color:#fff;border:1px solid #4b5563;border-radius:6px;padding:4px;text-align:center;"/></div><div style="display:flex;gap:8px;margin-top:8px;"><button id="ep-start" style="flex:1;background:#059669;color:#fff;border:none;border-radius:8px;padding:9px;font-weight:600;cursor:pointer;">Iniciar Fila v2.0</button><button id="ep-stop" style="background:#dc2626;color:#fff;border:none;border-radius:8px;padding:9px 12px;font-weight:600;cursor:pointer;display:none;">Parar</button></div><div id="ep-status" style="margin-top:8px;font-size:12px;color:#93c5fd;min-height:18px;">Pronto (Modo Linha Unica).</div></div>';
  document.body.appendChild(panel);
  const bodyDiv = document.getElementById("ep-body");
  document.getElementById("ep-min-btn").onclick = () => { bodyDiv.style.display = bodyDiv.style.display === "none" ? "block" : "none"; };
  function parseScenes(raw) {
    if (!raw || !raw.trim()) return [];
    const p = raw.split(/===\\s*CENA\\s*\\d+\\s*===/i).map(s => s.replace(/[\\r\\n]+/g, " ").replace(/\\s+/g, " ").trim()).filter(Boolean);
    return p.length > 0 ? p : [raw.replace(/[\\r\\n]+/g, " ").replace(/\\s+/g, " ").trim()];
  }
  function findFlowInput() {
    const els = [...document.querySelectorAll("textarea"), ...document.querySelectorAll('[contenteditable="true"]'), ...document.querySelectorAll('[role="textbox"]')];
    for (const el of els) { if (el.id === "ep-prompts") continue; const r = el.getBoundingClientRect(); if (r.width > 160 && r.height > 24) return el; }
    return null;
  }
  function setSingleLineText(el, cleanText) {
    el.focus();
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      const proto = el.tagName === "TEXTAREA" ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
      if (setter) setter.call(el, ""); else el.value = "";
      el.dispatchEvent(new Event("input", { bubbles: true }));
      if (setter) setter.call(el, cleanText); else el.value = cleanText;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      document.execCommand("selectAll", false, null); document.execCommand("delete", false, null);
      document.execCommand("insertText", false, cleanText);
      el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: cleanText }));
    }
  }
  function triggerSubmit(inputEl) {
    const btn = [...document.querySelectorAll("button")].find(b => {
      if (b.id.startsWith("ep-") || b.disabled) return false;
      const lb = ((b.innerText || "") + " " + (b.getAttribute("aria-label") || "") + " " + (b.textContent || "")).toLowerCase();
      return lb.includes("generate") || lb.includes("gerar") || lb.includes("create") || lb.includes("criar") || lb.includes("arrow_upward") || b.getAttribute("type") === "submit";
    });
    if (btn) { btn.click(); return; }
    inputEl.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  document.getElementById("ep-stop").onclick = () => { stopRequested = true; };
  document.getElementById("ep-start").onclick = async () => {
    if (isRunning) return;
    const scenes = parseScenes(document.getElementById("ep-prompts").value);
    const delaySec = Math.max(6, parseInt(document.getElementById("ep-delay").value || "16", 10));
    const statusEl = document.getElementById("ep-status");
    if (!scenes.length) { statusEl.innerText = "Cole os prompts primeiro!"; return; }
    if (!findFlowInput()) { statusEl.innerText = "Abra um projeto do Flow onde aparece a caixa de prompt!"; return; }
    isRunning = true; stopRequested = false;
    document.getElementById("ep-start").style.display = "none"; document.getElementById("ep-stop").style.display = "inline-block";
    for (let i = 0; i < scenes.length; i++) {
      if (stopRequested) break;
      const box = findFlowInput();
      if (!box) { await sleep(4000); i--; continue; }
      statusEl.innerText = "Preenchendo cena " + (i + 1) + "/" + scenes.length + "...";
      setSingleLineText(box, scenes[i]); await sleep(1400); triggerSubmit(box);
      if (i < scenes.length - 1 && !stopRequested) {
        for (let s = delaySec; s > 0; s--) { if (stopRequested) break; statusEl.innerText = "Cena " + (i + 1) + "/" + scenes.length + " enviada! Proxima em " + s + "s..."; await sleep(1000); }
      }
    }
    isRunning = false; document.getElementById("ep-start").style.display = "inline-block"; document.getElementById("ep-stop").style.display = "none";
    statusEl.innerText = stopRequested ? "Fila pausada." : "Todas as " + scenes.length + " cenas enviadas!";
  };
})();"""
    mem_zip = io.BytesIO()
    with zipfile.ZipFile(mem_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Extensao_Estudio_Pro_Flow_v2/manifest.json", json.dumps(manifest_dict, indent=2))
        zf.writestr("Extensao_Estudio_Pro_Flow_v2/content.js", js_code)
    return mem_zip.getvalue()

def sanitize_visual_for_veo_safety(vis_en, is_narration_broll=False):
    if not vis_en:
        return ""
    s = re.sub(r'\bPixar[-\s]*style\b', '3D stylized animated', vis_en, flags=re.IGNORECASE)
    s = re.sub(r'\bDisney\b', 'animated', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(?:dead|corpse|bloody|bleeding|kills|killing)\b', 'defeated', s, flags=re.IGNORECASE)
    s = re.sub(r'\blies motionless\b', 'kneels defeated on the ground', s, flags=re.IGNORECASE)
    if is_narration_broll:
        s = re.sub(r'\b(?:snow|snowy|snowfall|blizzard|icy|freezing winter|frosted)\b', 'misty green coffee hills at dawn', s, flags=re.IGNORECASE)
        s = re.sub(r'\b(?:TV presenter|news anchor|host speaking|youtuber|pointing at map|thumbs up|subscribe button)\b', 'cinematic B-roll view', s, flags=re.IGNORECASE)
        s = re.sub(r'\b(?:wooden sign|welcome sign|road sign|billboard|banner with text|family watching TV|signing document|writing in notebook|ambulance.*?(?:text|letters|wording)|hospital.*?(?:sign|corridor)|split[-\s]*screen|holding smartphone|smartphone screen)\b', 'scenic inland Brazilian street and green hills view', s, flags=re.IGNORECASE)
        s = re.sub(r'\b(?:ocean|seashore|beach|coastal cliffs|rio de janeiro|copacabana|sugarloaf)\b', 'inland freshwater river valley and green cerrado hills, strictly landlocked, zero ocean', s, flags=re.IGNORECASE)
        s = re.sub(r'\b(?:heavy black smoke|polluting smokestacks|smog)\b', 'clean modern textile workshop', s, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', s).strip()

def fix_pronunciation(text, lang_label):
    if not text:
        return ""
    t = text.strip()
    if "Português" in lang_label:
        known_acronyms = {"IBGE", "UFJF", "UFU", "UFMG", "UFV", "UFSJ", "IDH", "PIB", "ONU", "EUA", "SUS", "CPF", "CNPJ"}
        t = re.sub(r'\b[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ]{4,}\b', lambda m: m.group(0) if m.group(0) in known_acronyms else m.group(0).capitalize(), t)
        reps = [
            (r'\binscreva[-\s]*on[-\s]*se\b', 'inscreva-se'), (r'\bEUA\b', 'Estados Unidos'),
            (r'\bIBGE\b', 'I B G E'), (r'\bUFJF\b', 'U F J F'), (r'\bUFU\b', 'U F U'),
            (r'\bUFMG\b', 'U F M G'), (r'\bIDH\b', 'I D H'), (r'\bPIB\b', 'P I B'),
            (r'\bBH\b', 'Belo Horizonte'), (r'\bJF\b', 'Juiz de Fora'), (r'\bMG\b', 'Minas Gerais'),
            (r'\bBR[-\s]*040\b', 'B R zero quarenta'), (r'\bBR[-\s]*(\d+)\b', r'B R \1'),
            (r'R\$\s*(\d+)', r'\1 reais'), (r'US\$\s*(\d+)', r'\1 dólares'),
            (r'(\d+)\s*kg\b', r'\1 quilos'), (r'(\d+)\s*km/h\b', r'\1 quilômetros por hora'),
            (r'(\d+)\s*km\b', r'\1 quilômetros'), (r'(\d+)\s*m²\b', r'\1 metros quadrados'),
            (r'(\d+)\s*%', r'\1 por cento')
        ]
        for pat, rep in reps:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE if any(k in pat for k in ('BR', 'km', 'kg', 'inscreva')) else 0)
    return re.sub(r'\s+', ' ', t).strip()

def get_compact_voice_profile(gender_choice, custom_voice_desc=""):
    extra = f", {custom_voice_desc.strip()}" if custom_voice_desc.strip() else ""
    if "Masculina" in gender_choice:
        return f"MANDATORY CONTINUOUS VOICEOVER by the EXACT SAME adult male studio narrator (deep chest-resonant baritone 115 Hz, warm studio mic{extra}; ZERO silence, ZERO extra improvised words, NEVER use female or child voices)"
    return f"MANDATORY CONTINUOUS VOICEOVER by the EXACT SAME adult female studio narrator (smooth mezzo-soprano 195 Hz, warm studio mic{extra}; ZERO silence, ZERO extra improvised words, NEVER use male or child voices)"

def clean_markdown(txt):
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.DOTALL).strip()
    txt = re.sub(r"^```[a-zA-Z]*\n?", "", txt)
    return re.sub(r"\n?```$", "", txt).strip()

def get_available_groq_models(clean_key, vision_only=False):
    try:
        r_m = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {clean_key}"}, timeout=15)
        if r_m.status_code == 200:
            raw_ids = [m["id"] for m in r_m.json().get("data", []) if "id" in m]
            skip = ("whisper", "guard", "tts", "playai", "orpheus", "embed", "safeguard", "allam")
            chat_models = [mid for mid in raw_ids if not any(sw in mid.lower() for sw in skip)]
            if vision_only:
                vis = [mid for mid in chat_models if any(vk in mid.lower() for vk in ("llama-4", "scout", "maverick", "vision"))]
                if vis:
                    return vis
            chat_models.sort(key=lambda m: 0 if any(k in m.lower() for k in ("llama-4", "maverick", "scout")) else (1 if "70b" in m.lower() else 2))
            if chat_models:
                return chat_models
    except Exception:
        pass
    return ["meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"]

def call_llm_text(system_msg, user_prompt, api_key, temperature=0.35):
    clean_key = (api_key or "").strip()
    if not clean_key:
        return "", "⚠️ Cole a sua Chave Gratuita da Groq (começando com gsk_...) no topo direito!"
    last_error = ""
    if clean_key.startswith("gsk_"):
        headers_groq = {"Authorization": f"Bearer {clean_key}", "Content-Type": "application/json"}
        for groq_model in get_available_groq_models(clean_key)[:5]:
            try:
                r_groq = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions", headers=headers_groq,
                    json={"model": groq_model, "messages": [{"role": "system", "content": system_msg}, {"role": "user", "content": user_prompt}], "temperature": temperature, "max_tokens": 7500},
                    timeout=90
                )
                if r_groq.status_code == 200:
                    out = clean_markdown(r_groq.json()["choices"][0]["message"]["content"])
                    if len(out) >= 10:
                        return out, None
                else:
                    last_error = f"HTTP {r_groq.status_code}: {r_groq.text[:160]}"
            except Exception as e_g:
                last_error = str(e_g)
        return "", f"❌ Erro na chave Groq: {last_error}"

    for model_id in ["gemini-2.5-flash", "gemini-2.0-flash"]:
        try:
            r_gem = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={clean_key}",
                headers={"Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": f"{system_msg}\n\n{user_prompt}"}]}], "generationConfig": {"temperature": temperature}},
                timeout=90
            )
            if r_gem.status_code == 200:
                out = clean_markdown(r_gem.json()["candidates"][0]["content"]["parts"][0]["text"])
                if len(out) >= 10:
                    return out, None
            else:
                last_error = f"HTTP {r_gem.status_code}"
        except Exception as e_req:
            last_error = str(e_req)
    return "", f"❌ Chave inválida ({last_error})."

def analyze_character_photo(uploaded_img, api_key):
    clean_key = (api_key or "").strip()
    if not clean_key:
        return None, "⚠️ Informe sua chave API no topo!"
    img_bytes = uploaded_img.getvalue()
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        im.thumbnail((1024, 1024))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        img_bytes = buf.getvalue()
    except Exception:
        pass
    b64_data = base64.b64encode(img_bytes).decode("utf-8")
    vp = "Analyze this image and write ONE concise visual identity sentence in English (30-45 words): exact colors, shape/texture, or age/skin/hair/outfit if human. Output ONLY the sentence."
    if clean_key.startswith("gsk_"):
        for v_mod in get_available_groq_models(clean_key, vision_only=True)[:3]:
            try:
                rv = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {clean_key}", "Content-Type": "application/json"},
                    json={"model": v_mod, "messages": [{"role": "user", "content": [{"type": "text", "text": vp}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_data}"}}]}], "temperature": 0.1, "max_tokens": 200},
                    timeout=45
                )
                if rv.status_code == 200:
                    return re.sub(r'\s+', ' ', clean_markdown(rv.json()["choices"][0]["message"]["content"])).strip(), None
            except Exception:
                pass
    return None, "Não foi possível analisar a foto."

def get_audio_duration_sec(audio_path, ffmpeg_exe):
    res = subprocess.run([ffmpeg_exe, '-i', audio_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
    return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 60.0

def transcribe_uploaded_audio_chunks(audio_path, sr_lang_code, whisper_lang, api_key, ffmpeg_exe):
    dur = get_audio_duration_sec(audio_path, ffmpeg_exe)
    num_chunks = max(1, math.ceil(dur / 8.0))
    clean_key = (api_key or "").strip()
    work_dir = tempfile.mkdtemp()
    blocks = []
    try:
        if clean_key.startswith("gsk_"):
            wav_full = os.path.join(work_dir, "full_12k.wav")
            subprocess.run([ffmpeg_exe, '-y', '-i', audio_path, '-vn', '-acodec', 'pcm_s16le', '-ar', '12000', '-ac', '1', wav_full], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(wav_full) and os.path.getsize(wav_full) < 24 * 1024 * 1024:
                with open(wav_full, "rb") as wf:
                    r_w = requests.post(
                        "https://api.groq.com/openai/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {clean_key}"},
                        files={"file": ("audio.wav", wf, "audio/wav")},
                        data={"model": "whisper-large-v3-turbo", "language": whisper_lang, "response_format": "verbose_json", "timestamp_granularities[]": "word"},
                        timeout=90
                    )
                if r_w.status_code == 200:
                    w_json = r_w.json()
                    buckets = [[] for _ in range(num_chunks)]
                    for w_obj in (w_json.get("words") or []):
                        mid_t = max(0.0, ((w_obj.get("start", 0.0) or 0.0) + (w_obj.get("end", 0.0) or 0.0)) / 2.0 - 0.35)
                        buckets[min(num_chunks - 1, int(mid_t // 8.0))].append(w_obj.get("word", ""))
                    if any(buckets):
                        for i in range(num_chunks):
                            s = i * 8
                            piece = re.sub(r'\s+', ' ', " ".join(buckets[i]).strip()) or f"Continuação visual da cena {i + 1}"
                            blocks.append(f"[{s // 60:02d}:{s % 60:02d} - {(s + 8) // 60:02d}:{(s + 8) % 60:02d}]\nLOCUÇÃO: {piece}")
                        return "\n\n".join(blocks), dur, num_chunks
        import speech_recognition as sr
        rec = sr.Recognizer()
        for i in range(num_chunks):
            s = i * 8
            wc = os.path.join(work_dir, f"c_{i}.wav")
            subprocess.run([ffmpeg_exe, '-y', '-ss', str(s), '-i', audio_path, '-t', '8.0', '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1', wc], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with sr.AudioFile(wc) as src:
                    piece = rec.recognize_google(rec.record(src), language=sr_lang_code)
            except Exception:
                piece = f"Continuação visual da cena {i + 1}"
            blocks.append(f"[{s // 60:02d}:{s % 60:02d} - {(s + 8) // 60:02d}:{(s + 8) % 60:02d}]\nLOCUÇÃO: {piece}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return "\n\n".join(blocks), dur, num_chunks

# ======= CIDADES REAIS: WIKIMEDIA COMMONS + PEXELS + PIXABAY (v4.2) =======
STOCK_BLOCK_WORDS = (
    "green screen", "chroma", "subscribe", "vote", "ballot", "sign", "text", "billboard", "shopping",
    "blimp", "airship", "cargo ship", "container ship", "snow", "snowy", "blizzard", "beach", "bikini",
    "black and white", "monochrome", "udders", "cow udder", "cartoon", "animation", "3d render", "logo",
    "banner", "coat of arms", "flag of", "map of", "diagram", "coca-cola", "coca cola", "cinemais",
    "cinema", "theater", "theatre", "mall", "ambulance", "hospital", "split screen", "smartphone",
    "2014", "2015", "2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"
)

COMMON_CITY_CANDIDATES = [
    "Montes Claros", "Governador Valadares", "Juiz de Fora", "Uberlândia", "Uberlandia",
    "Belo Horizonte", "Pouso Alegre", "Varginha", "Ipatinga", "Teófilo Otoni", "Teofilo Otoni",
    "Poços de Caldas", "Pocos de Caldas", "Sete Lagoas", "Divinópolis", "Divinopolis",
    "Ouro Preto", "Tiradentes", "Diamantina", "São João del-Rei", "Sao Joao del-Rei",
    "Juruaia", "Lavras", "Passos", "Araguari", "Patos de Minas", "Itabira", "Conselheiro Lafaiete",
    "Capitólio", "Capitolio", "Furnas", "Guapé", "Guape", "Boa Esperança", "Três Marias", "Formiga", "Rifaina"
]

def _is_clean_stock_hit(label_text, video_url=""):
    hay = f"{label_text} {video_url}".lower()
    return not any(bad in hay for bad in STOCK_BLOCK_WORDS)

def _detect_cities_in_text(text, topic_hint=""):
    found = []
    combined = f"{topic_hint} {text}"
    for c_name in COMMON_CITY_CANDIDATES:
        if re.search(r'\b' + re.escape(c_name) + r'\b', combined, flags=re.IGNORECASE) and c_name not in found:
            found.append(c_name)
    return found

def search_wikimedia_city_media(query_text, used_urls=None):
    if used_urls is None:
        used_urls = set()
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers={"User-Agent": "EstudioProVideoBot/4.2 (contact@estudiopro.app)"},
            params={"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query_text}", "gsrnamespace": "6", "gsrlimit": "15", "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": "1280", "format": "json"},
            timeout=14
        )
        if r.status_code == 200:
            candidates = []
            for _, pdata in r.json().get("query", {}).get("pages", {}).items():
                title_p = pdata.get("title", "")
                if not _is_clean_stock_hit(title_p) or any(ext in title_p.lower() for ext in (".svg", ".gif", ".tiff", ".tif", ".ogg", ".webm")):
                    continue
                ii = (pdata.get("imageinfo") or [{}])[0]
                w, h, url = ii.get("width") or 0, ii.get("height") or 0, ii.get("thumburl") or ii.get("url") or ""
                if url and url not in used_urls and w >= 640 and h >= 360 and _is_clean_stock_hit(title_p, url):
                    candidates.append((w * h, url))
            candidates.sort(key=lambda x: x[0], reverse=True)
            if candidates:
                used_urls.add(candidates[0][1])
                return ("photo", candidates[0][1])
    except Exception:
        pass
    return None

def generate_stock_search_queries(scenes, topic_hint, api_key):
    clean_key = (api_key or "").strip()
    cities_all = _detect_cities_in_text(" ".join(s.get("spoken", "") for s in scenes), topic_hint)
    base_topic = re.sub(r'[^a-zA-Z0-9\s]', ' ', topic_hint or "Minas Gerais Brazil").strip()
    fallback_q = f"{base_topic} cidade".strip() if base_topic else "Minas Gerais cidade"
    if not clean_key:
        return [f"{(_detect_cities_in_text(sc.get('spoken', ''), topic_hint) or [cities_all[idx % len(cities_all)] if cities_all else fallback_q])[0]} Minas Gerais" for idx, sc in enumerate(scenes)]
    all_map = {}
    for start in range(0, len(scenes), 25):
        batch = scenes[start:start + 25]
        lines = [f"{start + i + 1}|CityHint: {', '.join(_detect_cities_in_text(sc.get('spoken', ''), topic_hint)) or topic_hint}|Speech: {sc.get('spoken', '')}" for i, sc in enumerate(batch)]
        user_p = f"Topic: '{topic_hint}'\nWrite a 3-to-5 word search query per item combining the real Brazilian city name with landmarks/parks/streets/hills. NEVER use: vote, subscribe, sign, cinema, mall, ambulance, snow, beach.\nFormat: NUMBER|query\n\n" + "\n".join(lines)
        out_txt, err = call_llm_text("Output ONLY 'NUMBER|query' lines.", user_p, clean_key, temperature=0.2)
        if not err and out_txt:
            for ln in out_txt.splitlines():
                m = re.match(r'^\s*(\d+)\s*\|\s*(.+)$', ln.strip())
                if m and len(m.group(2).strip()) >= 3:
                    all_map[int(m.group(1))] = re.sub(r'[^\w\sÀ-ÿ-]', ' ', m.group(2)).strip()
    return [all_map.get(idx + 1, f"{(_detect_cities_in_text(scenes[idx].get('spoken', ''), topic_hint) or [fallback_q])[0]} Minas Gerais") for idx in range(len(scenes))]

def search_pexels_media(query, pexels_key, is_vertical=False, used_urls=None):
    if not pexels_key:
        return None
    if used_urls is None:
        used_urls = set()
    headers = {"Authorization": pexels_key.strip()}
    orient = "portrait" if is_vertical else "landscape"
    try:
        rv = requests.get("https://api.pexels.com/videos/search", headers=headers, params={"query": query, "per_page": 8, "orientation": orient}, timeout=12)
        if rv.status_code == 200:
            for vid in rv.json().get("videos", []):
                p_url = vid.get("url", "")
                if not _is_clean_stock_hit(p_url):
                    continue
                mp4s = [vf for vf in vid.get("video_files", []) if vf.get("file_type") == "video/mp4" and vf.get("link") and vf.get("link") not in used_urls and _is_clean_stock_hit(p_url, vf.get("link", ""))]
                mp4s.sort(key=lambda x: abs((x.get("width") or 1280) - (720 if is_vertical else 1280)))
                if mp4s:
                    used_urls.add(mp4s[0]["link"])
                    return ("video", mp4s[0]["link"])
    except Exception:
        pass
    try:
        rp = requests.get("https://api.pexels.com/v1/search", headers=headers, params={"query": query, "per_page": 8, "orientation": orient}, timeout=12)
        if rp.status_code == 200:
            for ph in rp.json().get("photos", []):
                if not _is_clean_stock_hit(f"{ph.get('alt', '')} {ph.get('url', '')}"):
                    continue
                url = (ph.get("src") or {}).get("large2x") or (ph.get("src") or {}).get("large")
                if url and url not in used_urls:
                    used_urls.add(url)
                    return ("photo", url)
    except Exception:
        pass
    return None

def search_pixabay_media(query, pixabay_key, is_vertical=False, used_urls=None):
    if not pixabay_key:
        return None
    if used_urls is None:
        used_urls = set()
    key_c = pixabay_key.strip()
    try:
        rv = requests.get("https://pixabay.com/api/videos/", params={"key": key_c, "q": query, "per_page": 8, "safesearch": "true"}, timeout=12)
        if rv.status_code == 200:
            for hit in rv.json().get("hits", []):
                t_txt = f"{hit.get('tags', '')} {hit.get('pageURL', '')}"
                if not _is_clean_stock_hit(t_txt):
                    continue
                for k_sz in ("medium", "large", "small"):
                    u = (hit.get("videos") or {}).get(k_sz, {}).get("url")
                    if u and u not in used_urls and _is_clean_stock_hit(t_txt, u):
                        used_urls.add(u)
                        return ("video", u)
    except Exception:
        pass
    return None

def render_stock_broll_zip(scenes, topic_hint, active_api_key, pexels_key, pixabay_key, is_vertical, ffmpeg_exe):
    queries = generate_stock_search_queries(scenes, topic_hint, active_api_key)
    out_w, out_h = (720, 1280) if is_vertical else (1280, 720)
    clip_dur, frames_n = 7.0, 210
    work_dir = tempfile.mkdtemp()
    zip_buf = io.BytesIO()
    built_count, city_real_count, used_urls = 0, 0, set()
    try:
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx, q_str in enumerate(queries):
                media_item = None
                sc_cities = _detect_cities_in_text(scenes[idx].get("spoken", ""), topic_hint)
                if sc_cities:
                    media_item = search_wikimedia_city_media(f"{sc_cities[0]} Minas Gerais", used_urls) or search_wikimedia_city_media(sc_cities[0], used_urls)
                    if media_item:
                        city_real_count += 1
                if not media_item and pexels_key:
                    media_item = search_pexels_media(q_str, pexels_key, is_vertical, used_urls)
                if not media_item and pixabay_key:
                    media_item = search_pixabay_media(q_str, pixabay_key, is_vertical, used_urls)
                if not media_item:
                    media_item = search_wikimedia_city_media(q_str, used_urls) or search_wikimedia_city_media("Minas Gerais cidade", used_urls)

                out_clip = os.path.join(work_dir, f"Cena_{idx + 1:03d}.mp4")
                ok_clip = False
                if media_item:
                    m_type, m_url = media_item
                    raw_path = os.path.join(work_dir, f"raw_{idx}{'.mp4' if m_type == 'video' else '.jpg'}")
                    try:
                        r_dl = requests.get(m_url, headers={"User-Agent": "EstudioProVideoBot/4.2"}, timeout=22)
                        if r_dl.status_code == 200 and len(r_dl.content) > 1500:
                            with open(raw_path, "wb") as f_raw:
                                f_raw.write(r_dl.content)
                            if m_type == "video":
                                vf_str = f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},fps=30"
                                cmd = [ffmpeg_exe, "-y", "-stream_loop", "-1", "-i", raw_path, "-t", str(clip_dur), "-vf", vf_str, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-an", "-movflags", "+faststart", out_clip]
                            else:
                                x_expr = f"(iw-iw/zoom)*(on/{frames_n})" if idx % 2 == 0 else f"(iw-iw/zoom)*(1-(on/{frames_n}))"
                                vf_str = f"scale={int(out_w*1.24)}:{int(out_h*1.24)},zoompan=z='min(zoom+0.0012,1.18)':x='{x_expr}':y='ih/2-(ih/zoom/2)':d={frames_n}:s={out_w}x{out_h}:fps=30"
                                cmd = [ffmpeg_exe, "-y", "-loop", "1", "-i", raw_path, "-t", str(clip_dur), "-vf", vf_str, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-an", "-movflags", "+faststart", out_clip]
                            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=35)
                            ok_clip = os.path.exists(out_clip) and os.path.getsize(out_clip) > 2000
                    except Exception:
                        ok_clip = False
                if not ok_clip:
                    subprocess.run([ffmpeg_exe, "-y", "-f", "lavfi", "-i", f"color=c=#1e293b:s={out_w}x{out_h}:d={clip_dur}:r=30", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", out_clip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                    ok_clip = os.path.exists(out_clip)
                if ok_clip:
                    zf.write(out_clip, arcname=f"Cena_{idx + 1:03d}.mp4")
                    built_count += 1
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return zip_buf.getvalue(), built_count, city_real_count

# ======= ROTEIRO, SEO & DIRETOR ANTI-REPETIÇÃO v4.2 =======
def generate_auto_cast_dna(topic, raw_script_sample, style_choice, api_key):
    clean_key = (api_key or "").strip()
    if not clean_key:
        return ""
    p_cast = (
        f"Topic: '{topic}'\nScript:\n{raw_script_sample[:1600]}\n\n"
        f"If this is a city/geography/multi-place documentary, output ONLY 'NONE'. "
        f"If it features a recurring character or specific dish/product, write ONE English visual lock sentence (max 40 words)."
    )
    out, err = call_llm_text("Output ONLY 'NONE' or one concise English sentence.", p_cast, clean_key, temperature=0.1)
    return "" if (err or not out or out.strip().upper().startswith("NONE")) else sanitize_visual_for_veo_safety(re.sub(r'[\r\n"]+', ' ', out).strip())

def generate_ai_script(title, num_scenes, lang_label, style_choice, audio_mode, aspect_framing, char_a_desc="", char_b_desc="", single_char_desc="", api_key=""):
    lang_en = LANGUAGES[lang_label]["name_en"]
    if "Diálogo" in audio_mode:
        prompt_text = (
            f"Write an authentic {num_scenes}-scene dialogue script (8s per scene) for '{title}' ({aspect_framing}).\n"
            f"Character A: {char_a_desc or 'Main Character A'}\nCharacter B: {char_b_desc or 'Main Character B'}\n"
            f"Format strictly:\n[00:00 - 00:08]\n[CENA: English shot description, zero text]\nPERSONAGEM A: Line in {lang_en} (12-17 words)."
        )
    else:
        prompt_text = (
            f"Write an engaging {num_scenes}-scene documentary/story script (8s per scene) for '{title}' in {lang_en}.\n"
            f"Visuals: pure B-roll faithful to inland Brazil/topic (ZERO presenters, ZERO signs/text, ZERO ocean in inland cities, ZERO repeated shots).\n"
            f"Format strictly:\n[00:00 - 00:08]\n[CENA: Distinct English continuous shot description, zero text]\nLOCUÇÃO: Narration in {lang_en} (14-18 words)."
        )
    out, err = call_llm_text("Output ONLY the formatted scenes.", prompt_text, api_key, temperature=0.26)
    if err:
        return "", err
    lines_fixed = []
    for ln in out.splitlines():
        if re.match(r'^(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|PERSONAGEM\s*[AB12])\s*:', ln.strip(), re.IGNORECASE):
            p1, b1 = ln.split(":", 1)
            lines_fixed.append(f"{p1.strip()}: {fix_pronunciation(b1, lang_label)}")
        else:
            lines_fixed.append(ln)
    return "\n".join(lines_fixed), None

def generate_seo_and_thumbnail_kit(title, script_text, lang_label, aspect_label, style_choice, char_dna, api_key):
    lang_en = LANGUAGES[lang_label]["name_en"]
    orient = "9:16 vertical cover" if "9:16" in aspect_label else "16:9 horizontal YouTube Thumbnail"
    seo_prompt = (
        f"Topic: '{title}'\nScript:\n{script_text[:3500]}\n\nGenerate in {lang_en} (Image Prompt in English):\n"
        f"1. 🔥 5 TÍTULOS MAGNÉTICOS DE ALTO CTR\n2. 📝 DESCRIÇÃO OTIMIZADA COM SEO + CAPÍTULOS (00:00)\n"
        f"3. 🏷️ 20 TAGS DE ALTO VOLUME\n4. 🖼️ PROMPT PRONTO PARA CAPA / THUMBNAIL ({orient}, English, zero gibberish text)"
    )
    return call_llm_text("You are a YouTube growth strategist.", seo_prompt, api_key, temperature=0.5)

def split_spoken_into_8s_chunks(spoken_text, max_words=18):
    if len(spoken_text.split()) <= max_words + 2:
        return [spoken_text.strip()]
    raw_chunks = []
    for sent in re.split(r'(?<=[.!?])\s+', spoken_text.strip()):
        sent = sent.strip()
        if not sent:
            continue
        if len(sent.split()) <= max_words:
            raw_chunks.append(sent)
        else:
            curr = ""
            for cl in re.split(r'(?<=[;:—,])\s+|\s+(?=—)', sent):
                cl = cl.strip()
                if not cl:
                    continue
                cand = f"{curr} {cl}".strip() if curr else cl
                if len(cand.split()) <= max_words:
                    curr = cand
                else:
                    if curr:
                        raw_chunks.append(curr)
                    cw = cl.split()
                    if len(cw) <= max_words + 2:
                        curr = cl
                    else:
                        step = max(12, min(max_words, math.ceil(len(cw) / math.ceil(len(cw) / max_words))))
                        for i in range(0, len(cw), step):
                            part = " ".join(cw[i:i + step])
                            if i + step < len(cw):
                                raw_chunks.append(part)
                            else:
                                curr = part
            if curr:
                raw_chunks.append(curr)
    merged = []
    for ch in raw_chunks:
        if merged and (len(ch.split()) < 8 or len(merged[-1].split()) < 9) and (len(merged[-1].split()) + len(ch.split()) <= 22):
            merged[-1] = f"{merged[-1]} {ch}".strip()
        else:
            merged.append(ch)
    return merged

def clean_visual_for_flow(vis_text):
    if not vis_text:
        return ""
    v = re.sub(r'(?:texto|placar|mapa|placa|letreiro|tela\s+final)[^,\]]*?(?:na tela|piscando|animado)?\s*:?\s*["“”]?.*?["“”]?(?:$|\+|/)', '', vis_text, flags=re.IGNORECASE).strip(" /+-:,")
    return sanitize_visual_for_veo_safety(v, is_narration_broll=True) if len(v) >= 8 else ""

def looks_non_english_visual(text):
    if not text or re.search(r'[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]', text):
        return True
    norm_t = ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if unicodedata.category(c) != 'Mn')
    return bool(re.search(r'\b(vista|aerea|imagem|imagens|tela|dividida|predios|cidade|ruas|morros|carretas|comercio|feiras|padarias|por do sol|camera|mostrando|pessoas|familias|centro|bairro|vale|placar|placa|fabrica)\b', norm_t))

def extract_scenes_for_prompts(raw_script, lang_label, preserve_1to1_blocks=False, allow_empty_speech=False):
    if not raw_script or not raw_script.strip():
        return []
    if re.search(r'===\s*CENA\s*\d+\s*===', raw_script, re.IGNORECASE):
        direct = []
        for pp in re.split(r'===\s*CENA\s*\d+\s*===', raw_script, flags=re.IGNORECASE):
            m_q = re.findall(r'"([^"]{3,})"', pp.strip())
            if m_q:
                direct.append({"visual": "Cinematic continuous shot", "raw_visual_hint": "", "spoken": fix_pronunciation(m_q[-1].strip(), lang_label), "speaker": "NARRATOR", "needs_ai_visual": False})
        if direct:
            return direct

    pre = raw_script.strip()
    pre = re.sub(r'(?<!^)\n*(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])', r'\n\n\1', pre)
    pre = re.sub(r'(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])\s*\n+\s*', r'\1\n', pre)
    pre = re.sub(r'(?<!\]\n)\n*(\[(?:CENA|SCENE)\s*:)', r'\n\n\1', pre, flags=re.IGNORECASE)
    pre = re.sub(r'(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])\s*\n+\s*(\[(?:CENA|SCENE)\s*:)', r'\1\n\2', pre, flags=re.IGNORECASE)
    pre = re.sub(r'(\[(?:CENA|SCENE)\s*:[^\]]*\])\s*\n+\s*(?=(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala|PERSONAGEM))', r'\1\n', pre, flags=re.IGNORECASE)

    scenes, pending_orphan_visual = [], ""
    for block in re.split(r'\n\s*\n', pre.strip()):
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        visual, spoken_parts, speaker_tag = "", [], "NARRATOR"
        for line in lines:
            if re.match(r'^\[?\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?\]?$', line):
                continue
            if re.match(r'^(?:ROUND\s*\d+|ABERTURA|VEREDITO\s+FINAL|ENCERRAMENTO|INTRODU[ÇC][ÃA]O|CAP[ÍI]TULO\s*\d+|PARTE\s*\d+)\b', line, re.IGNORECASE) and ":" not in line:
                continue
            m_cena = re.search(r'^\[?(?:CENA|SCENE)\s*:\s*(.+?)\]?$', line, re.IGNORECASE)
            m_pa = re.search(r'^PERSONAGEM\s*(?:A|1)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)
            m_pb = re.search(r'^PERSONAGEM\s*(?:B|2)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)
            m_loc = re.search(r'^(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)
            if m_cena:
                visual = clean_visual_for_flow(m_cena.group(1).strip())
            elif m_pa:
                speaker_tag = "A"; spoken_parts.append(fix_pronunciation(m_pa.group(1).strip(), lang_label))
            elif m_pb:
                speaker_tag = "B"; spoken_parts.append(fix_pronunciation(m_pb.group(1).strip(), lang_label))
            elif m_loc:
                speaker_tag = "NARRATOR"; spoken_parts.append(fix_pronunciation(m_loc.group(1).strip(), lang_label))
            else:
                spoken_parts.append(fix_pronunciation(line, lang_label))
        if not visual and pending_orphan_visual:
            visual, pending_orphan_visual = pending_orphan_visual, ""
        full_spoken = " ".join(p for p in spoken_parts if p).strip()
        if not full_spoken and visual and not allow_empty_speech:
            pending_orphan_visual = visual; continue
        if not full_spoken and not visual:
            continue
        chunks = ([full_spoken] if full_spoken else [""]) if preserve_1to1_blocks else (split_spoken_into_8s_chunks(full_spoken, 18) if full_spoken else [""])
        for c_idx, ch_txt in enumerate(chunks):
            if not ch_txt.strip() and not allow_empty_speech:
                continue
            if visual.strip() and c_idx == 0 and not looks_non_english_visual(visual):
                varied_vis, needs_ai = visual, False
            else:
                varied_vis, needs_ai = "", True
            scenes.append({"visual": varied_vis, "raw_visual_hint": visual if c_idx == 0 else "", "spoken": ch_txt, "speaker": speaker_tag, "needs_ai_visual": needs_ai})
    return scenes

def enrich_scenes_with_ai_visuals(scenes, topic_hint, style_choice, audio_mode, char_lock_desc, api_key, progress_placeholder=None):
    pending_indices = [i for i, sc in enumerate(scenes) if sc.get("needs_ai_visual")]
    if not pending_indices:
        return scenes
    clean_key = (api_key or "").strip()
    is_broll_doc = ("Diálogo" not in audio_mode and "Realista" in style_choice)
    if not clean_key:
        for i in pending_indices:
            scenes[i]["visual"] = scenes[i].get("raw_visual_hint") or "Cinematic 4K B-roll footage matching the local setting, zero text, zero presenters"
        return scenes

    if "Diálogo" in audio_mode:
        subject_rule = f"Shot in authentic setting of '{topic_hint}', active speaker talking while listener is silent."
    elif char_lock_desc.strip():
        subject_rule = f"Keep subject visually identical ({char_lock_desc.strip()}), varied camera angle, zero text."
    else:
        subject_rule = (
            "PURE CINEMATIC B-ROLL OF INLAND BRAZIL (MINAS GERAIS): Show authentic avenues, plazas, freshwater river valleys, cerrado hills, universities, farms, highways. "
            "FORBIDDEN: NEVER repeat scenes! NEVER show ballot boxes, stadiums, coastal beaches/ocean next to trains, shop/ambulance/hospital lettering, split-screen, or hands holding smartphones."
        )

    batch_size = 20
    total_batches = math.ceil(len(pending_indices) / batch_size)
    already_used = []
    for b_num, start in enumerate(range(0, len(pending_indices), batch_size), 1):
        batch_idxs = pending_indices[start:start + batch_size]
        if progress_placeholder is not None:
            progress_placeholder.info(f"🎬 Diretor Visual IA criando cenas inéditas (Lote {b_num}/{total_batches})...")
        lines_in = [f"{idx + 1}|Narration: {scenes[idx]['spoken']}" + (f" | Hint: {scenes[idx]['raw_visual_hint']}" if scenes[idx].get("raw_visual_hint") else "") for idx in batch_idxs]
        mem_blk = f"\nDO NOT REPEAT THESE PREVIOUS SHOTS: {'; '.join(already_used[-24:])}\n" if already_used else ""
        user_p = f"Topic: '{topic_hint}'\nRULE: {subject_rule}{mem_blk}\nWrite ONE distinct 8s shot in ENGLISH (18-26 words) per item. ZERO text/signs/ocean/split-screen.\nFormat: NUMBER|English shot\n\n" + "\n".join(lines_in)
        out_txt, err = call_llm_text("Output ONLY 'NUMBER|English visual description' lines.", user_p, clean_key, temperature=0.35)
        parsed_map = {}
        if not err and out_txt:
            for ln in out_txt.splitlines():
                m = re.match(r'^\s*(\d+)\s*\|\s*(.+)$', ln.strip())
                if m and len(m.group(2).strip()) >= 10:
                    parsed_map[int(m.group(1))] = sanitize_visual_for_veo_safety(re.sub(r'[\r\n"]+', ' ', m.group(2)).strip(" .-"), is_narration_broll=is_broll_doc)
        for idx in batch_idxs:
            if (idx + 1) in parsed_map:
                scenes[idx]["visual"] = parsed_map[idx + 1]
                scenes[idx]["needs_ai_visual"] = False
                already_used.append(" ".join(parsed_map[idx + 1].split()[:8]))
            elif not scenes[idx].get("visual"):
                scenes[idx]["visual"] = f"Cinematic 4K B-roll shot #{idx + 1} of {topic_hint or 'inland Minas Gerais city'}, natural daylight, blank storefronts, zero text"
    if progress_placeholder is not None:
        progress_placeholder.empty()
    return scenes

# ================= MOTOR LOCAL FFMPEG.WASM v4.2 (SOM AMBIENTE BAIXINHO + SEM TRAVAR EM 90%) =================
FFMPEG_WASM_HTML = r"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8" />
<title>Estudio Pro — Montador Local FFmpeg.wasm v4.2</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js" onerror="var s=document.createElement('script');s.src='https://unpkg.com/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js';document.head.appendChild(s);"></script>
<style>
* { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
body { margin: 0; padding: 12px; background: #0f172a; color: #f8fafc; border-radius: 12px; }
.card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; }
.top-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.badge { background: #065f46; color: #6ee7b7; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
@media (max-width: 720px) { .grid2 { grid-template-columns: 1fr; } }
.dropzone { border: 2px dashed #3b82f6; background: #0f172a; border-radius: 10px; padding: 15px; text-align: center; cursor: pointer; transition: 0.2s; }
.dropzone:hover { border-color: #60a5fa; background: #172554; }
label.lbl { display: block; font-size: 12.5px; font-weight: 600; color: #cbd5e1; margin-bottom: 5px; }
textarea.script-box { width: 100%; background: #0f172a; color: #f1f5f9; border: 1px solid #475569; border-radius: 8px; padding: 8px; font-size: 12px; resize: vertical; margin-bottom: 10px; }
select, input[type="range"] { width: 100%; padding: 8px; border-radius: 8px; background: #0f172a; color: #fff; border: 1px solid #475569; font-size: 13px; }
.chk-row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: #e2e8f0; margin: 7px 0; cursor: pointer; }
.btn-main { width: 100%; padding: 13px; border: none; border-radius: 10px; font-size: 15px; font-weight: 700; cursor: pointer; background: linear-gradient(90deg, #2563eb, #1d4ed8); color: #fff; }
.btn-main:disabled { opacity: 0.55; cursor: not-allowed; }
.btn-sec { background: #334155; color: #f1f5f9; border: 1px solid #475569; border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }
.prog-wrap { background: #0f172a; border-radius: 999px; height: 12px; overflow: hidden; margin: 10px 0 6px; border: 1px solid #334155; display: none; }
.prog-bar { background: linear-gradient(90deg, #10b981, #3b82f6); height: 100%; width: 0%; transition: width 0.2s; }
.status-txt { font-size: 13px; color: #93c5fd; min-height: 20px; margin-bottom: 6px; }
.dl-box { display: none; background: #064e3b; border: 1px solid #10b981; border-radius: 10px; padding: 14px; margin-top: 12px; }
.dl-grid { display: grid; grid-template-columns: 2fr 1fr; gap: 10px; margin-top: 10px; }
.dl-btn { display: block; text-align: center; padding: 12px; border-radius: 8px; font-weight: 700; text-decoration: none; font-size: 14px; }
.dl-mp4 { background: #10b981; color: #052e16; }
.dl-srt { background: #0f172a; color: #f8fafc; border: 1px solid #34d399; }
.log-box { max-height: 210px; overflow-y: auto; background: #020617; border: 1px solid #1e293b; border-radius: 8px; padding: 10px; font-family: monospace; font-size: 11.5px; color: #94a3b8; margin-top: 10px; display: none; }
</style></head><body>
<div class="card">
  <div class="top-row">
    <div>
      <strong style="font-size:16px;color:#60a5fa;">⚡ Montador Local FFmpeg.wasm v4.2 (Som Ambiente Baixinho + Cópia Direta Sem Travar)</strong>
      <div style="font-size:12px;color:#94a3b8;margin-top:2px;">Une <b>950 MB+</b> sem recodificar vídeo (não trava nos 90%) e preserva o som ambiente baixinho! Roteiro: <b id="sc-count-lbl" style="color:#34d399;">0 cenas</b>.</div>
    </div>
    <div style="display:flex;gap:8px;align-items:center;">
      <span class="badge">v4.2 Ambient Mix</span>
      <button class="btn-sec" id="open-tab-btn">🖥️ Abrir em Aba Dedicada (+RAM)</button>
    </div>
  </div>
  <label class="lbl">📜 Roteiro Completo OU Prompts_Flow.txt (Opcional — deixe vazio se gerou clipes com som ambiente por fora!):</label>
  <textarea id="inp-script" class="script-box" rows="3" placeholder="Se os vídeos só tiverem som ambiente (sem voz), pode deixar esta caixa vazia..."></textarea>
  <div class="grid2">
    <div>
      <label class="lbl">📦 1. Selecione o .ZIP gigante (0.9GB+) ou vários .MP4:</label>
      <div class="dropzone" onclick="document.getElementById('inp-videos').click()">
        <input type="file" id="inp-videos" multiple accept=".zip,.mp4,video/mp4,application/zip" style="display:none" />
        <div id="vid-file-label" style="font-size:13px;color:#93c5fd;font-weight:600;">Clique aqui para escolher o .ZIP ou todos os .MP4<br/><span style="font-size:11px;color:#64748b;font-weight:400;">Leitura direta no seu PC (0 bytes enviados)</span></div>
      </div>
      <div class="grid2" style="margin-top:10px;">
        <div><label class="lbl">🎙️ 2A. Seu Áudio / Locução Principal:</label><input type="file" id="inp-voice" accept="audio/*" style="font-size:11.5px;width:100%;color:#cbd5e1;" /></div>
        <div><label class="lbl">🎵 2B. Música de Fundo (Opcional):</label><input type="file" id="inp-bgm" accept="audio/*" style="font-size:11.5px;width:100%;color:#cbd5e1;" /></div>
      </div>
      <div id="amb-vol-wrap" style="margin-top:8px;">
        <label class="chk-row"><input type="checkbox" id="chk-keep-ambient" checked /><span>🌿 <b>Manter som ambiente original dos vídeos baixinho</b> ao fundo da locução</span></label>
        <label class="lbl">🍃 Volume do Som Ambiente dos Clipes: <span id="amb-vol-val">14</span>%</label>
        <input type="range" id="inp-amb-vol" min="3" max="45" value="14" oninput="document.getElementById('amb-vol-val').innerText=this.value" />
      </div>
      <div id="bgm-vol-wrap" style="margin-top:8px;display:none;">
        <label class="lbl">🔉 Volume da Música de Fundo: <span id="bgm-vol-val">10</span>%</label>
        <input type="range" id="inp-bgm-vol" min="3" max="40" value="10" oninput="document.getElementById('bgm-vol-val').innerText=this.value" />
      </div>
    </div>
    <div>
      <label class="lbl">🧭 3. Como ordenar os clipes?</label>
      <select id="sel-sort">
        <option value="chron_flow">🕒 Ordem de Geração do Flow / Nome (Ideal p/ clipes com Som Ambiente!)</option>
        <option value="alpha">🔢 Ordem Alfabética / Numérica Pura (01.mp4, 02.mp4, Cena_001...)</option>
        <option value="whisper">🗣️ Pareamento IA por Voz (Apenas se os clipes tiverem fala gravada + Roteiro acima)</option>
      </select>
      <label class="chk-row" style="margin-top:10px;"><input type="checkbox" id="chk-drop-muted" /><span>🧹 Descartar clipes mudos (<b>Deixe DESMARCADO</b> para vídeos com som ambiente!)</span></label>
      <label class="chk-row"><input type="checkbox" id="chk-pad-missing" checked /><span>🛡️ <b>Cobrir toda a Locução (2A):</b> Completar duração em cópia direta caso o áudio seja maior que os vídeos (sem travar!)</span></label>
      <label class="chk-row"><input type="checkbox" id="chk-single-file" checked /><span>🎬 Entregar em <b>1 Único Arquivo .MP4 Completo</b></span></label>
    </div>
  </div>
  <div style="margin-top:14px;"><button class="btn-main" id="btn-run">🚀 MONTAR VÍDEO COMPLETO COM SOM AMBIENTE + LOCUÇÃO (.MP4)</button></div>
  <div class="prog-wrap" id="prog-wrap"><div class="prog-bar" id="prog-bar"></div></div>
  <div class="status-txt" id="status-txt"></div>
  <div class="dl-box" id="dl-box">
    <div id="dl-summary" style="font-weight:700;color:#6ee7b7;font-size:14px;"></div>
    <div id="dl-missing" style="font-size:12px;color:#fde68a;margin-top:4px;"></div>
    <div id="dl-buttons-container" class="dl-grid"></div>
  </div>
  <div class="log-box" id="log-box"></div>
</div>
<script>
const CONFIG = __CONFIG_JSON__;
const scriptTextarea = document.getElementById("inp-script");
scriptTextarea.value = CONFIG.rawScript || "";
if (scriptTextarea.value.trim().length > 10) {
  document.getElementById("sel-sort").value = "whisper";
}
const yieldUI = () => new Promise(r => setTimeout(r, 15));

function parseScriptScenesJS(raw) {
  if (!raw || !raw.trim()) return [];
  if (/===\s*CENA\s*\d+\s*===/i.test(raw)) {
    const parts = raw.split(/===\s*CENA\s*\d+\s*===/i).map(s => s.trim()).filter(Boolean);
    const direct = [];
    for (const p of parts) {
      const matches = [...p.matchAll(/"([^"]{3,})"/g)];
      if (matches.length > 0) direct.push({ spoken: matches[matches.length - 1][1].trim() });
    }
    if (direct.length > 0) return direct;
  }
  const blocks = raw.trim().split(/\n\s*\n/);
  const out = [];
  for (const b of blocks) {
    const sp = [];
    for (const ln of b.split(/\r?\n/).map(x => x.trim()).filter(Boolean)) {
      if (/^\[?\d{1,2}:\d{2}/.test(ln) || /^\[?(?:CENA|SCENE)\s*:/i.test(ln)) continue;
      const m = ln.match(/^(?:PERSONAGEM\s*[AB12]|LOCU[ÇC][ÃA]O|NARRATION|Narrador|Fala)\s*:\s*(.+)/i);
      sp.push(m ? m[1].trim() : ln);
    }
    if (sp.length) out.push({ spoken: sp.join(" ") });
  }
  return out;
}
function getActiveScenes() {
  const ed = scriptTextarea.value.trim();
  if (!ed) return [];
  if (ed === (CONFIG.rawScript || "").trim() && CONFIG.scenes && CONFIG.scenes.length) return CONFIG.scenes;
  return parseScriptScenesJS(ed);
}
function refreshSceneBadge() { document.getElementById("sc-count-lbl").innerText = getActiveScenes().length + " cenas"; }
refreshSceneBadge(); scriptTextarea.addEventListener("input", refreshSceneBadge);
document.getElementById("inp-bgm").addEventListener("change", (e) => { document.getElementById("bgm-vol-wrap").style.display = e.target.files.length ? "block" : "none"; });
document.getElementById("inp-videos").addEventListener("change", (e) => {
  const files = [...e.target.files]; if (!files.length) return;
  const totalMB = (files.reduce((acc, f) => acc + f.size, 0) / 1048576).toFixed(1);
  document.getElementById("vid-file-label").innerHTML = "✅ <b>" + files.length + " arquivo(s) (" + totalMB + " MB)</b><br/><span style='font-size:11px;color:#34d399;'>Pronto para colar sem upload!</span>";
});
document.getElementById("open-tab-btn").addEventListener("click", () => {
  scriptTextarea.textContent = scriptTextarea.value;
  const blob = new Blob([document.documentElement.outerHTML], { type: "text/html;charset=utf-8" });
  window.open(URL.createObjectURL(blob), "_blank");
});
function logMsg(msg) {
  const lb = document.getElementById("log-box"); lb.style.display = "block";
  const div = document.createElement("div"); div.textContent = "[" + new Date().toLocaleTimeString() + "] " + msg;
  lb.appendChild(div); lb.scrollTop = lb.scrollHeight;
}
function setProgress(pct, text) {
  document.getElementById("prog-wrap").style.display = "block";
  document.getElementById("prog-bar").style.width = Math.min(100, Math.max(0, pct)) + "%";
  document.getElementById("status-txt").innerText = text;
}
function normalizeText(str) {
  return (str || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
}
function levenshteinRatio(a, b) {
  if (!a && !b) return 100; if (!a || !b) return 0;
  const m = a.length, n = b.length, dp = new Uint16Array(n + 1);
  for (let j = 0; j <= n; j++) dp[j] = j;
  for (let i = 1; i <= m; i++) {
    let prev = dp[0]; dp[0] = i;
    for (let j = 1; j <= n; j++) {
      const temp = dp[j], cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[j] = Math.min(dp[j] + 1, dp[j - 1] + 1, prev + cost); prev = temp;
    }
  }
  return ((m + n - dp[n]) / (m + n)) * 100;
}
function tokenSortRatio(a, b) {
  return levenshteinRatio(a.split(" ").filter(Boolean).sort().join(" "), b.split(" ").filter(Boolean).sort().join(" "));
}
function encodeMonoWav12k(int16Samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + int16Samples.length * 2), view = new DataView(buffer);
  const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
  writeStr(0, "RIFF"); view.setUint32(4, 36 + int16Samples.length * 2, true); writeStr(8, "WAVE"); writeStr(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  writeStr(36, "data"); view.setUint32(40, int16Samples.length * 2, true);
  for (let i = 0, offset = 44; i < int16Samples.length; i++, offset += 2) view.setInt16(offset, int16Samples[i], true);
  return new Blob([buffer], { type: "audio/wav" });
}
function formatSrtTime(secFloat) {
  const ms = Math.round((secFloat - Math.floor(secFloat)) * 1000), sInt = Math.floor(secFloat);
  return String(Math.floor(sInt / 3600)).padStart(2, "0") + ":" + String(Math.floor((sInt % 3600) / 60)).padStart(2, "0") + ":" + String(sInt % 60).padStart(2, "0") + "," + String(ms).padStart(3, "0");
}
function buildSrt(orderedItems, scenes) {
  let curr = 0.0, idx = 1; const blocks = [];
  for (let i = 0; i < orderedItems.length; i++) {
    const it = orderedItems[i], dur = it.duration > 0.5 ? it.duration : 8.0;
    let txt = (it.matchedSceneIdx !== null && scenes[it.matchedSceneIdx]) ? scenes[it.matchedSceneIdx].spoken : "";
    if (txt) blocks.push((idx++) + "\n" + formatSrtTime(curr) + " --> " + formatSrtTime(curr + dur - 0.12) + "\n" + txt + "\n");
    curr += dur;
  }
  return blocks.join("\n");
}
function assignClipsExclusivelyJS(clips, scenes, endKeywords, dropUnmatched, padMissingSlots) {
  const numScenes = scenes.length;
  const sceneNorms = scenes.map(s => normalizeText(s.spoken || ""));
  const pairs = [];
  clips.forEach((clip, cIdx) => {
    clip.tNorm = normalizeText(clip.transcript || "");
    if (clip.isMuted || clip.tNorm.length < 5) return;
    sceneNorms.forEach((sNorm, sIdx) => {
      if (!sNorm) return;
      let sc = (levenshteinRatio(clip.tNorm, sNorm) * 0.62) + (tokenSortRatio(clip.tNorm, sNorm) * 0.38);
      pairs.push({ score: sc, cIdx, sIdx });
    });
  });
  pairs.sort((a, b) => b.score - a.score);
  const assigned = new Map(), sceneMap = new Map(), accepted = [];
  for (const p of pairs) {
    if (p.score < 50.0) break;
    if (assigned.has(p.cIdx) || sceneMap.has(p.sIdx)) continue;
    const cand = clips[p.cIdx].tNorm;
    if (accepted.some(pr => Math.max(levenshteinRatio(cand, pr.tNorm), tokenSortRatio(cand, pr.tNorm)) >= 68.0 && levenshteinRatio(sceneNorms[p.sIdx], sceneNorms[pr.sIdx]) < 75.0)) continue;
    assigned.set(p.cIdx, p); sceneMap.set(p.sIdx, clips[p.cIdx]); accepted.push({ sIdx: p.sIdx, tNorm: cand });
  }
  const extras = [];
  clips.forEach((c, idx) => {
    if (assigned.has(idx)) { c.matchedSceneIdx = assigned.get(idx).sIdx; }
    else if (!c.isMuted && c.tNorm && c.tNorm.length >= 5 && !accepted.some(pr => levenshteinRatio(c.tNorm, pr.tNorm) >= 68.0)) extras.push(c);
  });
  const missing = []; for (let i = 0; i < numScenes; i++) if (!sceneMap.has(i)) missing.push(i + 1);
  let kept = [], padded = 0, exPtr = 0;
  for (let i = 0; i < numScenes; i++) {
    if (sceneMap.has(i)) kept.push(sceneMap.get(i));
    else if (padMissingSlots && exPtr < extras.length) { kept.push(extras[exPtr++]); padded++; }
  }
  return { kept, missingScenes: missing, paddedCount: padded };
}

let CACHED_CORE_BLOB_URL = null, CACHED_WASM_BLOB_URL = null;
async function fetchAsBlobUrl(url, mimeType) {
  const resp = await fetch(url); if (!resp.ok) throw new Error("HTTP " + resp.status);
  return URL.createObjectURL(new Blob([await resp.arrayBuffer()], { type: mimeType }));
}
async function createFreshFFmpegSingleThread() {
  if (!window.FFmpeg || !window.FFmpeg.createFFmpeg) throw new Error("FFmpeg CDN nao carregou.");
  if (!CACHED_CORE_BLOB_URL || !CACHED_WASM_BLOB_URL) {
    for (const base of ["https://cdn.jsdelivr.net/npm/@ffmpeg/core-st@0.11.1/dist", "https://unpkg.com/@ffmpeg/core-st@0.11.1/dist"]) {
      try {
        CACHED_CORE_BLOB_URL = await fetchAsBlobUrl(base + "/ffmpeg-core.js", "text/javascript");
        CACHED_WASM_BLOB_URL = await fetchAsBlobUrl(base + "/ffmpeg-core.wasm", "application/wasm"); break;
      } catch (e) {}
    }
  }
  const ff = window.FFmpeg.createFFmpeg({ mainName: "main", corePath: CACHED_CORE_BLOB_URL, wasmPath: CACHED_WASM_BLOB_URL, workerPath: CACHED_CORE_BLOB_URL, log: false });
  await ff.load(); return ff;
}
async function runFFmpegSafe(ff, args) {
  try { await ff.run(...args); } catch (err) {
    const msg = String((err && (err.message || err)) || "");
    if (msg.includes("exit(0)") || (err && err.status === 0)) return;
    throw err;
  }
}
function safeCloseFFmpeg(ff) { if (ff) { try { ff.exit(); } catch (e) {} } }

async function probeHasAudioTrack(ffProbe, sampleBytes) {
  let hasAudio = false;
  ffProbe.setLogger(({ message }) => { if (message && message.includes("Audio:")) hasAudio = true; });
  ffProbe.FS("writeFile", "probe.mp4", sampleBytes);
  try { await ffProbe.run("-i", "probe.mp4"); } catch (e) {}
  return hasAudio;
}

async function joinScenesIntoSingleMp4(clipsSlice, voiceFile, bgmFile, bgmVol, keepAmbient, ambVol, padToVoice, progStart, progSpan, labelPrefix) {
  let workingClips = [...clipsSlice];
  let audioSec = 0;
  if (voiceFile) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext, actxA = new AudioCtx();
      const abVoice = await actxA.decodeAudioData(await voiceFile.arrayBuffer());
      audioSec = abVoice.duration || 0;
      try { await actxA.close(); } catch (e) {}
    } catch (e) {}
    const estSec = workingClips.reduce((acc, c) => acc + (c.duration || 8.0), 0);
    if (padToVoice && audioSec > estSec + 2.0 && workingClips.length > 0) {
      let curS = estSec, ptr = 0;
      while (curS < audioSec + 2.0) {
        const refC = clipsSlice[ptr % clipsSlice.length];
        workingClips.push(refC);
        curS += (refC.duration || 8.0);
        ptr++;
      }
      logMsg("🛡️ Duração estendida em cópia direta (" + workingClips.length + " blocos) para cobrir toda a locução sem travar a RAM!");
    }
  }

  const batchSize = 18, numBatches = Math.ceil(workingClips.length / batchSize), tsChunks = [];
  let totalTsBytes = 0;
  for (let b = 0; b < numBatches; b++) {
    const sub = workingClips.slice(b * batchSize, (b + 1) * batchSize);
    setProgress(progStart + ((b + 1) / numBatches) * (progSpan * 0.70), "⚡ " + labelPrefix + "Colando lote " + (b + 1) + "/" + numBatches + " (" + sub.length + " cenas em cópia direta)...");
    await yieldUI();
    let ffBatch = await createFreshFFmpegSingleThread();
    try {
      const concatLines = [];
      for (let k = 0; k < sub.length; k++) {
        const fn = "in_" + k + ".mp4";
        ffBatch.FS("writeFile", fn, await sub[k].getUint8());
        concatLines.push("file '" + fn + "'");
      }
      ffBatch.FS("writeFile", "list.txt", new TextEncoder().encode(concatLines.join("\n")));
      await runFFmpegSafe(ffBatch, ["-fflags", "+genpts", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-bsf:v", "h264_mp4toannexb", "-f", "mpegts", "batch.ts"]);
      const tsCopy = ffBatch.FS("readFile", "batch.ts").slice();
      tsChunks.push(tsCopy); totalTsBytes += tsCopy.byteLength;
    } finally { safeCloseFFmpeg(ffBatch); }
  }

  setProgress(progStart + progSpan * 0.78, "🔗 " + labelPrefix + "Empacotando vídeo base contínuo...");
  await yieldUI();
  let mergedTs = new Uint8Array(totalTsBytes), offset = 0;
  for (let i = 0; i < tsChunks.length; i++) { mergedTs.set(tsChunks[i], offset); offset += tsChunks[i].byteLength; tsChunks[i] = null; }

  let ffMux = await createFreshFFmpegSingleThread(), finalBytes = null, baseHasAmbient = false;
  try {
    ffMux.FS("writeFile", "all.ts", mergedTs); mergedTs = null;
    const muxArgs = totalTsBytes > 300 * 1048576
      ? ["-fflags", "+genpts", "-i", "all.ts", "-c", "copy", "-bsf:a", "aac_adtstoasc", "joined.mp4"]
      : ["-fflags", "+genpts", "-i", "all.ts", "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", "joined.mp4"];
    await runFFmpegSafe(ffMux, muxArgs);
    if (!voiceFile && !bgmFile) return new Blob([ffMux.FS("readFile", "joined.mp4")], { type: "video/mp4" });
    finalBytes = ffMux.FS("readFile", "joined.mp4").slice();
  } finally { safeCloseFFmpeg(ffMux); }

  if (keepAmbient && voiceFile) {
    let ffPr = await createFreshFFmpegSingleThread();
    try { baseHasAmbient = await probeHasAudioTrack(ffPr, await workingClips[0].getUint8()); } catch (e) { baseHasAmbient = false; }
    finally { safeCloseFFmpeg(ffPr); }
  }

  setProgress(progStart + progSpan * 0.90, "🎙️ " + labelPrefix + "Mixando locução + som ambiente baixinho (sem recodificar vídeo)...");
  await yieldUI();
  let ffAudio = await createFreshFFmpegSingleThread();
  try {
    ffAudio.FS("writeFile", "base.mp4", finalBytes); finalBytes = null;
    const args = ["-i", "base.mp4"];
    let vIdx = -1, bIdx = -1, nextIdx = 1;
    if (voiceFile) {
      const vIn = "v." + (voiceFile.name.split(".").pop() || "mp3");
      ffAudio.FS("writeFile", vIn, new Uint8Array(await voiceFile.arrayBuffer()));
      args.push("-i", vIn); vIdx = nextIdx++;
    }
    if (bgmFile) {
      const bIn = "b." + (bgmFile.name.split(".").pop() || "mp3");
      ffAudio.FS("writeFile", bIn, new Uint8Array(await bgmFile.arrayBuffer()));
