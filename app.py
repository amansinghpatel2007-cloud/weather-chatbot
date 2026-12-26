import re
import json
import time
import requests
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

# 3. Cross-Platform Dual-Voice Output (Desktop + Android/iOS Mobile)
@st.cache_resource
def get_client():
    return genai.Client()

def speak_response(text: str):
    """Uses a male voice for English and a female voice for Hindi on both desktop and mobile."""
    clean_text = re.sub(r"[*_#`~]", "", text).strip()
    if not clean_text:
        return

    is_hindi = bool(re.search(r"[\u0900-\u097F]", clean_text))
    target_lang = "hi-IN" if is_hindi else "en-US"
    rate = 1.0 if is_hindi else 0.92

    safe_text = json.dumps(clean_text)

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

            let chosen = null;

            if ("{target_lang}" === "en-US") {{
                // Desktop + Android/iOS male voice identifiers
                const preferredEnMale = [
                    "google uk english male",
                    "brian",
                    "guy",
                    "andrew",
                    "daniel",
                    "aaron",
                    "rishi",
                    "mark",
                    "david",
                    "male",
                    "-iom-",   // Android Google TTS English male voice code
                    "-iol-"    // Android Google TTS English male voice code
                ];
                for (const key of preferredEnMale) {{
                    chosen = voices.find(v =>
                        v.lang.toLowerCase().startsWith("en") &&
                        (v.name.toLowerCase().includes(key) || (v.voiceURI && v.voiceURI.toLowerCase().includes(key)))
                    );
                    if (chosen) break;
                }}

                if (chosen) {{
                    utterance.voice = chosen;
                    utterance.pitch = 0.95;
                }} else {{
                    // Mobile fallback if phone OS hides voice gender names: lower pitch to male register
                    const enVoice = voices.find(v => v.lang.toLowerCase().startsWith("en"));
                    if (enVoice) utterance.voice = enVoice;
                    utterance.pitch = 0.78;
                }}
            }} else {{
                // Female voice for Hindi (Desktop + Android/iOS)
                const preferredHiFemale = [
                    "google हिन्दी",
                    "swara",
                    "kalpana",
                    "heera",
                    "lekha",
                    "female",
                    "-hie-",   // Android Google TTS Hindi female voice code
                    "-hid-"    // Android Google TTS Hindi female voice code
                ];
                for (const key of preferredHiFemale) {{
                    chosen = voices.find(v =>
                        v.lang.toLowerCase().startsWith("hi") &&
                        (v.name.toLowerCase().includes(key) || (v.voiceURI && v.voiceURI.toLowerCase().includes(key)))
                    );
                    if (chosen) break;
                }}
                if (!chosen) {{
                    chosen = voices.find(v => v.lang.toLowerCase().startsWith("hi"));
                }}
                if (chosen) {{
                    utterance.voice = chosen;
                }}
                utterance.pitch = 1.0;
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

# 9. Generate Reply & Cross-Platform Dual-Voice Output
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
