"""Streamlit web interface.

Run:  streamlit run app.py
"""

import os
import uuid
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from nl2sql import NL2SQLEngine
from nl2sql.charts import CHART_TYPES, make_chart, suggest_chart
from nl2sql.engine import PROVIDERS, default_model
from nl2sql.loader import SUPPORTED, UploadError, build_database
from nl2sql.prompts import LANGUAGES
from nl2sql.voice import TranscriptionError, transcribe

load_dotenv()  # local runs: keys come from .env


def load_cloud_secrets() -> None:
    """On Streamlit Community Cloud, keys are set in the app's Secrets settings (st.secrets).
    Copy them into environment variables so the rest of the code reads them the same way as .env."""
    try:
        secrets = dict(st.secrets)
    except Exception:  # no secrets.toml locally - that's fine
        return
    for name in ("GOOGLE_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL", "LLM_PROVIDER"):
        if name in secrets and not os.getenv(name):
            os.environ[name] = str(secrets[name])


load_cloud_secrets()
ROOT = Path(__file__).parent
SAMPLE_DB = ROOT / "data" / "college.db"
UPLOAD_DIR = ROOT / "data" / "uploads"

COLLEGE_EXAMPLES = [
    "Show the top 5 students in CSE by CGPA",
    "How many students are there in each department?",
    "What is the pass percentage of each department?",
    "List students with attendance below 75% in any course",
    "CSE la evlo students irukaanga?",
    "ஒவ்வொரு துறையின் சராசரி CGPA என்ன?",
]
PROVIDER_SHORT = {"Gemini": "gemini", "Groq": "groq"}  # short labels fit the sidebar on one row
DB_SHORT = ["Sample DB", "Upload"]

st.set_page_config(page_title="Intelligent SQL query generator", page_icon=":material/database:", layout="wide")


# ---------------- Cached resources ----------------
@st.cache_resource(show_spinner="Reading database schema...")
def get_engine(db_path: str, provider: str, api_key: str, model: str, max_retries: int) -> NL2SQLEngine:
    return NL2SQLEngine(db_path, provider=provider, api_key=api_key, model=model, max_retries=max_retries)


@st.cache_data(show_spinner="Loading your files...", max_entries=10)
def load_upload(files: tuple[tuple[str, bytes], ...]) -> tuple[str, list[str]]:
    path, tables = build_database(list(files), UPLOAD_DIR)
    return str(path), tables


@st.cache_data(show_spinner="Thinking of example questions...", max_entries=20)
def suggestions_for(db_path: str, provider: str, api_key: str, model: str) -> list[str]:
    try:
        return get_engine(db_path, provider, api_key, model, 0).suggest_questions(5)
    except Exception:
        return []


# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("Settings", anchor=False)

    with st.container(border=True):
        st.markdown(":material/smart_toy: **Language model**")
        provider_label = st.segmented_control("Provider", list(PROVIDER_SHORT), default="Gemini", required=True,
                                              wrap=False, width="stretch", label_visibility="collapsed",
                                              key="provider_label")
        provider = PROVIDER_SHORT[provider_label]
        pinfo = PROVIDERS[provider]
        st.caption("Google Gemini" if provider == "gemini" else "Open-source model on Groq")
        model = st.text_input("Model", value=default_model(provider), key=f"model_{provider}")
        api_key = os.getenv(pinfo["key_env"]) or st.text_input(
            "API key", type="password", key=f"key_{provider}",
            help=f"Free key: {pinfo['key_url']} (or set {pinfo['key_env']} in .env)")

    with st.container(border=True):
        st.markdown(":material/database: **Database**")
        source = st.segmented_control("Database", DB_SHORT, default="Sample DB", required=True, wrap=False,
                                      width="stretch", label_visibility="collapsed", key="db_source")
        uploads = []
        if source == "Upload":
            uploads = st.file_uploader("Database, CSV or Excel files", type=SUPPORTED, accept_multiple_files=True,
                                       help="One .db/.sqlite file, or one or more CSV/Excel files "
                                            "(each Excel sheet becomes a table).")
        else:
            st.caption("College data: students, departments, courses, marks, faculty, attendance")

    with st.container(border=True):
        st.markdown(":material/translate: **Language & voice**")
        language = st.selectbox("Answer language", list(LANGUAGES), key="language",
                                help="Language for the insight and the explanation. "
                                     "You can always ask in English, Tamil or Tanglish.")
        voice_on = st.toggle("Voice input", value=True, key="voice_on",
                             help="Shows a microphone in the question box. Speak in English, Tamil or Tanglish.")
        review_voice = st.toggle("Review before sending", value=True, key="review_voice", disabled=not voice_on,
                                 help="Puts the transcribed text in the question box so you can correct it, "
                                      "then press Enter to send. Turn off to send immediately.")

    with st.expander("Advanced", icon=":material/tune:"):
        max_retries = st.slider("Self-correction retries", 0, 5, 3)
        show_insight = st.toggle("Auto insights", value=True, help="A short plain-language summary of the result")
        explain = st.toggle("Explain each query", value=True)
        show_steps = st.toggle("Show self-correction steps", value=True)

    if st.button("Clear conversation", icon=":material/delete:", width="stretch"):
        st.session_state.messages = []
        st.session_state.conv_id = uuid.uuid4().hex
        st.session_state.pop("pending_voice", None)
        st.rerun()

# ---------------- Choose database ----------------
db_path, db_label, tables = str(SAMPLE_DB), "Sample college database", None
if source == "Upload":
    if not uploads:
        st.title("Intelligent SQL query generator", anchor=False)
        st.info("Upload a SQLite database, or CSV/Excel files, in the sidebar to start asking questions.",
                icon=":material/upload_file:")
        st.stop()
    try:
        db_path, tables = load_upload(tuple((f.name, f.getvalue()) for f in uploads))
        db_label = ", ".join(f.name for f in uploads)
    except (UploadError, ValueError) as exc:
        st.error(str(exc), title="Could not read the upload")
        st.stop()

st.title("Intelligent SQL query generator", anchor=False)
st.caption(f"Ask questions about **{db_label}** in English, தமிழ் or Tanglish, by typing or speaking, "
           f"and get the SQL, the answer, a chart and an explanation.")

if not api_key:
    st.info(f"Enter your {pinfo['label']} API key in the sidebar, or put {pinfo['key_env']} in the .env file.",
            icon=":material/key:")
    st.stop()

try:
    engine = get_engine(db_path, provider, api_key, model, max_retries)
except Exception as exc:
    st.error(str(exc), title="Could not start the engine")
    st.stop()

# A new database or LLM starts a new conversation
context_id = f"{db_path}|{provider}|{model}"
if st.session_state.get("context_id") != context_id:
    st.session_state.context_id = context_id
    st.session_state.messages = []
    st.session_state.conv_id = uuid.uuid4().hex
messages = st.session_state.setdefault("messages", [])
conv_id = st.session_state.setdefault("conv_id", uuid.uuid4().hex)

with st.expander("Database schema (what the LLM sees)", icon=":material/schema:"):
    if tables:
        st.caption("Tables: " + ", ".join(tables))
    st.code(engine.schema, language="sql")


# ---------------- Rendering ----------------
def render_result(res, msg_id: str):
    if res.cannot_answer:
        st.warning(res.cannot_answer, title="This can't be answered from the database", icon=":material/block:")
        return
    if res.insight:
        st.info(res.insight, icon=":material/lightbulb:")
    if res.sql:
        st.code(res.sql, language="sql")
    if show_steps and (res.corrections or (res.attempts and res.attempts[-1].error)):
        with st.expander(f"Self-correction: {len(res.attempts)} attempt(s)", icon=":material/autorenew:"):
            for i, att in enumerate(res.attempts, start=1):
                state = "error" if att.error else "complete"
                with st.status(f"Attempt {i}" + (" failed" if att.error else " worked"), type="step",
                               state=state, expanded=True):
                    st.code(att.sql, language="sql")
                    if att.error:
                        st.caption(att.error)
    if not res.ok:
        st.error(res.error or "Something went wrong.", icon=":material/error:")
        return

    df = res.data
    st.caption(f"{len(df)} row(s) · {res.seconds:.1f}s · {engine.provider}:{engine.model_name}"
               + (f" · fixed after {res.corrections} retr{'y' if res.corrections == 1 else 'ies'}"
                  if res.corrections else ""))
    if len(df) == 1 and df.shape[1] == 1:
        st.metric(str(df.columns[0]), df.iloc[0, 0])
    else:
        tab_table, tab_chart = st.tabs([":material/table: Table", ":material/bar_chart: Chart"])
        with tab_table:
            st.dataframe(df, hide_index=True, key=f"df_{msg_id}")
            st.download_button("Download CSV", df.to_csv(index=False), "result.csv", "text/csv",
                               icon=":material/download:", key=f"dl_{msg_id}")
        with tab_chart:
            chart_type = st.selectbox("Chart type", CHART_TYPES, key=f"ct_{msg_id}",
                                      help=f"Auto picks: {suggest_chart(df)}")
            fig = make_chart(df, chart_type)
            if fig is not None:
                st.plotly_chart(fig, key=f"fig_{msg_id}")
            else:
                st.caption("No suitable chart for this result.")
    if res.explanation:
        with st.expander("What does this query do?", icon=":material/record_voice_over:"):
            st.markdown(res.explanation)


def render_user(msg):
    st.markdown(msg["content"])
    if msg.get("audio"):
        st.audio(msg["audio"], format="audio/wav", alt=f"Your recorded question: {msg['content']}")
        heard = msg.get("transcript")
        if heard and heard != msg["content"]:
            st.caption(f":material/edit: Corrected by you. Originally heard: “{heard}”")
        else:
            st.caption(":material/mic: Spoken question (transcribed from the recording above)")


for msg in messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            render_user(msg)
        else:
            render_result(msg["content"], msg["id"])

# ---------------- Input ----------------
placeholder = ("Type or tap the mic to ask, e.g. CSE la evlo students?" if voice_on
               else "Ask a question, e.g. Show the top 5 students in CSE by CGPA")

# Voice review: a transcript from the previous run is placed in the box (NOT sent) so the
# user can correct it and press Enter. It must be set before the widget is drawn.
pending = st.session_state.get("pending_voice")  # {"audio": bytes, "transcript": str}
if "dictated" in st.session_state:
    st.session_state.chat_box = st.session_state.pop("dictated")
if pending:
    with st.container(border=True):
        st.markdown(":material/hearing: **Check what I heard.** The text is in the question box below: "
                    "correct it if needed, then press **Enter** to send.")
        st.audio(pending["audio"], format="audio/wav", alt="Your recording, waiting to be sent")
        if st.button("Discard recording", icon=":material/close:", type="tertiary"):
            st.session_state.pop("pending_voice", None)
            st.rerun()

submitted = st.chat_input(placeholder, key="chat_box", accept_audio=voice_on, submit_mode="disable")

question, audio_bytes, transcript = None, None, None
if isinstance(submitted, str):
    question = submitted.strip() or None
elif submitted:
    audio = getattr(submitted, "audio", None)
    if audio is not None:
        recording = audio.getvalue()
        heard = None
        with st.spinner("Listening to your question..."):
            try:
                heard = transcribe(recording, provider, api_key, model)
            except TranscriptionError as exc:
                st.error(str(exc), icon=":material/mic_off:")
                st.audio(recording, format="audio/wav", alt="The recording that could not be transcribed")
        if heard and review_voice:
            st.session_state.pending_voice = {"audio": recording, "transcript": heard}
            st.session_state.dictated = heard
            st.rerun()
        elif heard:
            question, audio_bytes, transcript = heard, recording, heard
    if not question:
        question = (submitted.text or "").strip() or None

# A typed/edited question sent while a recording is waiting: attach that recording to it.
if question and submitted and not audio_bytes and pending:
    audio_bytes, transcript = pending["audio"], pending["transcript"]
    st.session_state.pop("pending_voice", None)

if not messages and not question:
    examples = COLLEGE_EXAMPLES if db_path == str(SAMPLE_DB) else suggestions_for(db_path, provider, api_key, model)
    if examples:
        slot = st.empty()
        picked = slot.pills("Try asking", examples, key=f"examples_{conv_id}")
        if picked:
            question = picked
            slot.empty()

if question:
    history = [(m["content"].question, m["content"].sql) for m in messages
               if m["role"] == "assistant" and m["content"].ok]
    user_msg = {"id": uuid.uuid4().hex, "role": "user", "content": question, "audio": audio_bytes,
                "transcript": transcript}
    messages.append(user_msg)
    with st.chat_message("user"):
        render_user(user_msg)
    with st.chat_message("assistant"):
        with st.spinner("Generating SQL..."):
            result = engine.ask(question, history=history, explain=explain, insight=show_insight,
                                language=language)
    messages.append({"id": uuid.uuid4().hex, "role": "assistant", "content": result})
    st.rerun()
