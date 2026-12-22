import time
import streamlit as st
from google import genai
from google.genai.errors import ServerError

import requests
import streamlit as st
from google import genai
from google.genai import types

# 1. Define your live weather tool
def get_weather(city: str) -> str:
    """Gets the current real-time weather for a given city."""
    try:
        geo_url = f"https://open-meteo.com{city}&count=1&language=en&format=json"
        geo_res = requests.get(geo_url, timeout=5).json()
        
        if not geo_res.get("results"):
            return f"Could not find location data for {city}."
            
        lat = geo_res["results"][0]["latitude"]
        lon = geo_res["results"][0]["longitude"]
        
        weather_url = f"https://open-meteo.com{lat}&longitude={lon}&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
        weather_res = requests.get(weather_url, timeout=5).json()
        
        current = weather_res["current"]
        return (
            f"Live weather in {city}: {current['temperature_2m']}°C, "
            f"{current['relative_humidity_2m']}% humidity, "
            f"wind speed {current['wind_speed_10m']} km/h."
        )
    except Exception as e:
        return f"Error fetching weather: {e}"

# 2. Configure the Streamlit page
st.set_page_config(page_title="Gemini Weather Assistant", page_icon="🌤️")
st.title("🌤️ Gemini Weather Assistant")

# 3. Initialize the Gemini chat session once in Streamlit's session_state
if "chat" not in st.session_state:
    client = genai.Client()
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction="You are a helpful, friendly assistant. Use your weather tool whenever asked about current weather.",
            tools=[get_weather],
        ),
    )

# Store display messages separately so the UI redraws cleanly
if "messages" not in st.session_state:
    st.session_state.messages = []

# 4. Display existing chat messages on screen
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 5. Handle new user input from the chat box at the bottom
if prompt := st.chat_input("Ask me anything, or check the weather in any city..."):
    # 1. Show user message immediately and save to history
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. Generate and show assistant response immediately inside the assistant bubble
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

        reply = response.text or "I couldn't generate a response. Please try asking again."
        st.markdown(reply)

    # 3. Save assistant response to history for future reruns
    st.session_state.messages.append({"role": "assistant", "content": reply})


                               
