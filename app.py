import re
import json
import time
import base64
import asyncio
import requests
import edge_tts
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from google.genai.errors import ServerError

# 1. Page Configuration
st.set_page_config(page_title="AI Chatbot", page_icon="🤖", layout="centered")

# Hide default Streamlit menu/footer clutter
st.markdown("""
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)

# 2. Live Weather Tool (Full Working Open-Meteo Endpoints)
def get_weather(city: str) -> str:
    """Gets the current real-time weather for a given city."""
    try:
        geo_url = f"https://open-meteo.com{city}&count=1&language=en&format=json"
        geo_res = requests.get(geo_url, timeout=5).json()

        if not geo_res.get("results"):
            return f"Could not find location data for {city}."

        lat = geo_res["results"][0]["latitude"]
        lon = geo_res["results"][0]["longitude"]

        weather_url = (
            f"https://open-meteo.com{lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
        )
        weather_res = requests.get(weather_url, timeout=5).json()

        current = weather_res["current"]
        return (
            f"Live weather in {city}: {current['temperature_2m']}°C, "
            f"{current['relative_humidity_2m']}% humidity, "
            f"wind speed {current['wind_speed_10m']} km/h."
        )
    except Exception as e:
        return f"Error fetching weather: {e}"

# 3. Hybrid Voice Output (True Male MP3 for English + Browser Female Voice for Hindi)
@st.cache_resource
def get_client():
    return genai.Client()

async def _generate_en_male_audio(text: str) -> bytes:
    # Try GuyNeural first, then AndrewMultilingualNeural
    for voice_id in ["en-US-GuyNeural", "en-US-AndrewMultilingualNeural"]:
        try:
            communicate = edge_tts.Communicate(
                text,
                voice=voice_id,
                rate="-10%",
                max_retries=2,
                retry_delay=0.5,
            )
            audio_bytes = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_bytes += chunk["data"]
            if audio_bytes:
                return audio_bytes
        except Exception:
            continue
    return b""

def speak_browser_voice(text: str, is_hindi: bool):
    """Plays browser voice (female for Hindi, or male fallback for English)."""
    safe_text = json.dumps(text)
    target_lang = "hi-IN" if is_hindi else "en-US"
    rate = 1.0 if is_hindi else 0.90

    js_code = f"""
    <script>
    (function() {{
        const synth = window.parent.speechSynthesis || window.speechSynthesis;
        if (!synth) return;
        synth.cancel();

        function speakNow() {{
            const voices = synth.getVoices();
            const utterance = new SpeechSynthesisUtterance({safe_text});
            utterance.lang = "{target_lang}";
            utterance.rate = {rate};

            if ("{target_lang}" === "hi-IN") {{
                const hiFemale = voices.find(v =>
                    v.lang.toLowerCase().startsWith("hi") &&
                    (v.name.toLowerCase().includes("female") ||
                     v.name.toLowerCase().includes("swara") ||
                     v.name.toLowerCase().includes("google"))
                ) || voices.find(v => v.lang.toLowerCase().startsWith("hi"));
                if (hiFemale) utterance.voice = hiFemale;
                utterance.pitch = 1.0;
            }} else {{
                const enMale = voices.find(v =>
                    v.lang.toLowerCase().startsWith("en") &&
                    (v.name.toLowerCase().includes("male") ||
                     v.name.toLowerCase().includes("david") ||
                     v.name.toLowerCase().includes("mark") ||
                     v.name.toLowerCase().includes("daniel"))
                );
                if (enMale) utterance.voice = enMale;
                utterance.pitch = 0.75;
            }}
            synth.speak(utterance);
        }}

        if (synth.getVoices().length === 0) {{
            synth.onvoiceschanged = speakNow;
        }} else {{
            speakNow();
        }}
    }})();
    </script>
    """
    components.html(js_code, height=0, width=0)

def speak_response(text: str):
    """Uses true neural male voice for English (works on all mobile phones) and female voice for Hindi."""
    clean_text = re.sub(r"[*_#`~]", "", text).strip()
    if not clean_text:
        return

    is_hindi = bool(re.search(r"[\u0900-\u097F]", clean_text))

    if is_hindi:
        # Hindi -> Always female voice via browser
        speak_browser_voice(clean_text, is_hindi=True)
    else:
        # English -> Generate real neural male MP3 so mobile phones always play a male voice
        audio_bytes = asyncio.run(_generate_en_male_audio(clean_text))
        if audio_bytes:
            b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
            audio_html = f"""
                <audio autoplay="true" playsinline="true" style="display:none;">
                    <source src="data:audio/mp3;base64,{b64_audio}" type="audio/mp3">
                </audio>
            """
            st.markdown(audio_html, unsafe_allow_html=True)
        else:
            speak_browser_voice(clean_text, is_hindi=False)

# 4. Session State Initialization
if "chat" not in st.session_state:
    client = get_client()
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=(
                "You are a helpful, friendly AI Chatbot. Follow these strict language rules:\n"
                "1. If the user writes in English, reply ONLY in clear, natural English.\n"
                "2. If the user writes in Hindi (either in Devanagari script or Romanized Hindi/Hinglish), "
                "reply strictly in natural Hindi using Devanagari script (हिंदी में) and female grammatical forms "
                "(such as 'कर सकती हूँ', 'बता सकती हूँ').\n"
                "3. Keep responses conversational, concise (2 to 3 short sentences), and avoid markdown formatting "
                "or bullet points so they sound natural when read aloud.\n"
                "4. Use your weather tool whenever asked about current weather, and translate the weather details "
                "into the user's chosen language."
            ),
            tools=[get_weather],
        ),
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

# 5. Clean Sidebar Controls
with st.sidebar:
    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# 6. Welcome Header & Quick Prompts
if not st.session_state.messages:
    st.markdown("<h2 style='text-align: center; margin-top: 2rem;'>🤖 AI Chatbot</h2>", unsafe_allow_html=True)
    st.markdown(
        "<p style='text-align: center; color: gray;'>Ask in English or Hindi</p>",
        unsafe_allow_html=True
    )
    
    col1, col2, col3 = st.columns(3)
    quick_prompt = None
    with col1:
        if st.button("🌤️ Bhopal Weather", use_container_width=True):
            quick_prompt = "भोपाल का मौसम कैसा है?"
    with col2:
        if st.button("🇮🇳 हिंदी में बात करें", use_container_width=True):
            quick_prompt = "नमस्ते! तुम मेरी क्या मदद कर सकती हो?"
    with col3:
        if st.button("💡 Tell a fun fact", use_container_width=True):
            quick_prompt = "Tell me an interesting science fact."
else:
    quick_prompt = None

# 7. Display Chat History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 8. Full-Width Chat Input Bar
text_prompt = st.chat_input("Message AI Chatbot...")
prompt = quick_prompt or text_prompt

# 9. Generate Reply & Hybrid Voice Output
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        for attempt in range(3):
            try:
                response = st.session_state.chat.send_message(prompt)
                break
            except ServerError:
                if attempt < 2:
                    time.sleep(2)
                else:
                    st.warning("AI servers are busy right now. Please try again in a few seconds.")
                    st.stop()

        reply = response.text or "Sorry, I couldn't generate a response. Please try again."
        st.markdown(reply)
        speak_response(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    if quick_prompt:
        st.rerun()
