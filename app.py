import io
import re
import time
import base64
import asyncio
import requests
import edge_tts
from gtts import gTTS
import streamlit as st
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

# 3. Voice Output Helper Functions
@st.cache_resource
def get_client():
    return genai.Client()

def get_voice_settings(text: str) -> tuple[str, str, str]:
    """
    Routes voice based on the written response language:
    - Hindi (Devanagari or Hinglish) -> Fluent native Hindi male voice (hi-IN-AaravNeural)
    - Pure English -> Neutral male voice (en-US-AndrewMultilingualNeural) at -10% speed
    """
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", text))
    
    hinglish_markers = {
        "hai", "hain", "hoon", "kya", "kaise", "kaisa", "kaisi", "aap", "tum",
        "main", "mein", "aur", "nahi", "nahin", "ji", "namaste", "bata",
        "sakta", "kar", "ke", "ki", "ka", "ko", "se", "abhi", "bahut", "theek",
        "bataiye", "madad", "mausam", "zaroor", "baat", "karo"
    }
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    is_hindi = has_devanagari or bool(words & hinglish_markers)

    if is_hindi:
        return ("hi-IN-AaravNeural", "+10%", "hi")
    else:
        return ("en-US-AndrewMultilingualNeural", "-10%", "en")

async def _generate_edge_speech(text: str, voice: str, rate: str) -> bytes:
    communicate = edge_tts.Communicate(
        text,
        voice=voice,
        rate=rate,
        max_retries=2,
        retry_delay=1.0,
    )
    audio_bytes = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes += chunk["data"]
    return audio_bytes

def speak_silently(text: str):
    """Generates fluent male voice speech matching the exact reply language."""
    clean_text = re.sub(r"[*_#`~]", "", text).strip()
    if not clean_text:
        return

    voice_name, speech_rate, fallback_lang = get_voice_settings(clean_text)

    audio_bytes = b""
    try:
        audio_bytes = asyncio.run(_generate_edge_speech(clean_text, voice_name, speech_rate))
    except Exception:
        audio_bytes = b""

    # Retry with MadhurNeural if AaravNeural is temporarily unavailable
    if not audio_bytes and voice_name == "hi-IN-AaravNeural":
        try:
            audio_bytes = asyncio.run(_generate_edge_speech(clean_text, "hi-IN-MadhurNeural", speech_rate))
        except Exception:
            audio_bytes = b""

    # Final fallback to gTTS if Edge TTS connection drops
    if not audio_bytes:
        try:
            tts = gTTS(text=clean_text, lang=fallback_lang, slow=False)
            fp = io.BytesIO()
            tts.write_to_fp(fp)
            audio_bytes = fp.getvalue()
        except Exception:
            return

    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    audio_html = f"""
        <audio autoplay="true" style="display:none;">
            <source src="data:audio/mp3;base64,{b64_audio}" type="audio/mp3">
        </audio>
    """
    st.markdown(audio_html, unsafe_allow_html=True)

# 4. Session State Initialization
if "chat" not in st.session_state:
    client = get_client()
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=(
                "You are a helpful, friendly male AI Chatbot. Follow these strict language rules:\n"
                "1. If the user writes in English, reply ONLY in clear, natural English.\n"
                "2. If the user writes in Hindi (either in Devanagari script or Romanized Hindi/Hinglish), "
                "reply strictly in natural Hindi using Devanagari script (हिंदी में) and male grammatical forms "
                "(such as 'कर सकता हूँ', 'बता सकता हूँ').\n"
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

# 5. Sidebar Controls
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
            quick_prompt = "नमस्ते! तुम मेरी क्या मदद कर सकते हो?"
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

# 9. Generate Reply & Invisible Voice Output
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
        speak_silently(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    if quick_prompt:
        st.rerun()
