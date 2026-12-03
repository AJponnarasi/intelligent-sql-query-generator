"""Offline tests: no API key needed (the LLM is replaced by a fake one).

Run:  python -m pytest tests -q      (or)      python tests/test_offline.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage  # noqa: E402

from nl2sql import NL2SQLEngine  # noqa: E402
from nl2sql.charts import make_chart, suggest_chart  # noqa: E402
from nl2sql.validator import InvalidQueryError, UnsafeQueryError, clean_sql, validate_sql  # noqa: E402

DB = ROOT / "data" / "college.db"


class FakeLLM:
    """Returns pre-set answers in order, and records what it was asked."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return AIMessage(content=self.answers.pop(0))


def make_engine(answers, retries=3):
    engine = NL2SQLEngine(DB, api_key="fake-key", max_retries=retries)
    engine.llm = FakeLLM(answers)
    return engine


def test_validator_accepts_select_and_cte():
    validate_sql("SELECT * FROM students")
    validate_sql("WITH t AS (SELECT 1 AS x) SELECT x FROM t")
    validate_sql("SELECT name FROM students WHERE city = 'Delete Nagar'")  # keyword inside a string is fine


def test_validator_rejects_writes_and_multiple_statements():
    for bad in ["DELETE FROM students", "DROP TABLE marks", "SELECT 1; DROP TABLE marks",
                "UPDATE students SET cgpa = 10", "PRAGMA table_info(students)"]:
        try:
            validate_sql(bad)
        except UnsafeQueryError:
            continue
        raise AssertionError(f"should have been blocked as unsafe: {bad!r}")
    for invalid in ["", "SELECT 1; SELECT 2", "The course does not exist."]:
        try:
            validate_sql(invalid)
        except UnsafeQueryError:
            raise AssertionError(f"should be invalid, not unsafe: {invalid!r}")
        except InvalidQueryError:
            continue
        raise AssertionError(f"should have been rejected: {invalid!r}")


def test_clean_sql_strips_markdown():
    assert clean_sql("```sql\nSELECT 1;\n```") == "SELECT 1"
    assert clean_sql("  SELECT 2 ; ") == "SELECT 2"


def test_schema_contains_tables_and_values():
    engine = make_engine([])
    for table in ["students", "departments", "marks", "attendance", "faculty", "courses"]:
        assert f"CREATE TABLE {table}" in engine.schema
    assert "'CSE'" in engine.schema  # distinct-value hints


def test_happy_path():
    engine = make_engine(["SELECT COUNT(*) AS n FROM students", "- Counts all students."])
    res = engine.ask("How many students?")
    assert res.ok and res.data.iloc[0, 0] == 288
    assert res.corrections == 0 and res.explanation


def test_self_correction_fixes_bad_column():
    engine = make_engine([
        "SELECT student_name FROM students LIMIT 3",  # wrong column -> sqlite error
        "SELECT name FROM students LIMIT 3",          # fixed by the "LLM"
    ])
    res = engine.ask("Show 3 student names", explain=False)
    assert res.ok and len(res.data) == 3
    assert res.corrections == 1 and "no such column" in res.attempts[0].error
    fix_prompt_text = engine.llm.calls[1][-1].content
    assert "no such column" in fix_prompt_text  # the error was sent back to the LLM


def test_self_correction_gives_up_after_max_retries():
    engine = make_engine(["SELECT nope FROM students"] * 4, retries=3)
    res = engine.ask("bad", explain=False)
    assert not res.ok and len(res.attempts) == 4 and res.error


def test_unsafe_query_never_runs():
    engine = make_engine(["DROP TABLE students"], retries=0)
    res = engine.ask("delete everything", explain=False)
    assert not res.ok and "safety" in res.error.lower()


def test_database_is_read_only():
    engine = make_engine([])
    try:
        engine.run_sql("DELETE FROM students")
    except Exception as exc:
        assert "readonly" in str(exc).lower()
    else:
        raise AssertionError("write should have failed")


def test_cannot_answer():
    engine = make_engine(["-- CANNOT_ANSWER: there is no hostel table"])
    res = engine.ask("Which hostel has most rooms?")
    assert res.cannot_answer == "there is no hostel table"


def test_charts():
    engine = make_engine([])
    df = engine.run_sql("SELECT d.dept_code, COUNT(*) AS n FROM students s JOIN departments d USING(dept_id) GROUP BY 1")
    assert suggest_chart(df) == "Pie" and make_chart(df) is not None
    df = engine.run_sql("SELECT name, cgpa FROM students LIMIT 20")
    assert suggest_chart(df) == "Bar"
    df = engine.run_sql("SELECT COUNT(*) FROM students")
    assert make_chart(df) is None


def test_unsafe_query_is_not_self_corrected():
    # A blocked query must stop, not be "fixed" into some other query.
    engine = make_engine(["DELETE FROM students", "SELECT * FROM students"], retries=3)
    res = engine.ask("remove students", explain=False)
    assert not res.ok and len(res.attempts) == 1 and len(engine.llm.calls) == 1


def test_prose_reply_is_retried():
    # The LLM answered in English instead of SQL: that is not unsafe, so self-correction retries it.
    engine = make_engine(["'Machine Learning' is not present in the courses table.",
                          "SELECT course_name FROM courses WHERE course_name = 'Machine Learning'"])
    res = engine.ask("ML course?", explain=False)
    assert res.ok and res.corrections == 1 and "not a SELECT" in res.attempts[0].error


def test_insight_uses_result_preview():
    engine = make_engine(["SELECT name, cgpa FROM students ORDER BY cgpa DESC LIMIT 40", "Top student has 10."])
    res = engine.ask("top students", explain=False, insight=True)
    assert res.insight == "Top student has 10."
    insight_msg = engine.llm.calls[1][-1].content
    assert "40 rows, first 30 shown" in insight_msg


def test_answer_language_reaches_prompts():
    engine = make_engine(["SELECT COUNT(*) AS n FROM students", "- விளக்கம்", "288 மாணவர்கள்"])
    res = engine.ask("மொத்தம் எத்தனை மாணவர்கள்?", explain=True, insight=True, language="தமிழ்")
    assert res.ok and res.insight == "288 மாணவர்கள்"
    assert "Tamil script" in engine.llm.calls[1][0].content   # explanation system prompt
    assert "Tamil script" in engine.llm.calls[2][0].content   # insight system prompt
    empty = make_engine([]).summarize("x", engine.run_sql("SELECT * FROM students WHERE 1=0"), "Tanglish")
    assert "illa" in empty


def test_suggest_questions_parsing():
    engine = make_engine(["1. How many students?\n- Which city has most students?\n\n3) Average CGPA?"])
    assert engine.suggest_questions(5) == ["How many students?", "Which city has most students?", "Average CGPA?"]


def test_groq_provider_builds():
    from langchain_groq import ChatGroq
    engine = NL2SQLEngine(DB, provider="groq", api_key="fake-key")
    assert isinstance(engine.llm, ChatGroq) and engine.provider == "groq"


def test_upload_csv_and_excel(tmp_dir=None):
    import io
    import sqlite3
    import tempfile

    import pandas as pd

    from nl2sql.loader import UploadError, build_database

    out = Path(tmp_dir or tempfile.mkdtemp())
    csv = b"Emp Name,Dept,Monthly Salary\nAsha,HR,50000\nRavi,IT,70000\n"
    xlsx = io.BytesIO()
    with pd.ExcelWriter(xlsx) as w:
        pd.DataFrame({"product": ["Pen", "Book"], "price": [10, 50]}).to_excel(w, sheet_name="Items", index=False)
        pd.DataFrame({"product": ["Pen"], "qty": [3]}).to_excel(w, sheet_name="Orders", index=False)
    path, tables = build_database([("Staff List.csv", csv), ("shop.xlsx", xlsx.getvalue())], out)
    assert tables == ["shop_items", "shop_orders", "staff_list"]
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT SUM(monthly_salary) FROM staff_list").fetchone()[0] == 120000

    engine = NL2SQLEngine(path, api_key="fake-key")
    engine.llm = FakeLLM(["SELECT emp_name FROM staff_list WHERE dept = 'IT'"])
    assert engine.ask("who is in IT", explain=False).data.iloc[0, 0] == "Ravi"

    db_bytes = DB.read_bytes()
    path2, tables2 = build_database([("college.db", db_bytes)], out)
    assert "students" in tables2
    for bad in ([("fake.db", b"not a database")], [("a.db", db_bytes), ("b.csv", csv)]):
        try:
            build_database(bad, out)
        except UploadError:
            continue
        raise AssertionError("bad upload should fail")


if __name__ == "__main__":
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"PASS  {name}")
    print(f"\nAll {len(tests)} tests passed.")
