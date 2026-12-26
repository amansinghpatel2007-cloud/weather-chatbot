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

# 3. Upgraded Natural Male Voice Function
@st.cache_resource
def get_client():
    return genai.Client()

def speak_male_only(text: str):
    """Prioritizes modern Natural AI male voices (Andrew/Guy/Brian & Madhur) over David."""
    clean_text = re.sub(r"[*_#`~]", "", text).strip()
    if not clean_text:
        return

    is_hindi = bool(re.search(r"[\u0900-\u097F]", clean_text))
    target_lang = "hi-IN" if is_hindi else "en-US"
    rate = 1.0 if is_hindi else 0.92  # Slightly slower for English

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
            utterance.pitch = 1.0;

            let chosen = null;

            if ("{target_lang}" === "en-US") {{
                // Priority order: Modern Natural Neural male voices first, David only as last resort
                const preferredEn = [
                    "andrew online",
                    "guy online",
                    "brian online",
                    "christopher online",
                    "eric online",
                    "google uk english male",
                    "mark",
                    "david"
                ];
                for (const name of preferredEn) {{
                    chosen = voices.find(v => v.name.toLowerCase().includes(name));
                    if (chosen) break;
                }}
            }} else {{
                // Priority order: Modern Natural Hindi male voice first, Hemant/Ravi as backup
                const preferredHi = [
                    "madhur online",
                    "madhur",
                    "hemant",
                    "ravi"
                ];
                for (const name of preferredHi) {{
                    chosen = voices.find(v =>
                        v.lang.toLowerCase().startsWith("hi") &&
                        v.name.toLowerCase().includes(name)
                    );
                    if (chosen) break;
                }}
            }}

            if (chosen) {{
                utterance.voice = chosen;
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

# 5. Sidebar Controls + Male Voice Audition Tester
with st.sidebar:
    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.subheader("🎙️ Audition Male Voices")
    st.caption("Click any voice below to hear a sample:")

    components.html("""
    <div id="voice-list" style="font-family: sans-serif; color: #fafafa; font-size: 13px;">
        Loading browser voices...
    </div>
    <script>
    (function() {
        const synth = window.parent.speechSynthesis || window.speechSynthesis;
        const container = document.getElementById("voice-list");

        const femaleWords = ["female", "zira", "hazel", "susan", "heera", "kalpana", "swara", "aria", "jenny", "neerja", "ava", "emma", "sonia", "libby"];

        function renderVoices() {
            const voices = synth.getVoices();
            if (!voices.length) return;

            // Filter English & Hindi voices, excluding female voices
            const maleVoices = voices.filter(v => {
                const lang = v.lang.toLowerCase();
                const name = v.name.toLowerCase();
                const isTargetLang = lang.startsWith("en") || lang.startsWith("hi");
                const isFemale = femaleWords.some(f => name.includes(f));
                return isTargetLang && !isFemale;
            });

            container.innerHTML = "";
            if (!maleVoices.length) {
                container.innerHTML = "<p style='color:gray;'>No male voices detected in this browser.</p>";
                return;
            }

            maleVoices.forEach(voice => {
                const btn = document.createElement("button");
                const isHindi = voice.lang.toLowerCase().startsWith("hi");
                btn.innerText = "▶ " + voice.name.replace("Microsoft ", "").replace(" Online (Natural)", " ✨");
                btn.style.cssText = "display:block; width:100%; text-align:left; margin:6px 0; padding:8px 10px; background:#262730; color:white; border:1px solid #444; border-radius:6px; cursor:pointer; font-size:12px;";
                
                btn.onmouseover = () => btn.style.background = "#383a47";
                btn.onmouseout = () => btn.style.background = "#262730";

                btn.onclick = () => {
                    synth.cancel();
                    const sample = isHindi
                        ? "नमस्ते! मैं आपका एआई चैटबॉट हूँ, आज मैं आपकी क्या मदद कर सकता हूँ?"
                        : "Hello! I am your AI Chatbot. How can I help you today?";
                    const utter = new SpeechSynthesisUtterance(sample);
                    utter.voice = voice;
                    utter.lang = voice.lang;
                    utter.rate = isHindi ? 1.0 : 0.92;
                    synth.speak(utter);
                };
                container.appendChild(btn);
            });
        }

        renderVoices();
        if (synth.onvoiceschanged !== undefined) {
            synth.onvoiceschanged = renderVoices;
        }
    })();
    </script>
    """, height=360, scrolling=True)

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

# 9. Generate Reply & Natural Male Voice Output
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
        speak_male_only(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    if quick_prompt:
        st.rerun()
