sentences = re.split(r'(?<=[.!?])\s+', spoken_text.strip())
raw_chunks = []
for sent in sentences:
    sent = sent.strip()
    if not sent:
        continue
    if len(sent.split()) <= max_words:
        raw_chunks.append(sent)
    else:
        clauses = re.split(r'(?<=[;:—,])\s+|\s+(?=—)', sent)
        curr = ""
        for cl in clauses:
            cl = cl.strip()
            if not cl:
                continue
            cand = f"{curr} {cl}".strip() if curr else cl
            if len(cand.split()) <= max_words:
                curr = cand
            else:
                if curr:
                    raw_chunks.append(curr)
                if len(cl.split()) <= max_words + 2:
                    curr = cl
                else:
                    c_words = cl.split()
                    step = max(12, min(max_words, math.ceil(len(c_words) / math.ceil(len(c_words) / max_words))))
                    for i in range(0, len(c_words), step):
                        part = " ".join(c_words[i:i + step])
                        if i + step < len(c_words):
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
v = re.sub(
r'(?:texto|placar|mapa|placa|letreiro|tela\s+final)[^,]]?(?:na tela|piscando|animado|com\s+2\s+v[íi]deos)?\s:?\s*["“”]?.*?["“”]?(?:$|+|/)',
'',
vis_text,
flags=re.IGNORECASE
).strip(" /+-:,")
return sanitize_visual_for_veo_safety(v, is_narration_broll=True) if len(v) >= 8 else ""

def looks_non_english_visual(text):
if not text:
return True
if re.search(r'[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]', text):
return True
pt_markers = r'\b(vista|aerea|imagem|imagens|tela|dividida|predios|cidade|ruas|morros|carretas|comercio|feiras|padarias|por do sol|camera|mostrando|pessoas|familias|centro|bairro|menino|gigante|pedra|vale|placar|decisao|bolo|cenoura|calda|placa|fabrica)\b'
norm_t = unicodedata.normalize('NFD', text.lower())
norm_t = ''.join(c for c in norm_t if unicodedata.category(c) != 'Mn')
return bool(re.search(pt_markers, norm_t, flags=re.IGNORECASE))

def extract_scenes_for_prompts(raw_script, lang_label, preserve_1to1_blocks=False, allow_empty_speech=False):
if not raw_script or not raw_script.strip():
return []

if re.search(r'===\s*CENA\s*\d+\s*===', raw_script, re.IGNORECASE):
    prompt_parts = re.split(r'===\s*CENA\s*\d+\s*===', raw_script, flags=re.IGNORECASE)
    direct_scenes = []
    for pp in prompt_parts:
        pp = pp.strip()
        if not pp:
            continue
        m_q = re.findall(r'"([^"]{3,})"', pp)
        if m_q:
            spoken_line = fix_pronunciation(m_q[-1].strip(), lang_label)
            direct_scenes.append({
                "visual": "Cinematic continuous shot",
                "raw_visual_hint": "",
                "spoken": spoken_line,
                "speaker": "NARRATOR",
                "needs_ai_visual": False
            })
    if direct_scenes:
        return direct_scenes

pre = raw_script.strip()
pre = re.sub(r'(?<!^)\n*(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])', r'\n\n\1', pre)
pre = re.sub(r'(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])\s*\n+\s*', r'\1\n', pre)
pre = re.sub(r'(?<!\]\n)\n*(\[(?:CENA|SCENE)\s*:)', r'\n\n\1', pre, flags=re.IGNORECASE)
pre = re.sub(r'(\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])\s*\n+\s*(\[(?:CENA\vert{}SCENE)\s*:)', r'\1\n\2', pre, flags=re.IGNORECASE) pre = re.sub( r'(\[(?:CENA\vert{}SCENE)\s*:[^\]]*\])\s*\n+\s*(?=(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala|PERSONAGEM))',
    r'\1\n',
    pre,
    flags=re.IGNORECASE
)

blocks = re.split(r'\n\s*\n', pre.strip())
scenes = []
pending_orphan_visual = ""

for block in blocks:
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    visual, spoken_parts, speaker_tag = "", [], "NARRATOR"

    for line in lines:
        if re.match(r'^\[?\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?\]?$', line):
            continue
        if re.match(r'^(?:ROUND\s*\d+|ABERTURA|VEREDITO\s+FINAL|ENCERRAMENTO|INTRODU[ÇC][ÃA]O|CAP[ÍI]TULO\s*\d+|PARTE\s*\d+)\b', line, re.IGNORECASE) and ":" not in line:
            continue

        m_cena = re.search(r'^\[?(?:CENA\vert{}SCENE)\s*:\s*(.+?)\]?$', line, re.IGNORECASE)
        m_pa = re.search(r'^PERSONAGEM\s*(?:A|1)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)
        m_pb = re.search(r'^PERSONAGEM\s*(?:B|2)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)
        m_loc = re.search(r'^(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala)\s*(?:\(.*?\))?\s*:\s*(.+)', line, re.IGNORECASE)

        if m_cena:
            visual = clean_visual_for_flow(m_cena.group(1).strip())
        elif m_pa:
            speaker_tag = "A"
            spoken_parts.append(fix_pronunciation(m_pa.group(1).strip(), lang_label))
        elif m_pb:
            speaker_tag = "B"
            spoken_parts.append(fix_pronunciation(m_pb.group(1).strip(), lang_label))
        elif m_loc:
            speaker_tag = "NARRATOR"
            spoken_parts.append(fix_pronunciation(m_loc.group(1).strip(), lang_label))
        else:
            spoken_parts.append(fix_pronunciation(line, lang_label))

    if not visual and pending_orphan_visual:
        visual = pending_orphan_visual
        pending_orphan_visual = ""

    full_spoken = " ".join(p for p in spoken_parts if p).strip()

    if not full_spoken and visual and not allow_empty_speech:
        pending_orphan_visual = visual
        continue
    if not full_spoken and not visual:
        continue

    if preserve_1to1_blocks:
        chunks = [full_spoken] if full_spoken else [""]
    else:
        chunks = split_spoken_into_8s_chunks(full_spoken, max_words=18) if full_spoken else [""]

    has_user_vis = bool(visual.strip())

    for c_idx, ch_txt in enumerate(chunks):
        if not ch_txt.strip() and not allow_empty_speech:
            continue
        if has_user_vis:
            if c_idx == 0 and not looks_non_english_visual(visual):
                varied_vis = visual
                needs_ai = False
            else:
                varied_vis = ""
                needs_ai = True
        else:
            varied_vis = ""
            needs_ai = True

        scenes.append({
            "visual": varied_vis,
            "raw_visual_hint": visual if c_idx == 0 else "",
            "spoken": ch_txt,
            "speaker": speaker_tag,
            "needs_ai_visual": needs_ai
        })

return scenes
def enrich_scenes_with_ai_visuals(scenes, topic_hint, style_choice, audio_mode, char_lock_desc, api_key, progress_placeholder=None):
pending_indices = [i for i, sc in enumerate(scenes) if sc.get("needs_ai_visual")]
if not pending_indices:
return scenes

clean_key = api_key.strip() if api_key else ""
is_broll_doc = ("Diálogo" not in audio_mode and "Realista" in style_choice)

if not clean_key:
    for i in pending_indices:
        hint = scenes[i].get("raw_visual_hint", "").strip()
        scenes[i]["visual"] = hint if hint else "Cinematic 4K B-roll footage matching the local setting, zero text, zero presenters"
    return scenes

if "Diálogo" in audio_mode:
    subject_rule = f"Shot in the authentic setting and era of '{topic_hint or 'the story'}', active speaker talking while listener is silent, period-accurate attire."
elif char_lock_desc.strip():
    subject_rule = (
        f"Keep the recurring character, dish, or central subject 100% visually identical across EVERY scene ({char_lock_desc.strip()}). "
        f"Vary camera angle and framing from the previous scene, zero snow in tropical/Brazilian cities, zero text."
    )
elif "Palito" in style_choice:
    subject_rule = "Feature simple white stick figure characters dressed appropriately for the story era with varied framing."
elif "Cartoon" in style_choice:
    subject_rule = "Feature 3D stylized animated characters with IDENTICAL hair/outfit across all scenes and varied camera angles."
else:
    subject_rule = (
        "PURE CINEMATIC B-ROLL DOCUMENTARY FOOTAGE OF INLAND BRAZIL (MINAS GERAIS): Show authentic inland Brazilian cityscapes, "
        "tree-lined avenues, central plazas, river bridges, cerrado hills, modern university buildings, agricultural fields, logistics highways, and neighborhood life matching the exact topic. "
        "STRICTLY FORBIDDEN CLICHÉS & REPETITIONS: NEVER repeat the same scene twice across the video! NEVER show ballot boxes or voting booths, "
        "NEVER show soccer stadiums, NEVER show Rio de Janeiro coastal cliffs or beaches, NEVER show shop signs or banners with written words, "
        "NEVER repeat an office window looking at hills, a seamstress, or coffee beans on a table. "
        "Every single shot MUST introduce a brand-new location, distinct camera movement, and unique visual subject."
    )

batch_size = 20
total_batches = math.ceil(len(pending_indices) / batch_size)
already_used_shots = []

for b_num, start in enumerate(range(0, len(pending_indices), batch_size), 1):
    batch_idxs = pending_indices[start:start + batch_size]
    if progress_placeholder is not None:
        progress_placeholder.info(f"🎬 Diretor Visual IA criando cenas 100% inéditas e fiéis ao contexto (Lote {b_num}/{total_batches})...")

    lines_in = []
    for idx in batch_idxs:
        sc = scenes[idx]
        hint_part = f" | Hint: {sc['raw_visual_hint']}" if sc.get("raw_visual_hint") else ""
        lines_in.append(f"{idx + 1}|Narration: {sc['spoken']}{hint_part}")

    memory_block = ""
    if already_used_shots:
        recent_sample = "; ".join(already_used_shots[-18:])
        memory_block = f"\nALREADY USED SCENES IN EARLIER BATCHES (DO NOT REPEAT ANY OF THESE SUBJECTS OR LOCATIONS): {recent_sample}\n"

    user_p = (
        f"Video Overall Topic: '{topic_hint or 'Documentary / Story'}'\n"
        f"STRICT VISUAL RULE: {subject_rule}\n"
        f"{memory_block}\n"
        f"For each numbered item below, write ONE distinct 8-second continuous camera shot in ENGLISH (18 to 28 words). "
        f"Ensure EVERY shot in this list has a completely different setting, action, and camera angle from all other shots. "
        f"ZERO on-screen text, blank storefronts with zero signs, ZERO ballot boxes, ZERO stadiums, ZERO coastal mountains, ZERO presenters.\n\n"
        f"Format EVERY output line strictly as:\nNUMBER|English visual shot description\n\nITEMS:\n" + "\n".join(lines_in)
    )
    out_txt, err = call_llm_text("You are an expert AI director for Google Veo. Output ONLY 'NUMBER|English visual description' lines with zero repeated locations.", user_p, clean_key, temperature=0.35)

    parsed_map = {}
    if not err and out_txt:
        for ln in out_txt.splitlines():
            m = re.match(r'^\s*(\d+)\s*\|\s*(.+)$', ln.strip())
            if m:
                s_num = int(m.group(1))
                vis_en = sanitize_visual_for_veo_safety(re.sub(r'[\r\n"]+', ' ', m.group(2)).strip(" .-"), is_narration_broll=is_broll_doc)
                if len(vis_en) >= 10:
                    parsed_map[s_num] = vis_en

    for idx in batch_idxs:
        if (idx + 1) in parsed_map:
            chosen_vis = parsed_map[idx + 1]
            scenes[idx]["visual"] = chosen_vis
            scenes[idx]["needs_ai_visual"] = False
            already_used_shots.append(" ".join(chosen_vis.split()[:8]))
        elif not scenes[idx].get("visual"):
            scenes[idx]["visual"] = f"Cinematic 4K B-roll shot #{idx + 1} of {topic_hint or 'inland Minas Gerais city'}, natural daylight, unique camera angle, blank storefronts, zero text"

if progress_placeholder is not None:
    progress_placeholder.empty()
return scenes

---

### Parte 2/2 — Do `FFMPEG_WASM_HTML_LINES` até o fim do `app.py` (v4.0)

Cole este bloco logo abaixo da Parte 1 no seu `app.py`:

```python
FFMPEG_WASM_HTML_LINES = [
'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8" />',
'<title>Estudio Pro — Montador Local FFmpeg.wasm v4.0</title>',
'<script src="[https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js](https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js)"></script>',
'<script src="[https://cdn.jsdelivr.net/npm/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js](https://cdn.jsdelivr.net/npm/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js)" onerror="var s=document.createElement(\'script\');s.src=\'[https://unpkg.com/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js](https://unpkg.com/@ffmpeg/ffmpeg@0.11.6/dist/ffmpeg.min.js)\';document.head.appendChild(s);"></script>',
'<style>',
'* { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }',
'body { margin: 0; padding: 12px; background: #0f172a; color: #f8fafc; border-radius: 12px; }',
'.card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; }',
'.top-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }',
'.badge { background: #065f46; color: #6ee7b7; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }',
'.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }',
'@media (max-width: 720px) { .grid2 { grid-template-columns: 1fr; } }',
'.dropzone { border: 2px dashed #3b82f6; background: #0f172a; border-radius: 10px; padding: 15px; text-align: center; cursor: pointer; transition: 0.2s; }',
'.dropzone:hover { border-color: #60a5fa; background: #172554; }',
'label.lbl { display: block; font-size: 12.5px; font-weight: 600; color: #cbd5e1; margin-bottom: 5px; }',
'textarea.script-box { width: 100%; background: #0f172a; color: #f1f5f9; border: 1px solid #475569; border-radius: 8px; padding: 8px; font-size: 12px; resize: vertical; margin-bottom: 10px; }',
'select, input[type="range"] { width: 100%; padding: 8px; border-radius: 8px; background: #0f172a; color: #fff; border: 1px solid #475569; font-size: 13px; }',
'.chk-row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: #e2e8f0; margin: 7px 0; cursor: pointer; }',
'.btn-main { width: 100%; padding: 13px; border: none; border-radius: 10px; font-size: 15px; font-weight: 700; cursor: pointer; background: linear-gradient(90deg, #2563eb, #1d4ed8); color: #fff; }',
'.btn-main:disabled { opacity: 0.55; cursor: not-allowed; }',
'.btn-sec { background: #334155; color: #f1f5f9; border: 1px solid #475569; border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }',
'.prog-wrap { background: #0f172a; border-radius: 999px; height: 12px; overflow: hidden; margin: 10px 0 6px; border: 1px solid #334155; display: none; }',
'.prog-bar { background: linear-gradient(90deg, #10b981, #3b82f6); height: 100%; width: 0%; transition: width 0.2s; }',
'.status-txt { font-size: 13px; color: #93c5fd; min-height: 20px; margin-bottom: 6px; }',
'.dl-box { display: none; background: #064e3b; border: 1px solid #10b981; border-radius: 10px; padding: 14px; margin-top: 12px; }',
'.dl-grid { display: grid; grid-template-columns: 2fr 1fr; gap: 10px; margin-top: 10px; }',
'.dl-btn { display: block; text-align: center; padding: 12px; border-radius: 8px; font-weight: 700; text-decoration: none; font-size: 14px; }',
'.dl-mp4 { background: #10b981; color: #052e16; }',
'.dl-srt { background: #0f172a; color: #f8fafc; border: 1px solid #34d399; }',
'.log-box { max-height: 210px; overflow-y: auto; background: #020617; border: 1px solid #1e293b; border-radius: 8px; padding: 10px; font-family: monospace; font-size: 11.5px; color: #94a3b8; margin-top: 10px; display: none; }',
'</style></head><body>',
'<div class="card">',
'  <div class="top-row">',
'    <div>',
'      <strong style="font-size:16px;color:#60a5fa;">⚡ Montador Local FFmpeg.wasm v4.0 (Zero Cenas Repetidas + Sync Cravada)</strong>',
'      <div style="font-size:12px;color:#94a3b8;margin-top:2px;">Une <b>950 MB+</b> sem upload e impede repetir o mesmo clipe ao longo do video! Cenas no roteiro: <b id="sc-count-lbl" style="color:#34d399;">0 cenas</b>.</div>',
'    </div>',
'    <div style="display:flex;gap:8px;align-items:center;">',
'      <span class="badge">v4.0 Anti-Loop</span>',
'      <button class="btn-sec" id="open-tab-btn">🖥️ Abrir em Aba Dedicada (+RAM)</button>',
'    </div>',
'  </div>',
'  <label class="lbl">📜 Roteiro Completo OU conteúdo de <code>Prompts_Flow.txt</code>:</label>',
'  <textarea id="inp-script" class="script-box" rows="4" placeholder="Cole aqui o roteiro completo ou o texto de Prompts_Flow.txt..."></textarea>',
'  <div class="grid2">',
'    <div>',
'      <label class="lbl">📦 1. Selecione o .ZIP gigante (0.9GB+) ou vários .MP4:</label>',
'      <div class="dropzone" onclick="document.getElementById(\'inp-videos\').click()">',
'        <input type="file" id="inp-videos" multiple accept=".zip,.mp4,video/mp4,application/zip" style="display:none" />',
'        <div id="vid-file-label" style="font-size:13px;color:#93c5fd;font-weight:600;">Clique aqui para escolher o .ZIP ou todos os .MP4<br/><span style="font-size:11px;color:#64748b;font-weight:400;">Leitura direta no seu PC (0 bytes enviados)</span></div>',
'      </div>',
'      <div class="grid2" style="margin-top:10px;">',
'        <div><label class="lbl">🎙️ 2A. Seu Áudio / Locução (Opcional):</label><input type="file" id="inp-voice" accept="audio/*" style="font-size:11.5px;width:100%;color:#cbd5e1;" /></div>',
'        <div><label class="lbl">🎵 2B. Música de Fundo (Opcional):</label><input type="file" id="inp-bgm" accept="audio/*" style="font-size:11.5px;width:100%;color:#cbd5e1;" /></div>',
'      </div>',
'      <div id="bgm-vol-wrap" style="margin-top:8px;display:none;">',
'        <label class="lbl">🔉 Volume da Música de Fundo: <span id="bgm-vol-val">12</span>%</label>',
'        <input type="range" id="inp-bgm-vol" min="3" max="40" value="12" oninput="document.getElementById(\'bgm-vol-val\').innerText=this.value" />',
'      </div>',
'    </div>',
'    <div>',
'      <label class="lbl">🧭 3. Como ordenar e filtrar os clipes?</label>',
'      <select id="sel-sort">',
'        <option value="whisper">🗣️ Pareamento IA por Voz v4.0 (1 Clipe Unico por Cena + Zero Clones)</option>',
'        <option value="alpha">🔢 Ordem Numerada Cena_001, 002... (Para .ZIP de Cidades Reais!)</option>',
'        <option value="chron_flow">🕒 Ordem de Geração do Flow / Nome</option>',
'      </select>',
'      <label class="chk-row" style="margin-top:10px;"><input type="checkbox" id="chk-drop-muted" checked /><span>🧹 Descartar clipes mudos e <b>takes duplicados da mesma fala</b></span></label>',
'      <label class="chk-row"><input type="checkbox" id="chk-pad-missing" checked /><span>🛡️ <b>Preencher buracos com clipes inéditos do pacote</b> (nunca recicla clipes já usados!)</span></label>',
'      <label class="chk-row"><input type="checkbox" id="chk-single-file" checked /><span>🎬 Entregar em <b>1 Único Arquivo .MP4 Completo</b></span></label>',
'    </div>',
'  </div>',
'  <div style="margin-top:14px;"><button class="btn-main" id="btn-run">🚀 MONTAR VÍDEO COMPLETO SINCRONIZADO (.MP4)</button></div>',
'  <div class="prog-wrap" id="prog-wrap"><div class="prog-bar" id="prog-bar"></div></div>',
'  <div class="status-txt" id="status-txt"></div>',
'  <div class="dl-box" id="dl-box">',
'    <div id="dl-summary" style="font-weight:700;color:#6ee7b7;font-size:14px;"></div>',
'    <div id="dl-missing" style="font-size:12px;color:#fde68a;margin-top:4px;"></div>',
'    <div id="dl-buttons-container" class="dl-grid"></div>',
'    <video id="preview-vid" controls style="width:100%;max-height:300px;margin-top:12px;border-radius:8px;background:#000;display:none;"></video>',
'  </div>',
'  <div class="log-box" id="log-box"></div>',
'</div>',
'<script>',
'const CONFIG = __CONFIG_JSON__;',
'const scriptTextarea = document.getElementById("inp-script");',
'scriptTextarea.value = CONFIG.rawScript || "";',
'const yieldUI = () => new Promise(r => setTimeout(r, 15));',
'function fixPronJS(t) {',
'  if (!t) return "";',
'  let s = t.trim();',
'  if (CONFIG.whisperLang === "pt") {',
'    s = s.replace(/\\bIBGE\\b/g, "I B G E").replace(/\\bUFJF\\b/g, "U F J F").replace(/\\bUFU\\b/g, "U F U").replace(/\\bUFMG\\b/g, "U F M G").replace(/\\bIDH\\b/g, "I D H").replace(/\\bPIB\\b/g, "P I B").replace(/\\bBH\\b/g, "Belo Horizonte").replace(/\\bJF\\b/g, "Juiz de Fora").replace(/\\bMG\\b/g, "Minas Gerais").replace(/\\bBR[-\\s]*040\\b/gi, "B R zero quarenta").replace(/R\\$\\s*(\\d+)/g, "$1 reais").replace(/(\\d+)\\s*km\\b/gi, "$1 quilometros").replace(/(\\d+)\\s*%/g, "$1 por cento").replace(/\\bGoliath\\b/g, "Golias").replace(/\\bDavid\\b/g, "Davi");',
'  }',
'  return s.replace(/\\s+/g, " ").trim();',
'}',
'function splitSpoken8sJS(spokenText, maxWords = 18) {',
'  const wordsTotal = spokenText.split(/\\s+/).filter(Boolean);',
'  if (wordsTotal.length <= maxWords + 2) return [spokenText.trim()];',
'  const sentences = spokenText.trim().split(/(?<=[.!?])\\s+/);',
'  const rawChunks = [];',
'  for (let sent of sentences) {',
'    sent = sent.trim(); if (!sent) continue;',
'    if (sent.split(/\\s+/).length <= maxWords) { rawChunks.push(sent); } else {',
'      const clauses = sent.split(/(?<=[;:—,])\\s+|\\s+(?=—)/); let curr = "";',
'      for (let cl of clauses) {',
'        cl = cl.trim(); if (!cl) continue;',
'        const cand = curr ? (curr + " " + cl).trim() : cl;',
'        if (cand.split(/\\s+/).length <= maxWords) { curr = cand; } else {',
'          if (curr) rawChunks.push(curr);',
'          const cw = cl.split(/\\s+/);',
'          if (cw.length <= maxWords + 2) { curr = cl; } else {',
'            const step = Math.max(12, Math.min(maxWords, Math.ceil(cw.length / Math.ceil(cw.length / maxWords))));',
'            for (let i = 0; i < cw.length; i += step) {',
'              const part = cw.slice(i, i + step).join(" ");',
'              if (i + step < cw.length) rawChunks.push(part); else curr = part;',
'            }',
'          }',
'        }',
'      }',
'      if (curr) rawChunks.push(curr);',
'    }',
'  }',
'  const merged = [];',
'  for (const ch of rawChunks) {',
'    const cwLen = ch.split(/\\s+/).length;',
'    const prevLen = merged.length ? merged[merged.length - 1].split(/\\s+/).length : 99;',
'    if (merged.length && (cwLen < 8 || prevLen < 9) && (prevLen + cwLen <= 22)) merged[merged.length - 1] = (merged[merged.length - 1] + " " + ch).trim();',
'    else merged.push(ch);',
'  }',
'  return merged;',
'}',
'function parseScriptScenesJS(raw) {',
'  if (!raw || !raw.trim()) return [];',
'  if (/===\\s*CENA\\s*\\d+\\s*===/i.test(raw)) {',
'    const parts = raw.split(/===\\s*CENA\\s*\\d+\\s*===/i).map(s => s.trim()).filter(Boolean);',
'    const direct = [];',
'    for (const p of parts) {',
'      const matches = [...p.matchAll(/"([^"]{3,})"/g)];',
'      if (matches.length > 0) direct.push({ spoken: fixPronJS(matches[matches.length - 1][1]) });',
'    }',
'    if (direct.length > 0) return direct;',
'  }',
'  let pre = raw.trim();',
'  pre = pre.replace(/(?<!^)\\n*(\\[\\d{1,2}:\\d{2}\\s*-\\s*\\d{1,2}:\\d{2}\\])/g, "\\n\\n$1");',
'  pre = pre.replace(/(\\[\\d{1,2}:\\d{2}\\s*-\\s*\\d{1,2}:\\d{2}\\])\\s*\\n+\\s*/g, "$1\\n");',
'  pre = pre.replace(/(\\[(?:CENA|SCENE)\\s*:[^\\]]*\\])\\s*\\n+\\s*(?=(?:LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala|PERSONAGEM))/gi, "$1\\n");',
'  const blocks = pre.trim().split(/\\n\\s*\\n/);',
'  const outScenes = [];',
'  for (const block of blocks) {',
'    const lines = block.split(/\\r?\\n/).map(l => l.trim()).filter(Boolean);',
'    const spokenParts = [];',
'    for (const line of lines) {',
'      if (/^\\[?\\d{1,2}:\\d{2}(?:\\s*-\\s*\\d{1,2}:\\d{2})?\\]?$/.test(line)) continue;',
'      if (/^(?:ROUND\\s*\\d+|ABERTURA|VEREDITO\\s+FINAL|ENCERRAMENTO|INTRODU[ÇC][ÃA]O|CAP[ÍI]TULO\\s*\\d+|PARTE\\s*\\d+)\\b/i.test(line) && !line.includes(":")) continue;',
'      if (/^\\[?(?:CENA|SCENE)\\s*:\\s*(.+?)\\]?$/i.test(line)) continue;',
'      const mSpk = line.match(/^(?:PERSONAGEM\\s*(?:A|B|1|2)|LOCU[ÇC][ÃA]O|LOCUCION|NARRATION|Narrador|Fala)\\s*(?:\\(.*?\\))?\\s*:\\s*(.+)/i);',
'      if (mSpk) spokenParts.push(fixPronJS(mSpk[1])); else spokenParts.push(fixPronJS(line));',
'    }',
'    const fullSpoken = spokenParts.filter(Boolean).join(" ").trim();',
'    if (!fullSpoken) continue;',
'    if (CONFIG.preserve1to1) { outScenes.push({ spoken: fullSpoken }); } else {',
'      for (const ch of splitSpoken8sJS(fullSpoken, 18)) { if (ch) outScenes.push({ spoken: ch }); }',
'    }',
'  }',
'  return outScenes;',
'}',
'function getActiveScenes() {',
'  const edited = scriptTextarea.value.trim();',
'  if (!edited) return [];',
'  if (edited === (CONFIG.rawScript || "").trim() && CONFIG.scenes && CONFIG.scenes.length) return CONFIG.scenes;',
'  return parseScriptScenesJS(edited);',
'}',
'function refreshSceneBadge() { document.getElementById("sc-count-lbl").innerText = getActiveScenes().length + " cenas"; }',
'refreshSceneBadge(); scriptTextarea.addEventListener("input", refreshSceneBadge);',
'document.getElementById("inp-bgm").addEventListener("change", (e) => { document.getElementById("bgm-vol-wrap").style.display = e.target.files.length ? "block" : "none"; });',
'document.getElementById("inp-videos").addEventListener("change", (e) => {',
'  const files = [...e.target.files]; if (!files.length) return;',
'  const totalMB = (files.reduce((acc, f) => acc + f.size, 0) / 1048576).toFixed(1);',
'  document.getElementById("vid-file-label").innerHTML = "✅ <b>" + files.length + " arquivo(s) (" + totalMB + " MB)</b><br/><span style=\'font-size:11px;color:#34d399;\'>Pronto para colar sem upload!</span>";',
'});',
'document.getElementById("open-tab-btn").addEventListener("click", () => {',
'  scriptTextarea.textContent = scriptTextarea.value;',
'  const blob = new Blob([document.documentElement.outerHTML], { type: "text/html;charset=utf-8" });',
'  window.open(URL.createObjectURL(blob), "_blank");',
'});',
'function logMsg(msg) {',
'  const lb = document.getElementById("log-box"); lb.style.display = "block";',
'  const div = document.createElement("div"); div.textContent = "[" + new Date().toLocaleTimeString() + "] " + msg;',
'  lb.appendChild(div); lb.scrollTop = lb.scrollHeight;',
'}',
'function setProgress(pct, text) {',
'  document.getElementById("prog-wrap").style.display = "block";',
'  document.getElementById("prog-bar").style.width = Math.min(100, Math.max(0, pct)) + "%";',
'  document.getElementById("status-txt").innerText = text;',
'}',
'function normalizeText(str) {',
'  if (!str) return "";',
'  return str.toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").replace(/[^a-z0-9\\s]/g, " ").replace(/\\s+/g, " ").trim();',
'}',
'function levenshteinRatio(a, b) {',
'  if (!a && !b) return 100; if (!a || !b) return 0;',
'  const m = a.length, n = b.length, dp = new Uint16Array(n + 1);',
'  for (let j = 0; j <= n; j++) dp[j] = j;',
'  for (let i = 1; i <= m; i++) {',
'    let prev = dp[0]; dp[0] = i;',
'    for (let j = 1; j <= n; j++) {',
'      const temp = dp[j], cost = a[i - 1] === b[j - 1] ? 0 : 1;',
'      dp[j] = Math.min(dp[j] + 1, dp[j - 1] + 1, prev + cost); prev = temp;',
'    }',
'  }',
'  return ((m + n - dp[n]) / (m + n)) * 100;',
'}',
'function tokenSortRatio(a, b) {',
'  return levenshteinRatio(a.split(" ").filter(Boolean).sort().join(" "), b.split(" ").filter(Boolean).sort().join(" "));',
'}',
'function encodeMonoWav12k(int16Samples, sampleRate) {',
'  const buffer = new ArrayBuffer(44 + int16Samples.length * 2), view = new DataView(buffer);',
'  const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };',
'  writeStr(0, "RIFF"); view.setUint32(4, 36 + int16Samples.length * 2, true); writeStr(8, "WAVE"); writeStr(12, "fmt ");',
'  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);',
'  view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);',
'  writeStr(36, "data"); view.setUint32(40, int16Samples.length * 2, true);',
'  for (let i = 0, offset = 44; i < int16Samples.length; i++, offset += 2) view.setInt16(offset, int16Samples[i], true);',
'  return new Blob([buffer], { type: "audio/wav" });',
'}',
'function formatSrtTime(secFloat) {',
'  const ms = Math.round((secFloat - Math.floor(secFloat)) * 1000), sInt = Math.floor(secFloat);',
'  const hrs = Math.floor(sInt / 3600), mins = Math.floor((sInt % 3600) / 60), secs = sInt % 60;',
'  return String(hrs).padStart(2, "0") + ":" + String(mins).padStart(2, "0") + ":" + String(secs).padStart(2, "0") + "," + String(ms).padStart(3, "0");',
'}',
'function buildSrt(orderedItems, scenes) {',
'  let curr = 0.0, idx = 1; const blocks = [];',
'  for (let i = 0; i < orderedItems.length; i++) {',
'    const it = orderedItems[i], dur = it.duration > 0.5 ? it.duration : 8.0;',
'    let txt = (it.matchedSceneIdx !== null && scenes[it.matchedSceneIdx]) ? scenes[it.matchedSceneIdx].spoken : "";',
'    if (!txt && it.transcript && !it.transcript.startsWith("(")) txt = it.transcript;',
'    if (txt) {',
'      const words = txt.split(/\\s+/);',
'      if (words.length > 9) {',
'        const mid = Math.floor(words.length / 2), half = dur / 2.0;',
'        blocks.push((idx++) + "\\n" + formatSrtTime(curr) + " --> " + formatSrtTime(curr + half - 0.08) + "\\n" + words.slice(0, mid).join(" ") + "\\n");',
'        blocks.push((idx++) + "\\n" + formatSrtTime(curr + half) + " --> " + formatSrtTime(curr + dur - 0.12) + "\\n" + words.slice(mid).join(" ") + "\\n");',
'      } else {',
'        blocks.push((idx++) + "\\n" + formatSrtTime(curr) + " --> " + formatSrtTime(curr + dur - 0.12) + "\\n" + txt + "\\n");',
'      }',
'    }',
'    curr += dur;',
'  }',
'  return blocks.join("\\n");',
'}',
'function assignClipsExclusivelyJS(clips, scenes, endKeywords, dropUnmatched, padMissingSlots) {',
'  const numScenes = scenes.length;',
'  if (!numScenes) {',
'    const kept = clips.filter(c => !dropUnmatched || !c.isMuted);',
'    kept.sort((a, b) => a.dateMs - b.dateMs || a.name.localeCompare(b.name, undefined, { numeric: true }));',
'    kept.forEach(c => { c.matchedSceneIdx = null; c.score = 100; });',
'    return { kept, discardedCount: clips.length - kept.length, missingScenes: [], paddedCount: 0 };',
'  }',
'  const sceneNorms = scenes.map(s => normalizeText(s.spoken || "")), wordFreq = {};',
'  const sceneWordSets = sceneNorms.map(sn => {',
'    const ws = new Set(sn.split(" ").filter(w => w.length >= 4));',
'    ws.forEach(w => { wordFreq[w] = (wordFreq[w] || 0) + 1; }); return ws;',
'  });',
'  const bestScorePerClip = new Float32Array(clips.length), bestScenePerClip = new Int32Array(clips.length).fill(-1), pairs = [];',
'  clips.forEach((clip, cIdx) => {',
'    clip.tNorm = normalizeText(clip.transcript || "");',
'    if (clip.isMuted || !clip.tNorm || clip.tNorm.length < 5) return;',
'    const tWords = new Set(clip.tNorm.split(" ").filter(w => w.length >= 4));',
'    const hasEndKw = endKeywords.some(kw => clip.tNorm.includes(kw));',
'    let maxSc = 0, maxIdx = -1;',
'    sceneNorms.forEach((sNorm, sIdx) => {',
'      if (!sNorm) return;',
'      let score = (levenshteinRatio(clip.tNorm, sNorm) * 0.62) + (tokenSortRatio(clip.tNorm, sNorm) * 0.38);',
'      let rareBonus = 0;',
'      tWords.forEach(w => { if (sceneWordSets[sIdx].has(w)) rareBonus += (wordFreq[w] === 1 ? 8.5 : (wordFreq[w] === 2 ? 3.5 : 0)); });',
'      score = Math.min(100, score + Math.min(22, rareBonus));',
'      if (hasEndKw && sIdx === numScenes - 1) score = Math.min(100, score + 18);',
'      else if (hasEndKw && sIdx < numScenes - 2) score -= 25;',
'      if (score > maxSc) { maxSc = score; maxIdx = sIdx; }',
'      pairs.push({ score, cIdx, sIdx });',
'    });',
'    bestScorePerClip[cIdx] = maxSc; bestScenePerClip[cIdx] = maxIdx;',
'  });',
'  pairs.sort((a, b) => b.score - a.score);',
'  const assigned = new Map(), sceneToClipMap = new Map(), acceptedClipsList = [];',
'  for (const p of pairs) {',
'    if (p.score < 50.0) break;',
'    if (assigned.has(p.cIdx) || sceneToClipMap.has(p.sIdx)) continue;',
'    if (p.sIdx !== bestScenePerClip[p.cIdx] && p.score < (bestScorePerClip[p.cIdx] - 7.5)) continue;',
'    const candNorm = clips[p.cIdx].tNorm; let isClone = false;',
'    for (const prev of acceptedClipsList) {',
'      if (Math.max(levenshteinRatio(candNorm, prev.tNorm), tokenSortRatio(candNorm, prev.tNorm)) >= 68.0) {',
'        if (levenshteinRatio(sceneNorms[p.sIdx], sceneNorms[prev.sIdx]) < 75.0) { isClone = true; break; }',
'      }',
'    }',
'    if (isClone) continue;',
'    assigned.set(p.cIdx, p); sceneToClipMap.set(p.sIdx, clips[p.cIdx]);',
'    acceptedClipsList.push({ cIdx: p.cIdx, sIdx: p.sIdx, tNorm: candNorm });',
'  }',
'  let discardedCount = 0;',
'  const unusedUniqueExtras = [];',
'  clips.forEach((clip, cIdx) => {',
'    if (assigned.has(cIdx)) {',
'      const m = assigned.get(cIdx); clip.position = m.sIdx; clip.matchedSceneIdx = m.sIdx; clip.score = Math.round(m.score * 10) / 10;',
'    } else {',
'      discardedCount++;',
'      if (!clip.isMuted && clip.tNorm && clip.tNorm.length >= 5) {',
'        const isDupOfAccepted = acceptedClipsList.some(prev => Math.max(levenshteinRatio(clip.tNorm, prev.tNorm), tokenSortRatio(clip.tNorm, prev.tNorm)) >= 68.0);',
'        if (!isDupOfAccepted) {',
'          unusedUniqueExtras.push(clip);',
'          acceptedClipsList.push({ cIdx: cIdx, sIdx: -1, tNorm: clip.tNorm });',
'        }',
'      }',
'    }',
'  });',
'  const missingScenes = []; for (let i = 0; i < numScenes; i++) { if (!sceneToClipMap.has(i)) missingScenes.push(i + 1); }',
'  let kept = [], paddedCount = 0;',
'  if (padMissingSlots && sceneToClipMap.size > 0) {',
'    let extraPtr = 0;',
'    for (let i = 0; i < numScenes; i++) {',
'      if (sceneToClipMap.has(i)) {',
'        kept.push(sceneToClipMap.get(i));',
'      } else if (extraPtr < unusedUniqueExtras.length) {',
'        const exClip = unusedUniqueExtras[extraPtr++];',
'        paddedCount++;',
'        kept.push({ name: "Extra_Inedito_Cena_" + (i + 1) + "_" + exClip.name, duration: exClip.duration || 8.0, byteLength: exClip.byteLength || 0, sizeHint: exClip.sizeHint || 0, matchedSceneIdx: i, score: 0, transcript: "(Clipe inedito do pacote usado na lacuna)", getUint8: exClip.getUint8 });',
'      }',
'    }',
'  } else {',
'    clips.forEach((clip, cIdx) => { if (assigned.has(cIdx)) kept.push(clip); else if (!dropUnmatched && !clip.isMuted) { clip.position = 99999 + cIdx; clip.matchedSceneIdx = null; clip.score = 0; kept.push(clip); } });',
'    kept.sort((a, b) => a.position - b.position || a.name.localeCompare(b.name, undefined, { numeric: true }));',
'  }',
'  return { kept, discardedCount, missingScenes, paddedCount };',
'}',
'let CACHED_CORE_BLOB_URL = null, CACHED_WASM_BLOB_URL = null;',
'async function fetchAsBlobUrl(url, mimeType) {',
'  const resp = await fetch(url); if (!resp.ok) throw new Error("HTTP " + resp.status);',
'  return URL.createObjectURL(new Blob([await resp.arrayBuffer()], { type: mimeType }));',
'}',
'async function createFreshFFmpegSingleThread() {',
'  if (!window.FFmpeg || !window.FFmpeg.createFFmpeg) throw new Error("FFmpeg CDN nao carregou.");',
'  if (!CACHED_CORE_BLOB_URL || !CACHED_WASM_BLOB_URL) {',
'    const cdns = ["[https://cdn.jsdelivr.net/npm/@ffmpeg/core-st@0.11.1/dist](https://cdn.jsdelivr.net/npm/@ffmpeg/core-st@0.11.1/dist)", "[https://unpkg.com/@ffmpeg/core-st@0.11.1/dist](https://unpkg.com/@ffmpeg/core-st@0.11.1/dist)"];',
'    for (const base of cdns) {',
'      try {',
'        CACHED_CORE_BLOB_URL = await fetchAsBlobUrl(base + "/ffmpeg-core.js", "text/javascript");',
'        CACHED_WASM_BLOB_URL = await fetchAsBlobUrl(base + "/ffmpeg-core.wasm", "application/wasm"); break;',
'      } catch (e) {}',
'    }',
'  }',
'  const ffmpeg = window.FFmpeg.createFFmpeg({ mainName: "main", corePath: CACHED_CORE_BLOB_URL, wasmPath: CACHED_WASM_BLOB_URL, workerPath: CACHED_CORE_BLOB_URL, log: false });',
'  await ffmpeg.load(); return ffmpeg;',
'}',
'async function runFFmpegSafe(ffInstance, argsArray) {',
'  try { await ffInstance.run(...argsArray); } catch (err) {',
'    const msg = String((err && (err.message || err)) || "");',
'    if (msg.includes("exit(0)") || (err && err.status === 0)) return;',
'    throw err;',
'  }',
'}',
'function safeCloseFFmpeg(ff) { if (ff) { try { ff.exit(); } catch (e) {} } }',
'async function joinScenesIntoSingleMp4(clipsSlice, voiceFile, bgmFile, bgmVol, progStart, progSpan, labelPrefix) {',
'  const batchSize = 18, numBatches = Math.ceil(clipsSlice.length / batchSize), tsChunks = []; let totalTsBytes = 0;',
'  for (let b = 0; b < numBatches; b++) {',
'    const sub = clipsSlice.slice(b * batchSize, (b + 1) * batchSize);',
'    setProgress(progStart + ((b + 1) / numBatches) * (progSpan * 0.72), "⚡ " + labelPrefix + "Colando lote " + (b + 1) + "/" + numBatches + " (" + sub.length + " cenas)...");',
'    await yieldUI();',
'    let ffBatch = await createFreshFFmpegSingleThread();',
'    try {',
'      const concatLines = [];',
'      for (let k = 0; k < sub.length; k++) { const fn = "in_" + k + ".mp4"; ffBatch.FS("writeFile", fn, await sub[k].getUint8()); concatLines.push("file \'" + fn + "\'"); }',
'      ffBatch.FS("writeFile", "list.txt", new TextEncoder().encode(concatLines.join("\\n")));',
'      await runFFmpegSafe(ffBatch, ["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-bsf:v", "h264_mp4toannexb", "-f", "mpegts", "batch.ts"]);',
'      const tsCopy = ffBatch.FS("readFile", "batch.ts").slice(); tsChunks.push(tsCopy); totalTsBytes += tsCopy.byteLength;',
'    } finally { safeCloseFFmpeg(ffBatch); }',
'  }',
'  setProgress(progStart + progSpan * 0.80, "🔗 " + labelPrefix + "Empacotando .MP4 continuo..."); await yieldUI();',
'  let mergedTs = new Uint8Array(totalTsBytes), offset = 0;',
'  for (let i = 0; i < tsChunks.length; i++) { mergedTs.set(tsChunks[i], offset); offset += tsChunks[i].byteLength; tsChunks[i] = null; }',
'  let ffMux = await createFreshFFmpegSingleThread(), finalBytes = null;',
'  try {',
'    ffMux.FS("writeFile", "all.ts", mergedTs); mergedTs = null;',
'    const muxArgs = totalTsBytes > 300 * 1048576 ? ["-i", "all.ts", "-c", "copy", "-bsf:a", "aac_adtstoasc", "joined.mp4"] : ["-i", "all.ts", "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", "joined.mp4"];',
'    await runFFmpegSafe(ffMux, muxArgs);',
'    if (!voiceFile && !bgmFile) return new Blob([ffMux.FS("readFile", "joined.mp4")], { type: "video/mp4" });',
'    finalBytes = ffMux.FS("readFile", "joined.mp4").slice();',
'  } finally { safeCloseFFmpeg(ffMux); }',
'  if (voiceFile) {',
'    setProgress(progStart + progSpan * 0.90, "🎙️ " + labelPrefix + "Sincronizando duracao e locucao principal..."); await yieldUI();',
'    const estVideoSec = clipsSlice.reduce((acc, c) => acc + (c.duration || 8.0), 0);',
'    let audioSec = estVideoSec;',
'    try {',
'      const AudioCtx = window.AudioContext || window.webkitAudioContext, actxA = new AudioCtx();',
'      const abVoice = await actxA.decodeAudioData(await voiceFile.arrayBuffer());',
'      audioSec = abVoice.duration || estVideoSec;',
'      try { await actxA.close(); } catch (e) {}',
'    } catch (e) {}',
'    let ffVoice = await createFreshFFmpegSingleThread();',
'    try {',
'      const vIn = "v." + (voiceFile.name.split(".").pop() || "mp3");',
'      ffVoice.FS("writeFile", "base.mp4", finalBytes); finalBytes = null;',
'      ffVoice.FS("writeFile", vIn, new Uint8Array(await voiceFile.arrayBuffer()));',
'      const ratio = (estVideoSec > 1 && audioSec > estVideoSec + 1.0) ? Math.min(1.35, audioSec / estVideoSec) : 1.0;',
'      if (ratio > 1.02) {',
'        logMsg("⏱️ Ajustando ritmo visual (" + ratio.toFixed(2) + "x) para o audio nao adiantar em relacao as cenas...");',
'        await runFFmpegSafe(ffVoice, ["-i", "base.mp4", "-i", vIn, "-filter_complex", "[0:v]setpts=" + ratio.toFixed(4) + "*PTS[vout]", "-map", "[vout]", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-c:a", "aac", "-b:a", "160k", "-shortest", "voiced.mp4"]);',
'      } else {',
'        await runFFmpegSafe(ffVoice, ["-i", "base.mp4", "-i", vIn, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "voiced.mp4"]);',
'      }',
'      if (!bgmFile) return new Blob([ffVoice.FS("readFile", "voiced.mp4")], { type: "video/mp4" });',
'      finalBytes = ffVoice.FS("readFile", "voiced.mp4").slice();',
'    } finally { safeCloseFFmpeg(ffVoice); }',
'  }',
'  if (bgmFile) {',
'    setProgress(progStart + progSpan * 0.95, "🎵 " + labelPrefix + "Mixando musica de fundo..."); await yieldUI();',
'    let ffBgm = await createFreshFFmpegSingleThread();',
'    try {',
'      const bIn = "b." + (bgmFile.name.split(".").pop() || "mp3");',
'      ffBgm.FS("writeFile", "base.mp4", finalBytes); finalBytes = null;',
'      ffBgm.FS("writeFile", bIn, new Uint8Array(await bgmFile.arrayBuffer()));',
'      await runFFmpegSafe(ffBgm, ["-i", "base.mp4", "-stream_loop", "-1", "-i", bIn, "-filter_complex", "[1:a]volume=" + bgmVol.toFixed(3) + "[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]", "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "bgm_out.mp4"]);',
'      return new Blob([ffBgm.FS("readFile", "bgm_out.mp4")], { type: "video/mp4" });',
'    } finally { safeCloseFFmpeg(ffBgm); }',
'  }',
'  return new Blob([finalBytes], { type: "video/mp4" });',
'}',
'async function transcribeBatchGroq(wavBlob, apiKey, langCode) {',
'  const sleep = ms => new Promise(r => setTimeout(r, ms));',
'  for (let attempt = 0; attempt < 5; attempt++) {',
'    const fd = new FormData(); fd.append("file", wavBlob, "batch.wav"); fd.append("model", "whisper-large-v3-turbo"); fd.append("language", langCode); fd.append("response_format", "verbose_json"); fd.append("timestamp_granularities[]", "word"); fd.append("timestamp_granularities[]", "segment");',
'    const resp = await fetch("[https://api.groq.com/openai/v1/audio/transcriptions](https://api.groq.com/openai/v1/audio/transcriptions)", { method: "POST", headers: { "Authorization": "Bearer " + apiKey }, body: fd });',
'    if (resp.status === 200) return await resp.json();',
'    if (resp.status === 429) { logMsg("⏳ Pausa de 6s (limite gratuito Whisper)..."); await sleep(6000); continue; }',
'    throw new Error("Whisper HTTP " + resp.status);',
'  }',
'  throw new Error("Limite temporario Whisper.");',
'}',
'document.getElementById("btn-run").addEventListener("click", async () => {',
'  const rawFiles = [...document.getElementById("inp-videos").files];',
'  if (!rawFiles.length) { alert("Selecione primeiro o arquivo .ZIP ou os videos .MP4!"); return; }',
'  const activeScenes = getActiveScenes(), sortMode = document.getElementById("sel-sort").value;',
'  const dropMuted = document.getElementById("chk-drop-muted").checked, preferSingleFile = document.getElementById("chk-single-file").checked;',
'  const voiceFile = document.getElementById("inp-voice").files[0] || null, bgmFile = document.getElementById("inp-bgm").files[0] || null;',
'  const padMissing = document.getElementById("chk-pad-missing").checked;',
'  const bgmVol = parseInt(document.getElementById("inp-bgm-vol").value || "12", 10) / 100.0;',
'  const btn = document.getElementById("btn-run"); btn.disabled = true;',
'  document.getElementById("dl-box").style.display = "none"; document.getElementById("log-box").innerHTML = "";',
'  try {',
'    setProgress(3, "📂 Lendo pacote de videos na memoria do seu PC..."); await yieldUI();',
'    const clipEntries = [];',
'    for (const f of rawFiles) {',
'      if (f.name.toLowerCase().endsWith(".zip")) {',
'        const zip = await JSZip.loadAsync(f);',
'        for (const path of Object.keys(zip.files)) {',
'          const zObj = zip.files[path];',
'          if (!zObj.dir && path.toLowerCase().endsWith(".mp4") && !path.startsWith("__MACOSX")) {',
'            const baseName = path.split("/").pop();',
'            if (baseName && !baseName.startsWith("._")) clipEntries.push({ name: baseName, dateMs: zObj.date ? zObj.date.getTime() : 0, getUint8: async () => await zObj.async("uint8array"), sizeHint: zObj._data && zObj._data.uncompressedSize ? zObj._data.uncompressedSize : 0 });',
'          }',
'        }',
'      } else if (f.name.toLowerCase().endsWith(".mp4")) {',
'        clipEntries.push({ name: f.name, dateMs: f.lastModified || 0, getUint8: async () => new Uint8Array(await f.arrayBuffer()), sizeHint: f.size });',
'      }',
'    }',
'    if (!clipEntries.length) throw new Error("Nenhum .MP4 valido encontrado!");',
'    logMsg("✅ " + clipEntries.length + " clipes localizados!");',
'    const isNumberedStockZip = clipEntries.every(c => /^Cena_\\d+\\.mp4$/i.test(c.name));',
'    const effectiveSort = isNumberedStockZip ? "alpha" : sortMode;',
'    if (isNumberedStockZip) logMsg("🏙️ Pacote numerado de Cidades Reais detectado (Cena_001..): mantendo ordem cronologica e ritmo dinamico!");',
'    const needAudioCheck = (dropMuted && effectiveSort !== "alpha") || (effectiveSort === "whisper");',
'    const sampleRateTarget = 12000, slotSeconds = 11, pcm12kPerClip = new Array(clipEntries.length).fill(null);',
'    if (needAudioCheck) {',
'      const AudioCtx = window.AudioContext || window.webkitAudioContext, actx = new AudioCtx();',
'      try {',
'        for (let i = 0; i < clipEntries.length; i++) {',
'          setProgress(5 + ((i + 1) / clipEntries.length) * 26, "🎧 Analisando clipe " + (i + 1) + "/" + clipEntries.length + "...");',
'          const bytes = await clipEntries[i].getUint8(); clipEntries[i].byteLength = bytes.byteLength;',
'          try {',
'            const abuf = await actx.decodeAudioData(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));',
'            clipEntries[i].duration = abuf.duration || 8.0; const ch0 = abuf.getChannelData(0);',
'            let sumSq = 0, countRms = 0; const stepRms = Math.max(1, Math.floor(ch0.length / 8000));',
'            for (let k = 0; k < ch0.length; k += stepRms) { sumSq += ch0[k] * ch0[k]; countRms++; }',
'            clipEntries[i].isMuted = (Math.sqrt(sumSq / Math.max(1, countRms)) < 0.0045);',
'            if (!clipEntries[i].isMuted && effectiveSort === "whisper") {',
'              const ratio = abuf.sampleRate / sampleRateTarget, maxSamples = Math.min(Math.floor(ch0.length / ratio), Math.floor(sampleRateTarget * 8.4));',
'              const down = new Int16Array(maxSamples);',
'              for (let s = 0; s < maxSamples; s++) { const v = Math.max(-1, Math.min(1, ch0[Math.floor(s * ratio)])); down[s] = v < 0 ? v * 0x8000 : v * 0x7FFF; }',
'              pcm12kPerClip[i] = down;',
'            }',
'          } catch (decErr) { clipEntries[i].duration = 8.0; clipEntries[i].isMuted = true; }',
'        }',
'      } finally { try { await actx.close(); } catch (e) {} }',
'    } else { clipEntries.forEach(c => { c.duration = isNumberedStockZip ? 6.5 : 8.0; c.isMuted = false; }); }',
'    let orderedClips = [], discardedCount = 0, missingScenes = [], paddedCount = 0;',
'    const canUseWhisper = (effectiveSort === "whisper") && CONFIG.groqKey && CONFIG.groqKey.startsWith("gsk_") && activeScenes.length > 0;',
'    if (canUseWhisper) {',
'      const speakableIndices = []; clipEntries.forEach((c, idx) => { if (!c.isMuted && pcm12kPerClip[idx]) speakableIndices.push(idx); });',
'      const batchSize = 7, totalBatches = Math.ceil(speakableIndices.length / batchSize);',
'      for (let b = 0; b < totalBatches; b++) {',
'        const sliceIdxs = speakableIndices.slice(b * batchSize, (b + 1) * batchSize);',
'        setProgress(32 + ((b + 1) / Math.max(1, totalBatches)) * 24, "🧠 Pareando falas IA (Lote " + (b + 1) + "/" + totalBatches + ")...");',
'        const batchPcm = new Int16Array(sliceIdxs.length * slotSeconds * sampleRateTarget);',
'        sliceIdxs.forEach((origIdx, slotPos) => { batchPcm.set(pcm12kPerClip[origIdx], slotPos * slotSeconds * sampleRateTarget); pcm12kPerClip[origIdx] = null; });',
'        const wData = await transcribeBatchGroq(encodeMonoWav12k(batchPcm, sampleRateTarget), CONFIG.groqKey, CONFIG.whisperLang);',
'        const buckets = Array.from({ length: sliceIdxs.length }, () => []);',
'        if (wData.words && wData.words.length > 0) {',
'          for (const w of wData.words) { const sPos = Math.min(sliceIdxs.length - 1, Math.max(0, Math.floor(((w.start || 0) + 0.15) / slotSeconds))); buckets[sPos].push(w.word); }',
'        } else if (wData.segments && wData.segments.length > 0) {',
'          for (const seg of wData.segments) { const sPos = Math.min(sliceIdxs.length - 1, Math.max(0, Math.floor((((seg.start || 0) + (seg.end || 0)) / 2.0) / slotSeconds))); buckets[sPos].push(seg.text); }',
'        }',
'        sliceIdxs.forEach((origIdx, slotPos) => { clipEntries[origIdx].transcript = buckets[slotPos].join(" ").replace(/\\s+/g, " ").trim(); if (!clipEntries[origIdx].transcript) clipEntries[origIdx].isMuted = true; });',
'      }',
'      const matchRes = assignClipsExclusivelyJS(clipEntries, activeScenes, CONFIG.endKeywords, dropMuted, padMissing);',
'      orderedClips = matchRes.kept; discardedCount = matchRes.discardedCount; missingScenes = matchRes.missingScenes; paddedCount = matchRes.paddedCount;',
'      if (!orderedClips.length && clipEntries.length) { orderedClips = clipEntries.filter(c => !c.isMuted); if (!orderedClips.length) orderedClips = clipEntries; }',
'    } else if (effectiveSort === "chron_flow" || (effectiveSort === "whisper" && !canUseWhisper)) {',
'      orderedClips = clipEntries.filter(c => !dropMuted || !c.isMuted); discardedCount = clipEntries.length - orderedClips.length;',
'      orderedClips.sort((a, b) => (a.dateMs - b.dateMs) || a.name.localeCompare(b.name, undefined, { numeric: true }));',
'      orderedClips.forEach((c, idx) => { c.matchedSceneIdx = idx < activeScenes.length ? idx : null; c.transcript = "(Ordem do pacote)"; c.score = 100; });',
'    } else {',
'      orderedClips = [...clipEntries].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));',
'      orderedClips.forEach((c, idx) => { c.matchedSceneIdx = idx < activeScenes.length ? idx : null; c.transcript = "(Ordem numerada)"; c.score = 100; });',
'    }',
'    const totalSelectedMB = orderedClips.reduce((acc, c) => acc + (c.byteLength || c.sizeHint || 0), 0) / 1048576;',
'    if (paddedCount > 0) logMsg("🛡️ Zero-Loop: " + paddedCount + " lacuna(s) preenchida(s) exclusivamente com clipes ineditos do pacote!");',
'    const partBlobs = []; let mustSplit = (!preferSingleFile && totalSelectedMB > 650) || (totalSelectedMB > 1250);',
'    if (!mustSplit) {',
'      try {',
'        const singleBlob = await joinScenesIntoSingleMp4(orderedClips, voiceFile, bgmFile, bgmVol, 58, 40, "");',
'        partBlobs.push({ name: "VIDEO_FINAL_LIMPO_COMPLETO.mp4", label: "💾 BAIXAR VÍDEO COMPLETO", blob: singleBlob });',
'      } catch (memErr) { mustSplit = true; }',
'    }',
'    if (mustSplit && partBlobs.length === 0) {',
'      const numParts = Math.max(2, Math.ceil(totalSelectedMB / 500)), perPart = Math.ceil(orderedClips.length / numParts);',
'      for (let p = 0; p < numParts; p++) {',
'        const sub = orderedClips.slice(p * perPart, (p + 1) * perPart), span = 40 / numParts;',
'        const pBlob = await joinScenesIntoSingleMp4(sub, null, bgmFile, bgmVol, 58 + p * span, span, "[Parte " + (p + 1) + "] ");',
'        partBlobs.push({ name: "VIDEO_FINAL_PARTE_" + (p + 1) + ".mp4", label: "💾 BAIXAR PARTE " + (p + 1), blob: pBlob });',
'      }',
'    }',
'    const srtUrl = URL.createObjectURL(new Blob([buildSrt(orderedClips, activeScenes)], { type: "text/plain;charset=utf-8" }));',
'    setProgress(100, "🎉 Vídeo pronto e sincronizado!");',
'    document.getElementById("dl-box").style.display = "block";',
'    const sumMB = partBlobs.reduce((acc, b) => acc + b.blob.size, 0) / 1048576;',
'    document.getElementById("dl-summary").innerText = "✅ MONTAGEM v4.0 CONCLUÍDA! " + orderedClips.length + " clipes únicos (" + sumMB.toFixed(1) + " MB)" + (paddedCount > 0 ? " | 🛡️ " + paddedCount + " extra(s) inédito(s)" : "");',
'    document.getElementById("dl-missing").innerText = missingScenes.length ? ("⚠️ Cenas não geradas no Flow: Cena(s) " + missingScenes.join(", ") + ".") : "";',
'    const btnContainer = document.getElementById("dl-buttons-container"); btnContainer.innerHTML = "";',
'    partBlobs.forEach(pb => {',
'      const a = document.createElement("a"); a.className = "dl-btn dl-mp4"; a.href = URL.createObjectURL(pb.blob); a.download = pb.name;',
'      a.innerText = pb.label + " (" + (pb.blob.size / 1048576).toFixed(1) + " MB .MP4)"; btnContainer.appendChild(a);',
'    });',
'    const aSrt = document.createElement("a"); aSrt.className = "dl-btn dl-srt"; aSrt.href = srtUrl; aSrt.download = "Legenda_Sincronizada.srt"; aSrt.innerText = "📝 BAIXAR LEGENDA (.SRT)"; btnContainer.appendChild(aSrt);',
'  } catch (err) {',
'    const msg = (err && (err.message || String(err))) || "Use Abrir em Aba Dedicada (+RAM)!";',
'    setProgress(0, "❌ Erro: " + msg); logMsg("ERRO: " + msg);',
'  } finally { btn.disabled = false; }',
'});',
'</script></body></html>'
]

def render_ffmpeg_wasm_assembler(raw_script, lang_label, groq_api_key, is_vertical, preserve_1to1=False):
    scenes_parsed = extract_scenes_for_prompts(raw_script, lang_label, preserve_1to1_blocks=preserve_1to1)
    js_scenes = [{"spoken": sc.get("spoken", "")} for sc in scenes_parsed if sc.get("spoken")]
    cfg = {
        "rawScript": raw_script or "",
        "scenes": js_scenes,
        "groqKey": groq_api_key if (groq_api_key and groq_api_key.startswith("gsk_")) else "",
        "whisperLang": LANGUAGES[lang_label]["whisper_code"],
        "endKeywords": LANGUAGES[lang_label]["end_keywords"],
        "isVertical": is_vertical,
        "preserve1to1": preserve_1to1
    }
    safe_json = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    html_out = "\n".join(FFMPEG_WASM_HTML_LINES).replace("__CONFIG_JSON__", safe_json)
    components.html(html_out, height=840, scrolling=True)
# ===============================================================================================

# ================= TOPO DO ESTÚDIO & VÍDEO TUTORIAL =================
is_admin = (st.session_state.get("user_role") == "admin")
col_hdr1, col_hdr2 = st.columns([5, 1])
with col_hdr1:
    st.title("🎬 Estúdio Pro Ultimate — Vídeos 16:9 & 9:16, FFmpeg.wasm v4.0 & SEO")
with col_hdr2:
    st.caption(f"👤 `{st.session_state.get('user_email', '')}`")
    if st.button("🔒 Sair", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

with st.expander("▶️ PASSO A PASSO RÁPIDO: Como usar Cidades Reais ou Google Flow v4.0"):
    st.markdown(
        "* **🤖 Prompts para o Google Flow (Opção A — v4.0 Anti-Repetição):** Gera prompts em linha única com memória entre lotes para nunca repetir escritório/costureira/café e bloqueia urnas, estádios, morros litorâneos e letreiros.\n"
        "* **🏙️ Imagens Reais das Cidades (Opção B):** Puxa fotos reais da própria cidade falada na Wikimedia Commons (e Pexels/Pixabay se você colar as chaves) com filtro anti-marcas/datas e movimento *Ken Burns* dinâmico.\n"
        "* **⚡ Montagem Local (Aba 2):** Junta o `.ZIP` sem reciclar clipes já usados e ajusta o ritmo para o áudio não adiantar."
    )

col_top1, col_top2, col_top3 = st.columns([1.1, 1.1, 1.6])
with col_top1:
    selected_lang = st.selectbox("🌍 Idioma do Projeto:", list(LANGUAGES.keys()))
with col_top2:
    aspect_ratio = st.selectbox(
        "📐 Formato da Tela:",
        ["🖥️ 16:9 Horizontal (YouTube Longo)", "📱 9:16 Vertical (TikTok / Shorts / Reels)"]
    )
    is_vertical = ("9:16" in aspect_ratio)
    aspect_short = "Vertical 9:16 portrait video" if is_vertical else "Horizontal 16:9 widescreen video"

with col_top3:
    if is_admin:
        admin_secret_key = ""
        pexels_secret_key = ""
        pixabay_secret_key = ""
        try:
            admin_secret_key = str(st.secrets.get("API_KEY", "") or st.secrets.get("GEMINI_API_KEY", "")).strip()
            pexels_secret_key = str(st.secrets.get("PEXELS_API_KEY", "")).strip()
            pixabay_secret_key = str(st.secrets.get("PIXABAY_API_KEY", "")).strip()
        except Exception:
            pass
        override_key = st.text_input(
            "🔑 Modo Admin (Sua chave oculta já está ativa — ou cole outra):",
            value="",
            type="password",
            placeholder="Usando sua API_KEY oculta automaticamente"
        )
        active_api_key = override_key.strip() if override_key.strip() else admin_secret_key
        with st.expander("🖼️ Chaves Opcionais Pexels / Pixabay (Complemento para Cidades Reais)"):
            pexels_key = st.text_input("Pexels API Key:", value=pexels_secret_key, type="password")
            pixabay_key = st.text_input("Pixabay API Key:", value=pixabay_secret_key, type="password")
    else:
        active_api_key = st.text_input(
            "🔑 Sua Chave Gratuita Groq ('gsk_...' — cole e aperte ENTER):",
            value="",
            type="password",
            placeholder="Pegue grátis em [console.groq.com/keys](https://console.groq.com/keys)"
        ).strip()
        with st.expander("🖼️ Chaves Opcionais Pexels / Pixabay (Complemento para Cidades Reais)"):
            pexels_key = st.text_input("Sua chave Pexels (Opcional):", value="", type="password")
            pixabay_key = st.text_input("Sua chave Pixabay (Opcional):", value="", type="password")

tab1, tab2, tab3 = st.tabs([
    "📝 1. Personagens, Roteiro & Prompts v4.0",
    "⚡ 2. Montagem Local FFmpeg.wasm v4.0 (Zero Clones + Sync)",
    "🚀 3. Kit Publicação Viral (Títulos, SEO & Capa)"
])

with tab1:
    cf_btn1, cf_btn2 = st.columns([1, 1])
    with cf_btn1:
        components.html(
            '<button onclick="window.open(\'[https://labs.google/fx/pt/tools/flow](https://labs.google/fx/pt/tools/flow)\',\'FlowPopup\',\'width=980,height=860,left=920,top=60\');" '
            'style="width:100%;padding:10px 14px;background:#1d4ed8;color:white;border:none;border-radius:8px;font-weight:600;font-family:sans-serif;cursor:pointer;font-size:14px;">'
            '⚡ Abrir Google Flow em Janela Lateral (Login Seguro)</button>',
            height=48
        )
    with cf_btn2:
        st.download_button(
            "🧩 Baixar Extensão Chrome VIP v2.0 (Linha Única — Evita Limite de Alta Demanda)",
            data=build_chrome_extension_zip(),
            file_name="Extensao_VIP_Estudio_Pro_Flow_v2.zip",
            mime="application/zip",
            use_container_width=True
        )

    st.markdown("### 🎛️ Passo 1: Modo de Áudio e Upload dos Personagens / Produto")
    audio_mode = st.radio(
        "Como será o áudio e a atuação deste vídeo?",
        [
            "🎙️ Modo 1: Narrador Fixo (Ideal p/ Histórias, Receitas, Produtos e Documentários — B-Roll Puro)",
            "🗣️ Modo 2: Diálogo Entre Personagens (2 Personagens Conversando com Lip-Sync)",
            "🎧 Modo 3: Usar Meu Próprio Áudio Gravado (.MP3 / .WAV — Sincronia 1:1 de 8 em 8s + Anti-Repetição)"
        ]
    )

    voice_choice = "🎙️ Voz Masculina Fixa (Barítono 35 anos)"
    custom_voice_timbre = ""
    mute_flow_for_custom = False
    has_ref_image = False

    if "Modo 1" in audio_mode or "Modo 3" in audio_mode:
        cm1, cm2 = st.columns([1, 1])
        with cm1:
            if "Modo 1" in audio_mode:
                voice_choice = st.radio("Gênero da Voz Fixa:", ["🎙️ Voz Masculina Fixa (Barítono 35 anos)", "🎙️ Voz Feminina Fixa (Mezzo-Soprano 32 anos)"])
                custom_voice_timbre = st.text_input("Assinatura extra de voz (Opcional):", placeholder="Ex: Sotaque mineiro acolhedor, ritmo calmo")
            else:
                ref_audio_file = st.file_uploader("🎵 Suba seu áudio gravado (.mp3, .wav, .m4a) para fatiar de 8 em 8s:", type=["mp3", "wav", "m4a", "ogg"])
                mute_flow_for_custom = st.checkbox("Gerar vídeos mudos no Flow (Recomendado deixar DESMARCADO para alinhamento automático!)", value=False)
                if ref_audio_file is not None:
                    if st.button("🎧 LER MEU ÁUDIO E MONTAR ROTEIRO SINCRONIZADO (8 EM 8s)", type="primary", use_container_width=True):
                        with st.spinner("Transcrevendo seu áudio em janelas cravadas de 8.0 segundos (Whisper Turbo)..."):
                            ffmpeg_exe = get_ffmpeg()
                            tmp_dir_a = tempfile.mkdtemp()
                            try:
                                tmp_aud = os.path.join(tmp_dir_a, ref_audio_file.name)
                                with open(tmp_aud, "wb") as fa:
                                    fa.write(ref_audio_file.getbuffer())
                                t_script, dur_s, n_sc = transcribe_uploaded_audio_chunks(
                                    tmp_aud, LANGUAGES[selected_lang]["sr_code"], LANGUAGES[selected_lang]["whisper_code"], active_api_key, ffmpeg_exe
                                )
                                st.session_state["saved_script"] = t_script
                                st.session_state["custom_audio_1to1_lock"] = True
                                st.session_state["auto_duration_min"] = max(1, math.ceil(dur_s / 60.0))
                                st.success(f"✅ Áudio transcrito ({dur_s:.1f}s ➔ {n_sc} cenas exatas de 8s)! Agora clique na Opção A ou Opção B lá embaixo.")
                            finally:
                                shutil.rmtree(tmp_dir_a, ignore_errors=True)
        with cm2:
            up_single = st.file_uploader("📸 Opcional: Subir Foto do Personagem, Prato ou Produto Fixo:", type=["png", "jpg", "jpeg", "webp"], key="up_single")
            if up_single is not None:
                has_ref_image = True
                st.image(up_single, width=140, caption="Referência Visual")
                if st.button("🔍 EXTRAIR DNA VISUAL DA FOTO (IA)", key="btn_single_dna", use_container_width=True):
                    with st.spinner("Analisando cores, formato e detalhes na foto..."):
                        dna_res, err_v = analyze_character_photo(up_single, active_api_key)
                        if err_v:
                            st.error(err_v)
                        else:
                            st.session_state["_pending_cast_sync"] = {"dna_single_char": dna_res}
                            st.rerun()
            st.text_area(
                "🧬 Trava Visual Fixa de Personagem / Receita / Produto (Deixe vazio para Documentários de Cidades!):",
                key="dna_single_char",
                height=90
            )

    elif "Modo 2" in audio_mode:
        orient_label = "9:16" if is_vertical else "16:9"
        st.info(f"💡 **Modo Diálogo Inteligente ({orient_label}):** Suba fotos OU digite o tema no Passo 2 para adaptação automática de época.")
        up_col1, up_col2 = st.columns([1, 1])
        with up_col1:
            up_char_a = st.file_uploader("📸 Subir Foto do Personagem A (Opcional):", type=["png", "jpg", "jpeg", "webp"], key="up_a")
            if up_char_a is not None:
                has_ref_image = True
                st.image(up_char_a, width=140)
        with up_col2:
            up_char_b = st.file_uploader("📸 Subir Foto do Personagem B (Opcional):", type=["png", "jpg", "jpeg", "webp"], key="up_b")
            if up_char_b is not None:
                has_ref_image = True
                st.image(up_char_b, width=140)

        if up_char_a is not None or up_char_b is not None:
            b_col1, b_col2 = st.columns([1, 1])
            with b_col1:
                if st.button("🔍 EXTRAIR DNA FÍSICO E ROUPAS DAS FOTOS (IA)", type="primary", use_container_width=True):
                    sync_d = {}
                    if up_char_a is not None:
                        dna_a, err_a = analyze_character_photo(up_char_a, active_api_key)
                        if not err_a:
                            sync_d["dna_char_a"] = dna_a
                    if up_char_b is not None:
                        dna_b, err_b = analyze_character_photo(up_char_b, active_api_key)
                        if not err_b:
                            sync_d["dna_char_b"] = dna_b
                    if sync_d:
                        st.session_state["_pending_cast_sync"] = sync_d
                        st.rerun()
            with b_col2:
                duo_png = build_duo_reference_card(up_char_a, up_char_b, is_vertical=is_vertical)
                if duo_png:
                    st.download_button(f"🖼️ Baixar Cartão {orient_label}", data=duo_png, file_name="Referencia_Flow.png", mime="image/png", use_container_width=True)

        cd1, cd2 = st.columns([1, 1])
        with cd1:
            st.text_area("👤 DNA Físico e Roupa Fixa — Personagem A:", key="dna_char_a", height=95)
            st.text_input("🎙️ Trava de Voz — Personagem A:", key="voice_char_a")
        with cd2:
            st.text_area("👤 DNA Físico e Roupa Fixa — Personagem B:", key="dna_char_b", height=95)
            st.text_input("🎙️ Trava de Voz — Personagem B:", key="voice_char_b")

    st.divider()
    st.markdown("### 🤖 Passo 2: Gerar Roteiro pela IA ou Colar Qualquer Roteiro / Texto Puro")
    col_t1, col_t2, col_t3 = st.columns([3, 1, 1])
    with col_t1:
        video_title = st.text_input("Título ou Tema Geral do Vídeo (Coloque o nome das cidades!):", placeholder="Ex: Montes Claros vs Governador Valadares / Juiz de Fora MG")
    with col_t2:
        duration_min = st.number_input("Duração (Minutos):", min_value=1, max_value=15, value=st.session_state["auto_duration_min"], step=1)
    with col_t3:
        total_scenes_calc = max(4, int((duration_min * 60) // 8))
        st.metric("Total de Cenas (8s)", f"{total_scenes_calc} cenas")

    cs1, cs2 = st.columns([1, 1])
    with cs1:
        style_choice = st.selectbox("Estilo Visual Fixo:", list(STYLE_PRESETS.keys()))
        custom_style = st.text_input("Descreva o estilo visual personalizado:") if style_choice == "Personalizado (Definir abaixo)" else ""

        if st.button("🪄 CRIAR ROTEIRO COMPLETO PELA IA", use_container_width=True):
            if not video_title.strip():
                st.warning("Digite o tema ou situação primeiro.")
            else:
                st.session_state["custom_audio_1to1_lock"] = False
                eff_a = st.session_state.get("dna_char_a", "").strip()
                eff_b = st.session_state.get("dna_char_b", "").strip()
                if "Modo 2" in audio_mode and not has_ref_image and (not eff_a or not eff_b or (eff_a == DEFAULT_CHAR_A and eff_b == DEFAULT_CHAR_B)):
                    with st.spinner(f"🎭 Adaptando personagens para '{video_title}'..."):
                        adapted = auto_adapt_dialogue_cast(video_title.strip(), style_choice, active_api_key)
                        if adapted:
                            eff_a, eff_b = adapted["DNA_A"], adapted["DNA_B"]
                            st.session_state["_pending_cast_sync"] = {
                                "dna_char_a": eff_a, "dna_char_b": eff_b,
                                "voice_char_a": adapted.get("VOICE_A", DEFAULT_VOICE_A),
                                "voice_char_b": adapted.get("VOICE_B", DEFAULT_VOICE_B)
                            }
                with st.spinner(f"Criando roteiro linear ({total_scenes_calc} cenas)..."):
                    script_out, err_msg = generate_ai_script(
                        video_title, total_scenes_calc, selected_lang, style_choice, audio_mode, aspect_short,
                        eff_a, eff_b, st.session_state.get("dna_single_char", ""), active_api_key
                    )
                    if err_msg:
                        st.error(err_msg)
                    else:
                        st.session_state["saved_script"] = script_out
                        st.rerun()

        auto_director_enabled = st.checkbox("🎬 Diretor Visual Anti-Repetição + Trava Minas/Interior (v4.0)", value=True)
        lock_1to1_mode = st.checkbox(
            "🔒 Trava 1-para-1 de Blocos (Mantém 1 cena de 8s por bloco — Ideal p/ Áudio Próprio)",
            value=("Modo 3" in audio_mode or st.session_state.get("custom_audio_1to1_lock", False))
        )

    with cs2:
        script_for_prompts = st.text_area(
            "Roteiro ou Texto Puro:",
            value=st.session_state["saved_script"],
            height=275
        )

    st.markdown("---")
    st.markdown("### 🤖 Opção A — Gerar Prompts em Linha Única para o Google Flow (Veo 3 v4.0 Anti-Repetição)")
    if st.button("✨ FATIAR EM 8s, TRAVAR CONSISTÊNCIA & GERAR PROMPTS PARA O GOOGLE FLOW", type="primary", use_container_width=True):
        if not script_for_prompts.strip():
            st.warning("Gere ou cole um roteiro/texto primeiro.")
        else:
            st.session_state["saved_script"] = script_for_prompts
            is_silent_custom = ("Modo 3" in audio_mode and mute_flow_for_custom)
            scenes = extract_scenes_for_prompts(
                script_for_prompts, selected_lang, preserve_1to1_blocks=lock_1to1_mode, allow_empty_speech=is_silent_custom
            )

            eff_dna_a = st.session_state.get("dna_char_a", "").strip()
            eff_dna_b = st.session_state.get("dna_char_b", "").strip()
            eff_voice_a = st.session_state.get("voice_char_a", "").strip()
            eff_voice_b = st.session_state.get("voice_char_b", "").strip()

            if "Modo 2" in audio_mode and video_title.strip() and active_api_key:
                if not eff_dna_a or not eff_dna_b or (not has_ref_image and eff_dna_a == DEFAULT_CHAR_A and eff_dna_b == DEFAULT_CHAR_B):
                    with st.spinner(f"🎭 Preenchendo aparência fiel à época para '{video_title}'..."):
                        adapted = auto_adapt_dialogue_cast(video_title.strip(), style_choice, active_api_key)
                        if adapted:
                            eff_dna_a, eff_dna_b = adapted["DNA_A"], adapted["DNA_B"]
                            eff_voice_a = adapted.get("VOICE_A", eff_voice_a)
                            eff_voice_b = adapted.get("VOICE_B", eff_voice_b)
                            st.session_state["_pending_cast_sync"] = {
                                "dna_char_a": eff_dna_a, "dna_char_b": eff_dna_b,
                                "voice_char_a": eff_voice_a, "voice_char_b": eff_voice_b
                            }

            effective_char_lock = st.session_state.get("dna_single_char", "").strip()
            if not effective_char_lock and "Modo 2" not in audio_mode and auto_director_enabled and active_api_key:
                with st.spinner("🧬 Verificando trava visual de personagem / prato / produto..."):
                    auto_cast = generate_auto_cast_dna(video_title.strip(), script_for_prompts, style_choice, active_api_key)
                    st.session_state["auto_cast_dna"] = auto_cast
                    effective_char_lock = auto_cast

            if effective_char_lock and "Modo 2" not in audio_mode:
                st.info(f"🧬 **Trava Universal de Consistência Ativada em Todas as Cenas:** `{effective_char_lock}`")

            if auto_director_enabled and any(sc.get("needs_ai_visual") for sc in scenes):
                prog_dir = st.empty()
                scenes = enrich_scenes_with_ai_visuals(
                    scenes, video_title.strip(), style_choice, audio_mode, effective_char_lock, active_api_key, progress_placeholder=prog_dir
                )
            else:
                for sc in scenes:
                    if not sc.get("visual"):
                        sc["visual"] = "Cinematic 4K B-roll footage matching the narrated topic, blank storefronts, zero text, zero signs, zero presenters on screen"

            visual_anchor = custom_style if style_choice == "Personalizado (Definir abaixo)" else STYLE_PRESETS[style_choice]
            lang_en_name = LANGUAGES[selected_lang]["name_en"]
            ref_tag = "Match uploaded reference image(s). " if has_ref_image else ""
            is_broll_doc = ("Modo 2" not in audio_mode and "Realista" in style_choice)

            est_mins = round((len(scenes) * 8) / 60.0, 1)
            st.success(f"✅ {len(scenes)} Cenas em Linha Única prontas (~{est_mins} min) — Diretor Anti-Repetição v4.0 Ativo!")
            all_prompts_text = []

            for idx, sc in enumerate(scenes, 1):
                clean_spoken = fix_pronunciation(sc["spoken"].replace('"', "'").strip(), selected_lang)
                safe_vis = sanitize_visual_for_veo_safety(sc["visual"], is_narration_broll=is_broll_doc)

                if "Modo 2" in audio_mode:
                    is_a = (sc["speaker"] != "B")
                    active_char = "Character A" if is_a else "Character B"
                    silent_char = "Character B" if is_a else "Character A"
                    active_voice = (eff_voice_a if is_a else eff_voice_b) or "expressive native voice"
                    solo_focus = bool(re.search(r'\b(?:only|alone|solo|centered only on)\b', safe_vis, re.IGNORECASE))
                    if solo_focus:
                        solo_dna = eff_dna_a if is_a else eff_dna_b
                        cast_prefix = f"{active_char}: {solo_dna}. " if solo_dna else ""
                        lip_rule = f"ONLY {active_char} appears in frame and moves mouth with natural lip-sync."
                    else:
                        cast_prefix = (f"Character A: {eff_dna_a}. " if eff_dna_a else "") + (f"Character B: {eff_dna_b}. " if eff_dna_b else "")
                        lip_rule = f"ONLY {active_char} moves mouth with natural lip-sync while {silent_char} listens silently."
                    raw_p = (
                        f"{aspect_short}. {visual_anchor} {ref_tag}{cast_prefix}"
                        f"Scene action: {safe_vis}. {lip_rule} "
                        f"AUDIO RULE (MANDATORY AUDIBLE SPEECH IN {lang_en_name}, ZERO SILENT VIDEO, ZERO ENGLISH, zero music): "
                        f"{active_char} ({active_voice}) speaks clearly in native {lang_en_name}: \"{clean_spoken}\""
                    )
                elif is_silent_custom:
                    char_clause = f"Visual Consistency Lock (NEVER alter core colors, dish type, hair, or outfit): {effective_char_lock}. " if effective_char_lock else ""
                    raw_p = (
                        f"{aspect_short}. {visual_anchor} {ref_tag}{char_clause}"
                        f"Scene action: {safe_vis}. Nobody speaks to camera. "
                        f"AUDIO RULE: Silent ambient sound only, zero speech, zero narration, zero music."
                    )
                else:
                    char_clause = (
                        f"Visual Consistency Lock (NEVER alter core colors, recipe/dish type, hair, or outfit): {effective_char_lock}. "
                        if effective_char_lock else ""
                    )
                    broll_guard = "Pure cinema B-roll (NO TV presenter, blank storefronts with NO signs or lettering, NO ballot boxes, NO person talking to camera). "
                    voice_short = get_compact_voice_profile(voice_choice, custom_voice_timbre)
                    raw_p = (
                        f"{aspect_short}. {visual_anchor} {ref_tag}{char_clause}{broll_guard}"
                        f"Scene action: {safe_vis}. Nobody on screen speaks to camera (off-screen studio narration only). "
                        f"VOICE & LANGUAGE LOCK (MANDATORY AUDIBLE VOICEOVER IN {lang_en_name}, NEVER MUTE, ZERO EXTRA WORDS, ZERO ENGLISH, zero music): "
                        f"{voice_short} speaks ONLY this exact line in native {lang_en_name}: \"{clean_spoken}\""
                    )

                p_box = re.sub(r'\s+', ' ', re.sub(r'[\r\n]+', ' ', raw_p)).strip()
                all_prompts_text.append(f"=== CENA {idx:03d} ===\n{p_box}\n")
                exp_title = f'🎬 Cena {idx:03d} ({len(clean_spoken.split())} palavras) — "{clean_spoken[:65]}..."'
                with st.expander(exp_title, expanded=(idx <= 3)):
                    st.code(p_box, language="text")

            full_txt_joined = "\n".join(all_prompts_text)
            st.download_button("📥 Baixar Todos os Prompts (.TXT)", data=full_txt_joined, file_name="Prompts_Flow.txt", use_container_width=True)
            with st.expander("📋 Ou copie todos os prompts de uma vez para colar na Extensão VIP v2.0"):
                st.code(full_txt_joined, language="text")

    st.markdown("---")
    st.markdown("### 🏙️ Opção B — Puxar Imagens & Vídeos REAIS das Cidades (Wikimedia Commons + Pexels/Pixabay)")
    st.caption("Busca fotos reais da própria cidade falada na Wikimedia Commons (e Pexels/Pixabay se você colar as chaves), filtrando marcas/datas e aplicando movimento Ken Burns dinâmico.")
    if st.button("🏙️ BUSCAR IMAGENS/VÍDEOS REAIS DAS CIDADES E GERAR .ZIP PARA A ABA 2", key="btn_stock_broll_zip", use_container_width=True):
        cur_script = (script_for_prompts if 'script_for_prompts' in locals() and script_for_prompts.strip() else st.session_state.get("saved_script", "")).strip()
        if not cur_script:
            st.warning("Cole ou gere um roteiro na caixa acima primeiro.")
        else:
            st.session_state["saved_script"] = cur_script
            cur_scenes = extract_scenes_for_prompts(cur_script, selected_lang, preserve_1to1_blocks=lock_1to1_mode)
            cur_title = video_title.strip() if 'video_title' in locals() and video_title else ""
            with st.spinner("Buscando fotos e vídeos reais das cidades e gerando clipes dinâmicos..."):
                z_bytes, n_ok, n_city = render_stock_broll_zip(
                    cur_scenes, cur_title, active_api_key, pexels_key, pixabay_key, is_vertical, get_ffmpeg()
                )
                st.session_state["stock_broll_zip_bytes"] = z_bytes
                st.session_state["stock_broll_summary"] = f"✅ {n_ok} clipes dinâmicos prontos no .ZIP ({n_city} cenas com mídias reais diretas da cidade na Wikimedia Commons)!"

    if st.session_state.get("stock_broll_zip_bytes"):
        st.success(st.session_state.get("stock_broll_summary", ""))
        st.download_button(
            "💾 BAIXAR .ZIP COM IMAGENS REAIS DAS CIDADES (.ZIP)",
            data=st.session_state["stock_broll_zip_bytes"],
            file_name="Cidades_Reais_Montagem.zip",
            mime="application/zip",
            key="dl_stock_broll_zip",
            use_container_width=True
        )

with tab2:
    st.subheader(f"Montagem Local FFmpeg.wasm v4.0 ({'9:16 Vertical' if is_vertical else '16:9 Horizontal'})")
    is_1to1_active = bool(st.session_state.get("custom_audio_1to1_lock", False))
    render_ffmpeg_wasm_assembler(st.session_state.get("saved_script", ""), selected_lang, active_api_key, is_vertical, preserve_1to1=is_1to1_active)

with tab3:
    st.subheader("🚀 Kit Completo de Publicação Viral (Títulos, Descrição SEO, Tags & Capa)")
    seo_topic = st.text_input("Tema ou Título Base do Projeto:", value=video_title if 'video_title' in locals() else "")
    seo_script_ref = st.text_area("Roteiro de Referência:", value=st.session_state.get("saved_script", ""), height=180)

    if st.button("✨ GERAR TÍTULOS VIRAIS, DESCRIÇÃO COM CAPÍTULOS, TAGS E PROMPT DE CAPA", type="primary", use_container_width=True):
        if not seo_topic.strip() and not seo_script_ref.strip():
            st.warning("Gere um roteiro na Aba 1 ou digite o tema acima primeiro.")
        else:
            with st.spinner("Criando estratégia de alto CTR, SEO e prompt da capa..."):
                combined_dna = (
                    f"Char A: {st.session_state.get('dna_char_a', '')} | Char B: {st.session_state.get('dna_char_b', '')}"
                    if "Modo 2" in audio_mode else (st.session_state.get("dna_single_char", "") or st.session_state.get("auto_cast_dna", "Cinematic B-roll"))
                )
                kit_txt, err_seo = generate_seo_and_thumbnail_kit(
                    seo_topic, seo_script_ref, selected_lang, aspect_ratio, style_choice, combined_dna, active_api_key
                )
                if err_seo:
                    st.error(err_seo)
                else:
                    st.session_state["seo_kit_output"] = kit_txt
                    st.success("✅ Kit de publicação gerado com sucesso!")

    if st.session_state.get("seo_kit_output"):
        st.markdown("---")
        st.markdown(st.session_state["seo_kit_output"])
        st.download_button(
            "📥 Baixar Kit Completo de Publicação (.TXT)",
            data=st.session_state["seo_kit_output"],
            file_name="Kit_Publicacao_SEO_Thumbnail.txt",
            use_container_width=True
        )
# FIM DO ARQUIVO SAAS ULTIMATE v4.0 COMPLETO
