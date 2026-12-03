"""Pick a sensible Plotly chart for a query result."""

import pandas as pd
import plotly.express as px

CHART_TYPES = ["Auto", "Bar", "Line", "Pie", "Scatter", "None"]


def _looks_like_date(series: pd.Series) -> bool:
    if series.dtype != object:
        return False
    sample = series.dropna().astype(str).head(20)
    return len(sample) > 0 and sample.str.match(r"^\d{4}-\d{2}(-\d{2})?$").all()


def suggest_chart(df: pd.DataFrame) -> str:
    """Rule-based choice: needs one label column and at least one numeric column."""
    if df is None or len(df) < 2 or df.shape[1] < 2:
        return "None"
    numeric = df.select_dtypes("number").columns
    labels = [c for c in df.columns if c not in numeric]
    if len(numeric) == 0:
        return "None"
    if labels and _looks_like_date(df[labels[0]]):
        return "Line"
    if not labels:
        return "Scatter" if len(numeric) >= 2 else "None"
    if len(df) <= 6 and len(numeric) == 1 and (df[numeric[0]] >= 0).all():
        return "Pie"
    return "Bar" if len(df) <= 50 else "None"


def make_chart(df: pd.DataFrame, chart_type: str = "Auto"):
    """Return a Plotly figure, or None when the data is not chartable."""
    if chart_type == "Auto":
        chart_type = suggest_chart(df)
    if chart_type == "None" or df is None or df.empty or df.shape[1] < 2:
        return None

    numeric = list(df.select_dtypes("number").columns)
    labels = [c for c in df.columns if c not in numeric]
    if not numeric:
        return None
    x = labels[0] if labels else df.columns[0]
    y = [c for c in numeric if c != x] or numeric

    if chart_type == "Bar":
        return px.bar(df, x=x, y=y, barmode="group")
    if chart_type == "Line":
        return px.line(df, x=x, y=y, markers=True)
    if chart_type == "Pie":
        return px.pie(df, names=x, values=y[0])
    if chart_type == "Scatter":
        if len(numeric) >= 2:
            return px.scatter(df, x=numeric[0], y=numeric[1], hover_data=labels or None)
        return px.scatter(df, x=x, y=y[0])
    return None
