import io
import re
import time
import requests
import streamlit as st
from gtts import gTTS
from google import genai
from google.genai import types
from google.genai.errors import ServerError

# 1. Page Configuration
st.set_page_config(page_title="AI Voice Assistant", page_icon="🎙️", layout="centered")

# Custom CSS to make the bottom bar sleek and compact
st.markdown("""
    <style>
    /* Hide default Streamlit header/footer clutter */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* Compact audio recorder button when placed in bottom container */
    [data-testid="stBottom"] [data-testid="stAudioInput"] {
        margin-bottom: 0px;
    }
    [data-testid="stBottom"] [data-testid="stAudioInput"] label {
        display: none;
    }
    </style>
""", unsafe_allow_html=True)

# 2. Live Weather Tool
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

# 3. Voice Helper Functions
@st.cache_resource
def get_client():
    return genai.Client()

def transcribe_audio(audio_bytes: bytes) -> str:
    client = get_client()
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            (
                "Transcribe this audio accurately. The speaker may use English, Hindi, or Hinglish. "
                "Write Hindi in Devanagari or natural Hinglish as spoken, and output ONLY the spoken words."
            ),
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
        ],
    )
    return (response.text or "").strip()

def text_to_speech(text: str) -> io.BytesIO:
    clean_text = re.sub(r"[*_#`~]", "", text)
    tts = gTTS(text=clean_text, lang="hi", slow=False)
    audio_fp = io.BytesIO()
    tts.write_to_fp(audio_fp)
    audio_fp.seek(0)
    return audio_fp

# 4. Session State Initialization
if "chat" not in st.session_state:
    client = get_client()
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=(
                "You are a helpful, friendly voice assistant fluent in English, Hindi, and Hinglish. "
                "Always reply in the exact same language or Hinglish mix the user uses. "
                "Keep your responses conversational, concise (2 to 3 short sentences), and avoid markdown formatting "
                "or bullet points so they sound natural when read aloud. "
                "Use your weather tool whenever asked about current weather."
            ),
            tools=[get_weather],
        ),
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

if "last_audio_id" not in st.session_state:
    st.session_state.last_audio_id = None

# 5. Clean Sidebar Controls
with st.sidebar:
    st.header("⚙️ Settings")
    voice_enabled = st.toggle("🔊 Auto-play Voice Reply", value=True)
    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.last_audio_id = None
        st.rerun()

# 6. Welcome Header & Quick Prompts (Shown when chat is empty)
if not st.session_state.messages:
    st.markdown("<h2 style='text-align: center; margin-top: 2rem;'>🎙️ AI Voice Assistant</h2>", unsafe_allow_html=True)
    st.markdown(
        "<p style='text-align: center; color: gray;'>Speak or type in English, Hindi, or Hinglish</p>",
        unsafe_allow_html=True
    )
    
    col1, col2, col3 = st.columns(3)
    quick_prompt = None
    with col1:
        if st.button("🌤️ Bhopal Weather", use_container_width=True):
            quick_prompt = "Bhopal ka weather kaisa hai?"
    with col2:
        if st.button("🇮🇳 Hindi mein baat karo", use_container_width=True):
            quick_prompt = "Namaste! Tum kya kya kar sakte ho?"
    with col3:
        if st.button("💡 Tell a fun fact", use_container_width=True):
            quick_prompt = "Tell me an interesting science fact."
else:
    quick_prompt = None

# 7. Display Chat History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 8. Pinned Bottom Bar (Text Box + Mic Side-by-Side)
with st._bottom:
    input_col, mic_col = st.columns([0.78, 0.22], vertical_alignment="center")
    with input_col:
        text_prompt = st.chat_input("Message AI...")
    with mic_col:
        audio_value = st.audio_input("Mic", label_visibility="collapsed")

# 9. Determine Active Prompt
prompt = None
if quick_prompt:
    prompt = quick_prompt
elif audio_value is not None and audio_value.file_id != st.session_state.last_audio_id:
    st.session_state.last_audio_id = audio_value.file_id
    with st.spinner("Listening..."):
        prompt = transcribe_audio(audio_value.read())
elif text_prompt:
    prompt = text_prompt

# 10. Generate Reply & Voice Output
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

        if voice_enabled:
            with st.spinner("Speaking..."):
                audio_fp = text_to_speech(reply)
                st.audio(audio_fp, format="audio/mp3", autoplay=True)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    if quick_prompt:
        st.rerun()
