# Intelligent SQL Query Generator Using Natural Language Processing

Ask questions about a database in plain English (or Tanglish) and get the SQL query, the result table,
a chart, a one-line insight and a simple explanation. Built with **Python, Streamlit, Gemini / open-source
LLMs via Groq, LangChain, SQLite and Plotly**.

## How it works

```
User question ──► Prompt builder ──► LLM (Gemini or ──► Validate & run ──► Insight + table + chart
                  (adds schema,       GPT-OSS on Groq)  (safety check,       + explanation
                   sample values)                        read-only DB)
                        ▲                                     │
                        └────── Self-correction loop ◄────────┘
                                (error sent back to the LLM, up to 3 retries)
```

## Features

- **Natural language to SQL**: plain English, informal wording, spelling mistakes, Tamil script and Tanglish
- **Answer language**: insights and explanations in English, தமிழ் or Tanglish
- **Voice input**: tap the mic and speak the question (English / Tamil / Tanglish); transcribed by
  Gemini's audio input, or by Whisper large-v3-turbo when the Groq option is selected
- **Self-correction**: if a query fails, the error is sent back to the LLM to fix (up to 3 retries),
  and every attempt is shown in the app
- **Safety**: only one read-only `SELECT` may run, the database is opened read-only, and requests to
  change data are refused
- **Auto insights**: a 1–3 sentence plain-English summary of each result
- **Charts**: a suitable Plotly chart is picked automatically (bar, line, pie, scatter)
- **Explanations**: each query explained step by step in simple language
- **Any database**: upload your own SQLite file, or CSV/Excel files (each sheet becomes a table);
  example questions are suggested automatically
- **Two LLMs**: Gemini (Google) or an open-source model via Groq (`openai/gpt-oss-120b`, or
  `qwen/qwen3.8-27b`), so the two can be compared. (Groq no longer serves Llama chat models.)
- **Follow-up questions**: e.g. "now only for ECE" uses the previous question as context

## Project structure

| File | What it does |
|------|--------------|
| `data/create_college_db.py` | Builds the sample college database (`data/college.db`) |
| `nl2sql/schema.py` | Reads the schema + sample values to put in the prompt |
| `nl2sql/prompts.py` | LangChain prompt templates: generate, fix, explain, insight, suggest |
| `nl2sql/validator.py` | Safety check: only one read-only `SELECT` is allowed |
| `nl2sql/engine.py` | The pipeline, self-correction loop and LLM providers |
| `nl2sql/loader.py` | Turns uploaded `.db` / CSV / Excel files into a SQLite database |
| `nl2sql/charts.py` | Picks a suitable Plotly chart automatically |
| `nl2sql/voice.py` | Voice input: speech to text with Gemini or Whisper |
| `evaluation/tamil_questions.json` | 15 Tamil-script and Tanglish questions |
| `app.py` | Streamlit web interface |
| `evaluation/test_questions.json` | 25 standard questions (easy / medium / hard) |
| `evaluation/hard_questions.json` | 25 harder questions: typos, Tanglish, vague, dates, unanswerable, unsafe |
| `evaluation/evaluate.py` | Accuracy script |
| `tests/test_offline.py` | 18 unit tests that run without an API key |

## Setup (Windows)

1. Install Python 3.12: `py install 3.12`
2. Create the virtual environment and install packages:
   ```powershell
   py -V:3.12 -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and put your keys **in `.env`**:
   - Gemini (free): https://aistudio.google.com/apikey → `GOOGLE_API_KEY`
   - Groq for the open-source model (free, optional): https://console.groq.com/keys → `GROQ_API_KEY`
4. (Optional) Rebuild the database: `.\.venv\Scripts\python data\create_college_db.py`

## Run

```powershell
.\.venv\Scripts\streamlit run app.py
```

## Deploy (Streamlit Community Cloud, free)

1. Sign in at https://share.streamlit.io with GitHub.
2. **Create app** → deploy from GitHub: repo `AJponnarasi/intelligent-sql-query-generator`,
   branch `main`, main file `app.py`.
3. **Advanced settings**: Python version **3.12**, and paste your keys into **Secrets**
   (format in `.streamlit/secrets.toml.example`).
4. Deploy. Every `git push` to `main` redeploys automatically.

## Test and evaluate

```powershell
.\.venv\Scripts\python tests\test_offline.py                                   # no API key needed
.\.venv\Scripts\python evaluation\evaluate.py                                   # standard set
.\.venv\Scripts\python evaluation\evaluate.py --file hard_questions.json        # harder set
.\.venv\Scripts\python evaluation\evaluate.py --file hard_questions.json --no-retry   # without self-correction
.\.venv\Scripts\python evaluation\evaluate.py --provider groq                   # open-source model instead of Gemini
```

The metric is **execution accuracy**: a generated query is correct when it returns the same rows as a
hand-written gold query (column order, row order and duplicates ignored; extra columns allowed). Some
questions accept more than one reasonable answer. Unanswerable questions pass when the system says so;
unsafe requests pass when nothing is run. Detailed CSVs are saved in `evaluation/results/`.

## Sample files for "Upload my own"

The `samples/` folder has ready-made files from other domains, to show the system works on any data
(recreate them with `.\.venv\Scripts\python samples\create_samples.py`):

| File | Contents | Try asking |
|------|----------|------------|
| `samples/hospital.db` | SQLite: departments, doctors, patients, appointments | Which doctor earned the most from completed appointments? |
| `samples/shop_sales.xlsx` | Excel, 3 sheets: customers, products, orders | Total sales amount for each product category |
| `samples/employees.csv` | CSV: 120 company employees | Average salary in each department |

Several CSV/Excel files can be uploaded together and joined in one question.

## Database

College database: `departments` (6), `faculty` (36), `students` (288), `courses` (48),
`marks` (1152), `attendance` (1152). Data is random but reproducible (fixed seed).
