"""Prompt templates (LangChain) for SQL generation, self-correction and explanation."""

from langchain_core.prompts import ChatPromptTemplate

GENERATE_SYSTEM = """You are an expert SQLite developer. Convert the user's question into ONE SQLite query.

Database schema:
{schema}

Rules:
- Return ONLY the SQL query, with no explanation and no markdown.
- Write a single read-only SELECT statement (WITH ... SELECT is fine). Never modify data.
- Use only the tables and columns in the schema above, with their exact names.
- The sample rows and allowed-value lists show only SOME of the data. If the user mentions a value
  (a name, course, city, ...) that is not shown, assume it exists and filter for it in the query.
- Use SQLite syntax: LIKE (not ILIKE), strftime()/date() for dates, || for string concatenation.
- Compare text case-insensitively when matching values the user typed, e.g. UPPER(dept_code) = 'CSE'.
- Join tables through their foreign keys. Prefer readable columns (names, codes) over raw ids in the output.
- Give computed columns clear aliases, e.g. AVG(total_marks) AS avg_marks. Round averages to 2 decimals.
- If the question asks for "top N" / "highest" / "lowest", use ORDER BY with LIMIT.
- The user may write informally, with spelling mistakes, in Tamil script, or in Tanglish (Tamil words in
  English letters). Understand the intent. Common words:
  evlo / எவ்வளவு / எத்தனை = how many, kaattu / காட்டு = show, keezha / கீழ் = below,
  mela / மேல் = above, adhigam / அதிகம் = most/highest, kammi / குறைவு = least/lowest,
  sarasari / சராசரி = average, mothamaa / மொத்தம் = total, maanavargal / மாணவர்கள் = students,
  aasiriyar / ஆசிரியர் = faculty/teacher, thurai / துறை = department, mathippen / மதிப்பெண் = marks,
  varugai / வருகை = attendance, therchi / தேர்ச்சி = pass, tholvi / தோல்வி = fail (grade 'F').
- Department codes stay in English letters even in a Tamil question, e.g. 'CSE', 'ECE'.
- If the question cannot be answered from this schema, return exactly:
  -- CANNOT_ANSWER: <short reason>
- If the user asks to add, change or delete data, return exactly:
  -- CANNOT_ANSWER: this assistant can only read data, not change it"""

GENERATE_HUMAN = """{history}Question: {question}
SQL:"""

generate_prompt = ChatPromptTemplate.from_messages([("system", GENERATE_SYSTEM), ("human", GENERATE_HUMAN)])


FIX_SYSTEM = """You are an expert SQLite developer. A query you wrote failed. Fix it.

Database schema:
{schema}

Return ONLY the corrected SQLite SELECT query, with no explanation and no markdown."""

FIX_HUMAN = """Question: {question}

Failed query:
{sql}

Error message:
{error}

Corrected SQL:"""

fix_prompt = ChatPromptTemplate.from_messages([("system", FIX_SYSTEM), ("human", FIX_HUMAN)])


EXPLAIN_SYSTEM = """You explain SQL queries to people who do not know SQL.
Explain in simple English, as 2 to 5 short bullet points, what the query does step by step.
Mention which tables are used and what the result shows. Do not repeat the SQL code.
{language_rule}"""

EXPLAIN_HUMAN = """Question: {question}

SQL query:
{sql}"""

explain_prompt = ChatPromptTemplate.from_messages([("system", EXPLAIN_SYSTEM), ("human", EXPLAIN_HUMAN)])


INSIGHT_SYSTEM = """You are a data analyst. Look at a query result and write the key insight in 1 to 3 short
sentences of plain English for a non-technical reader (a principal or HOD).
- Lead with the direct answer to the question, using the actual numbers.
- Then point out anything notable: the highest/lowest, big gaps, or how values compare to the average.
- Only state facts visible in the data shown. Do not guess causes. No bullet points, no SQL.
- Do not add currency symbols or units that are not in the data (never assume dollars).
{language_rule}"""

INSIGHT_HUMAN = """Question: {question}

Result ({n_rows} rows{truncated}):
{table}"""

insight_prompt = ChatPromptTemplate.from_messages([("system", INSIGHT_SYSTEM), ("human", INSIGHT_HUMAN)])


SUGGEST_SYSTEM = """You help people explore a database. Given its schema, write {n} useful questions a
non-technical user could ask in plain English. Mix simple counts, comparisons and top-N questions.
Return one question per line, with no numbering and nothing else.

Database schema:
{schema}"""

suggest_prompt = ChatPromptTemplate.from_messages([("system", SUGGEST_SYSTEM), ("human", "Questions:")])


LANGUAGES = {
    "English": "Write in simple English.",
    "தமிழ்": ("Write in simple Tamil (Tamil script). Keep table names, column names, department codes "
              "and numbers in English, e.g. 'CSE துறையில் 48 மாணவர்கள் உள்ளனர்'."),
    "Tanglish": ("Write in Tanglish: casual Tamil written in English letters, the way students chat, "
                 "e.g. 'CSE la 48 students irukaanga, idhu dhaan adhigam'."),
}


def language_rule(language: str) -> str:
    return LANGUAGES.get(language, LANGUAGES["English"])


def format_history(history: list[tuple[str, str]], max_turns: int = 3) -> str:
    """Previous (question, sql) pairs so follow-ups like 'now only for ECE' work."""
    if not history:
        return ""
    lines = ["Earlier in this conversation:"]
    for q, sql in history[-max_turns:]:
        lines.append(f"Question: {q}\nSQL: {sql}")
    return "\n".join(lines) + "\n\nNow answer the new question (it may refer to the earlier ones).\n"
