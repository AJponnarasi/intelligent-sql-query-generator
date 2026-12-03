"""The NL -> SQL pipeline from the architecture slide:

    User question -> Prompt builder (adds schema) -> LLM -> Validate & run -> Output
                                    ^                            |
                                    +---- self-correction -------+  (error sent back, up to 3 retries)
"""

import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .prompts import (explain_prompt, fix_prompt, format_history, generate_prompt, insight_prompt,
                      language_rule, suggest_prompt)
from .schema import describe_schema
from .validator import InvalidQueryError, UnsafeQueryError, clean_sql, validate_sql

MAX_ROWS = 1000          # never pull more than this into the UI
INSIGHT_MAX_ROWS = 30    # rows shown to the LLM when writing the insight
NO_ROWS = {"English": "No records match this question.",
           "தமிழ்": "இந்தக் கேள்விக்குப் பொருந்தும் பதிவுகள் எதுவும் இல்லை.",
           "Tanglish": "Indha question ku match aagura records edhuvum illa."}

# Two LLM providers, so the report can compare them: Google's Gemini vs an open-source model on Groq.
# (Groq no longer serves Llama chat models, so the open-weight gpt-oss-120b is the default there;
#  qwen/qwen3.8-27b also works.)
PROVIDERS = {
    "gemini": {"label": "Gemini (Google)", "key_env": "GOOGLE_API_KEY", "model_env": "GEMINI_MODEL",
               "default_model": "gemini-3.5-flash-lite",  # gemini-2.5-flash is closed to new API keys
               "key_url": "https://aistudio.google.com/apikey"},
    "groq": {"label": "Open-source (Groq)", "key_env": "GROQ_API_KEY", "model_env": "GROQ_MODEL",
             "default_model": "openai/gpt-oss-120b",
             "key_url": "https://console.groq.com/keys"},
}
DEFAULT_PROVIDER = "gemini"
DEFAULT_MODEL = PROVIDERS["gemini"]["default_model"]


def default_model(provider: str) -> str:
    p = PROVIDERS[provider]
    return os.getenv(p["model_env"]) or p["default_model"]


def make_llm(provider: str, api_key: str | None, model: str):
    """Create the LangChain chat model for the chosen provider."""
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        # Newer Gemini models use fixed sampling settings, so no temperature here.
        return ChatGoogleGenerativeAI(model=model, google_api_key=api_key, timeout=60, max_retries=2)
    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=model, api_key=api_key, temperature=0, timeout=60, max_retries=2)
    raise ValueError(f"Unknown provider: {provider}")


@dataclass
class Attempt:
    sql: str
    error: str | None = None


@dataclass
class QueryResult:
    question: str
    sql: str | None = None
    data: pd.DataFrame | None = None
    error: str | None = None
    explanation: str | None = None
    insight: str | None = None
    cannot_answer: str | None = None
    attempts: list[Attempt] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.data is not None

    @property
    def corrections(self) -> int:
        """How many times the self-correction loop had to fix the query."""
        return max(0, len(self.attempts) - 1)


class NL2SQLEngine:
    def __init__(self, db_path: str | Path, provider: str | None = None, api_key: str | None = None,
                 model: str | None = None, max_retries: int = 3):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"Database not found: {self.db_path}")
        self.provider = provider or os.getenv("LLM_PROVIDER") or DEFAULT_PROVIDER
        if self.provider not in PROVIDERS:
            raise ValueError(f"Unknown provider '{self.provider}'. Choose from: {', '.join(PROVIDERS)}")
        self.max_retries = max_retries
        self.model_name = model or default_model(self.provider)
        key = api_key or os.getenv(PROVIDERS[self.provider]["key_env"])
        self.llm = make_llm(self.provider, key, self.model_name)
        with self._connect() as conn:
            self.schema = describe_schema(conn)

    # ---- database -------------------------------------------------------
    def _connect(self):
        # mode=ro: the database is opened READ-ONLY, a second safety layer.
        # closing() makes sure the file is released after every query.
        return closing(sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True))

    def run_sql(self, sql: str) -> pd.DataFrame:
        with self._connect() as conn:
            cur = conn.execute(sql)
            columns = [d[0] for d in cur.description]
            rows = cur.fetchmany(MAX_ROWS)
        return pd.DataFrame(rows, columns=columns)

    # ---- LLM calls ------------------------------------------------------
    def _ask(self, prompt, **kwargs) -> str:
        return self.llm.invoke(prompt.format_messages(**kwargs)).text

    def generate_sql(self, question: str, history: list[tuple[str, str]] | None = None) -> str:
        return clean_sql(self._ask(generate_prompt, schema=self.schema, question=question,
                                   history=format_history(history or [])))

    def fix_sql(self, question: str, sql: str, error: str) -> str:
        return clean_sql(self._ask(fix_prompt, schema=self.schema, question=question, sql=sql, error=error))

    def explain_sql(self, question: str, sql: str, language: str = "English") -> str:
        return self._ask(explain_prompt, question=question, sql=sql, language_rule=language_rule(language)).strip()

    def summarize(self, question: str, df: pd.DataFrame, language: str = "English") -> str:
        """Auto insight: 1-3 plain-language sentences about the result."""
        if df.empty:
            return NO_ROWS.get(language, NO_ROWS["English"])
        preview = df.head(INSIGHT_MAX_ROWS)
        truncated = f", first {INSIGHT_MAX_ROWS} shown" if len(df) > INSIGHT_MAX_ROWS else ""
        return self._ask(insight_prompt, question=question, n_rows=len(df), truncated=truncated,
                         table=preview.to_csv(index=False), language_rule=language_rule(language)).strip()

    def suggest_questions(self, n: int = 5) -> list[str]:
        """Example questions for any database (used for uploaded databases)."""
        text = self._ask(suggest_prompt, schema=self.schema, n=n)
        lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).strip() for ln in text.splitlines()]
        return [ln for ln in lines if ln][:n]

    # ---- full pipeline --------------------------------------------------
    def ask(self, question: str, history: list[tuple[str, str]] | None = None,
            explain: bool = True, insight: bool = False, language: str = "English") -> QueryResult:
        start = time.perf_counter()
        result = QueryResult(question=question)
        try:
            sql = self.generate_sql(question, history)
        except Exception as exc:  # network / API key / quota problems
            result.error = f"LLM request failed: {exc}"
            result.seconds = time.perf_counter() - start
            return result

        if sql.startswith("-- CANNOT_ANSWER"):
            result.cannot_answer = sql.split(":", 1)[-1].strip() or "Not answerable from this database."
            result.seconds = time.perf_counter() - start
            return result

        # Self-correction loop: 1 first try + up to max_retries fixes
        for attempt_no in range(self.max_retries + 1):
            attempt = Attempt(sql=sql)
            result.attempts.append(attempt)
            result.sql = sql
            try:
                validate_sql(sql)
                result.data = self.run_sql(sql)
                result.error = None
                break
            except UnsafeQueryError as exc:
                # Never "fix" a blocked query into something else: stop here.
                attempt.error = result.error = f"Blocked by safety check: {exc}"
                break
            except InvalidQueryError as exc:  # e.g. the LLM replied in prose: let it try again
                attempt.error = result.error = f"Invalid query: {exc}"
            except sqlite3.Error as exc:
                attempt.error = result.error = f"{type(exc).__name__}: {exc}"
            if attempt_no == self.max_retries:
                break
            try:
                sql = self.fix_sql(question, sql, attempt.error)
            except Exception as exc:
                result.error = f"LLM request failed while fixing the query: {exc}"
                break

        if result.ok:
            if explain:
                try:
                    result.explanation = self.explain_sql(question, result.sql, language)
                except Exception as exc:
                    result.explanation = f"(Could not generate explanation: {exc})"
            if insight:
                try:
                    result.insight = self.summarize(question, result.data, language)
                except Exception as exc:
                    result.insight = f"(Could not generate insight: {exc})"
        result.seconds = time.perf_counter() - start
        return result
