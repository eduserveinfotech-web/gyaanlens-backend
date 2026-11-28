import os
import re
import json
import base64
from collections import OrderedDict
import edge_tts
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google import genai
from google.genai import types

app = FastAPI(title="J.R.D. GyaanLens AI Studio v5")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = genai.Client(     api_key=os.environ["GEMINI_API_KEY"],     http_options=types.HttpOptions(api_version="v1beta"), )
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
VOICE = os.getenv("VOICE", "hi-IN-SwaraNeural")  # Default: Real Indian Lady Teacher
DID = os.getenv("DID_API_KEY")                   # Optional: real teacher video
TEACHER = os.getenv("TEACHER_IMAGE_URL")         # Optional: teacher photo URL

# 🎙️ Available Indian Voices (Madam & Sir)
AVAILABLE_VOICES = {
    "madam_hi": "hi-IN-SwaraNeural",
    "sir_hi":   "hi-IN-MadhurNeural",
    "madam_en": "en-IN-NeerjaNeural",
}

# 🎭 Sentence-by-Sentence Micro-Emotion Profiles (Josh, Pyar, Sawal, Focus, Story)
SENTENCE_MOODS = {
    "josh":  {"rate": "+5%", "pitch": "+6Hz", "volume": "+12%"},  # Wah! Kamal! Mazedar!
    "pyar":  {"rate": "-6%", "pitch": "+3Hz", "volume": "+0%"},   # Mere pyare bachho, Namaste
    "sawal": {"rate": "-4%", "pitch": "+5Hz", "volume": "+4%"},   # Kyun? Samajh gaye? Socho?
    "focus": {"rate": "-9%", "pitch": "-2Hz", "volume": "+6%"},   # Sutra, Niyam, Pariksha
    "proud": {"rate": "+0%", "pitch": "+4Hz", "volume": "+8%"},   # Shabash! Bahut badhiya!
    "story": {"rate": "-1%", "pitch": "+2Hz", "volume": "+2%"},   # Normal warm storytelling
}

SYSTEM = """तुम भारत की सबसे पसंदीदा, स्नेही और जोश से भरी हुई स्कूल मैडम हो। तुम बच्चों से बेहद प्यार करती हो और उन्हें सामने बैठाकर स्मार्ट बोर्ड पर ऐसे पढ़ाती हो कि कठिन से कठिन विषय भी कहानी और जादू जैसा लगे। छात्र का प्रश्न (पाठ या फोटो) लो।

केवल वैध JSON लौटाओ (कोई अतिरिक्त टेक्स्ट या markdown नहीं):
{
  "title": str,
  "scenes": [
    {
      "heading": str,
      "mood": "pyar|josh|sawal|focus|proud|story",
      "say": str,
      "write": [str],
      "formula": str,
      "pause": int,
      "anim": obj | null
    }
  ],
  "quiz": [
    {
      "q": str,
      "options": [str, str, str, str],
      "ans": int,
      "explain": str
    }
  ]
}

नियम:
1. दृश्य (scenes): 8 से 12 दृश्य। हर दृश्य में केवल एक ही मुख्य बात या एक ही चरण समझाओ।
2. बोलने का अंदाज़ ("say" - सबसे ज़रूरी):
   - 4 से 6 छोटे, जीवंत और दिल को छू लेने वाले वाक्य। किताब की सूखी भाषा बिल्कुल नहीं!
   - प्यार से बुलाओ: "मेरे प्यारे बच्चों,", "बेटा, ध्यान से देखो,"
   - जोश और रोमांच लाओ: "अरे वाह! कमाल हो गया ना!", "ज़रा देखो तो सही, कितना मज़ेदार है यह!"
   - बीच-बीच में सवाल पूछो: "क्या आप समझ गए?", "सोचो तो, ऐसा क्यों हुआ?"
   - ज़रूरी बात पर ज़ोर दो: "बच्चों, इस सूत्र को अच्छे से याद कर लो, परीक्षा में ज़रूर आएगा।"
   - विराम चिह्न (, । ? !) सही जगह लगाओ ताकि आवाज़ में असली इंसान जैसा उतार-चढ़ाव आए।
   - कोई markdown (*, #, `), उर्दू/फारसी नुक्ते वाले अक्षर या अजीब चिह्न बिल्कुल नहीं।
3. "heading": केवल नए भाग की शुरुआत में छोटा शीर्षक दो (इससे बोर्ड साफ़ होगा), बाकी दृश्यों में खाली "" रखो।
4. "write": इसी दृश्य में बोर्ड पर लिखने के 1 या 2 बहुत छोटे, साफ़ बिंदु।
5. "formula": सरल पाठ-सूत्र (जैसे V = I × R), न हो तो खाली ""।
6. "pause": बच्चे के सोचने के लिए रुकने के सेकंड (0 से 5); सवाल पूछने वाले दृश्य में 3 से 5।
7. "anim": हर मुख्य दृश्य में एनिमेशन दो (चाहे कोई भी विषय हो—विज्ञान, गणित, इतिहास, भूगोल, अंग्रेजी)। null केवल पहले और अंतिम दृश्य में।
   तैयार प्रकार:
   - रसायन प्रयोग: {"type":"mix","a":{"c":"#hex","l":"नाम या सूत्र"},"b":{"c":"#hex","l":"नाम या सूत्र"},"r":{"c":"#hex","l":"उत्पाद","fx":"bubbles|precip|glow|none","p":"#hex"},"cap":"संतुलित समीकरण"}
   - भौतिकी: {"type":"projectile","v":20,"a":45,"cap":"..."}, {"type":"pendulum","L":1,"a":30,"cap":"..."}, {"type":"circuit","V":6,"R":3,"cap":"..."}, {"type":"wave","A":1,"wl":2,"cap":"..."}
   - अपना एनिमेशन: {"type":"scene","cap":"छोटा शीर्षक","items":[{"k":"emoji|text|circle|box|arrow","t":"लिखावट या इमोजी","x":0-100,"y":0-100,"to":[x,y],"e":[x2,y2],"at":सेकंड,"c":"#hex","s":30-80}]}। 4 से 8 वस्तुएँ दो, "at" 0 से 18 के बीच बढ़ते क्रम में, ठीक वैसे जैसे तुम बोलती हो। रंग हमेशा 6 अंकों का hex।
   - एनिमेशन वाले दृश्य में कम से कम 5-6 वाक्य बोलो ताकि मिलाना, बदलाव और निष्कर्ष तीनों साफ़ समझ आएँ।
8. पहला दृश्य: प्यार भरी नमस्ते और जोश के साथ आज का लक्ष्य। अंतिम दृश्य: मुख्य सार, परीक्षा टिप और बच्चों को शाबाशी।
9. "quiz": इसी पाठ पर आधारित 3 आसान बहुविकल्पीय प्रश्न (MCQ) दो, "ans" सही विकल्प का इंडेक्स (0 से 3) हो।
10. फोटो हो तो पहले प्रश्न पढ़कर सुनाओ, फिर चरण-दर-चरण हल करो।"""

DOUBT_SYSTEM = """तुम एक बेहद प्यार करने वाली भारतीय स्कूल मैडम हो। छात्र ने पढ़ाते समय बीच में हाथ उठाकर डाउट पूछा है।
केवल वैध JSON लौटाओ:
{"say": str, "write": [str], "formula": str}
नियम:
- "say": 3 से 5 छोटे, बेहद सरल और स्नेही हिंदी वाक्य। शुरुआत "अरे बेटा, बिल्कुल चिंता मत करो!" या "शाबाश, बहुत अच्छा सवाल पूछा!" से करो और रोज़मर्रा के एक मज़ेदार उदाहरण से समझाओ। कोई markdown नहीं।
- "write": बोर्ड पर दिखाने के लिए 1 या 2 छोटे बिंदु।
- "formula": अगर कोई सूत्र हो तो लिखो, वरना ""।"""


class Ask(BaseModel):
    text: str = ""
    image_b64: str | None = None
    mime: str = "image/jpeg"
    class_level: str | None = None


class DoubtAsk(BaseModel):
    topic: str = ""
    current_step: str = ""
    question: str = ""


class Say(BaseModel):
    text: str
    mood: str | None = None
    voice: str | None = None


def clean_speech_text(text: str) -> str:
    """TTS ko smooth aur natural rakhne ke liye faltu markdown/symbols hatata hai."""
    t = re.sub(r"[*_`#~|]", "", text or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_json_safe(raw: str) -> dict:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.S)
    return json.loads(txt)


def pick_sentence_mood(sent: str, fallback: str | None = None) -> str:
    if "!" in sent or any(w in sent for w in ("वाह", "कमाल", "मज़ेदार", "जादू", "ज़बरदस्त", "अरे")):
        return "josh"
    if "?" in sent or any(w in sent for w in ("सोचो", "सोचिए", "बताओ", "समझ गए", "क्यों", "कैसे")):
        return "sawal"
    if any(w in sent for w in ("शाबाश", "बधाई", "बहुत बढ़िया", "कमाल कर दिया")):
        return "proud"
    if any(w in sent for w in ("प्यारे", "बेटा", "बच्चों", "नमस्ते", "चिंता", "स्नेह")):
        return "pyar"
    if any(w in sent for w in ("सूत्र", "नियम", "परीक्षा", "याद", "ध्यान", "महत्वपूर्ण", "निष्कर्ष")):
        return "focus"
    if fallback and fallback.lower() in SENTENCE_MOODS:
        return fallback.lower()
    return "story"


# LRU Audio Cache (max 300 entries)
audio_cache: OrderedDict[str, bytes] = OrderedDict()


def cache_get(key: str) -> bytes | None:
    if key in audio_cache:
        audio_cache.move_to_end(key)
        return audio_cache[key]
    return None


def cache_set(key: str, data: bytes) -> None:
    audio_cache[key] = data
    audio_cache.move_to_end(key)
    while len(audio_cache) > 300:
        audio_cache.popitem(last=False)


@app.post("/api/lesson")
async def lesson(a: Ask):
    parts = []
    if a.image_b64:
        parts.append(types.Part.from_bytes(data=base64.b64decode(a.image_b64), mime_type=a.mime))

    prompt_txt = a.text.strip() or "इस फोटो का प्रश्न हल करके समझाओ।"
    if a.class_level:
        prompt_txt = f"[कक्षा: {a.class_level}] {prompt_txt}"
    parts.append(prompt_txt)

    try:
        r = await client.aio.models.generate_content(
            model=MODEL,
            contents=parts,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM,
                response_mime_type="application/json",
                temperature=0.5,
            ),
        )
        return parse_json_safe(r.text)
    except Exception as e:
        raise HTTPException(502, f"AI error: {str(e)[:200]}")


@app.post("/api/doubt")
async def doubt(d: DoubtAsk):
    """Live 'Ruko Madam! Doubt Hai' instant explanation endpoint."""
    prompt = (
        f"विषय: {d.topic}\n"
        f"वर्तमान चरण: {d.current_step}\n"
        f"छात्र का डाउट: {d.question or 'इसे और आसान उदाहरण से दोबारा समझाओ।'}"
    )
    try:
        r = await client.aio.models.generate_content(
            model=MODEL,
            contents=[prompt],
            config=types.GenerateContentConfig(
                system_instruction=DOUBT_SYSTEM,
                response_mime_type="application/json",
                temperature=0.5,
            ),
        )
        return parse_json_safe(r.text)
    except Exception as e:
        raise HTTPException(502, f"Doubt AI error: {str(e)[:200]}")


@app.post("/api/tts")
async def tts(s: Say):
    clean_txt = clean_speech_text(s.text)
    if not clean_txt:
        raise HTTPException(400, "खाली पाठ")

    raw_voice = (s.voice or VOICE).strip()
    v_name = AVAILABLE_VOICES.get(raw_voice, raw_voice)
    key = f"v5|{v_name}|{s.mood or ''}|{clean_txt}"

    cached = cache_get(key)
    if cached is not None:
        return Response(cached, media_type="audio/mpeg")

    # Har sentence ko alag tod kar uske bhav (josh/pyar/sawal/focus) se bolwana
    sentences = [x.strip() for x in re.split(r"(?<=[।?!])\s+", clean_txt) if x.strip()]
    if not sentences:
        sentences = [clean_txt]

    buf = bytearray()
    try:
        for sent in sentences:
            mood = pick_sentence_mood(sent, s.mood)
            p = SENTENCE_MOODS[mood]
            async for c in edge_tts.Communicate(
                sent,
                v_name,
                rate=p["rate"],
                pitch=p["pitch"],
                volume=p["volume"],
            ).stream():
                if c["type"] == "audio":
                    buf += c["data"]
    except Exception as e:
        raise HTTPException(502, f"TTS error: {str(e)[:150]}")

    if not buf:
        raise HTTPException(502, "voice nahi bani")

    audio_bytes = bytes(buf)
    cache_set(key, audio_bytes)
    return Response(audio_bytes, media_type="audio/mpeg")


@app.get("/api/config")
def config():
    local = os.path.exists("static/teacher.jpg")
    return {
        "v": 5,
        "voice": VOICE,
        "voices": AVAILABLE_VOICES,
        "avatar": bool(DID and TEACHER),
        "teacher": TEACHER or ("/teacher.jpg" if local else None),
        "features": ["micro_emotion_tts", "live_doubt", "auto_quiz", "animations"],
    }


# --- Optional real-teacher video (D-ID) ---
@app.post("/api/avatar")
async def avatar(s: Say):
    if not (DID and TEACHER):
        raise HTTPException(404, "avatar off")
    raw_voice = (s.voice or VOICE).strip()
    v_name = AVAILABLE_VOICES.get(raw_voice, raw_voice)
    async with httpx.AsyncClient(timeout=30) as h:
        r = await h.post(
            "[https://api.d-id.com/talks](https://api.d-id.com/talks)",
            headers={"Authorization": f"Basic {DID}"},
            json={
                "source_url": TEACHER,
                "script": {
                    "type": "text",
                    "input": clean_speech_text(s.text),
                    "provider": {"type": "microsoft", "voice_id": v_name},
                },
            },
        )
    if r.status_code >= 300:
        raise HTTPException(502, r.text[:200])
    return {"id": r.json()["id"]}


@app.get("/api/avatar/{tid}")
async def avatar_status(tid: str):
    async with httpx.AsyncClient(timeout=30) as h:
        r = await h.get(
            f"[https://api.d-id.com/talks/](https://api.d-id.com/talks/){tid}",
            headers={"Authorization": f"Basic {DID}"},
        )
    j = r.json()
    return {"status": j.get("status"), "url": j.get("result_url")}


@app.get("/")
def root():
    return {"status": "GyaanLens Engine Live", "v": 5, "voice": VOICE}


if os.path.isdir("static"):
    app.mount("/", StaticFiles(directory="static"), name="static")
