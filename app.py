"""The screen. Start it with: python -m streamlit run app.py"""
import re

import streamlit as st

import market_data
import research
from sample import SAMPLE_INFO, SAMPLE_SYMBOL, sample_prices

DISCLAIMER = "For learning only. Not financial advice. Data may be delayed or wrong."


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_fetch(symbol: str):
    return market_data.fetch(symbol)


def plain(text: str) -> str:
    """Stop Streamlit from treating outside text as formatting, links or images."""
    return re.sub(r"([\\`*_\[\]<>$~:#!|])", r"\\\1", text)


def run_research(symbol: str | None) -> None:
    """Fetch and explain one company. A symbol of None means the sample company."""
    st.session_state.pop("result", None)
    st.session_state.pop("error", None)
    try:
        if symbol is None:
            prices = sample_prices()
            facts = market_data.make_facts(SAMPLE_SYMBOL, SAMPLE_INFO, prices.tolist())
        else:
            facts, prices = cached_fetch(market_data.clean_symbol(symbol))
    except market_data.MarketDataError as error:
        st.session_state["error"] = str(error)
        return
    except Exception as error:
        st.session_state["error"] = f"Something went wrong. Please try again. ({type(error).__name__})"
        return
    explanation, ai_error = research.explain(facts)
    st.session_state["result"] = {
        "facts": facts,
        "prices": prices,
        "explanation": explanation,
        "ai_error": ai_error,
        "is_sample": symbol is None,
    }


def show_list(title: str, items: list[str]) -> None:
    st.markdown(f"**{title}**")
    st.markdown("\n".join(f"- {plain(item)}" for item in items) or research.NOT_AVAILABLE)


def show_result(result: dict) -> None:
    facts = result["facts"]
    if result["is_sample"]:
        st.warning("Made-up data")

    st.header(plain(facts.name))
    st.write(f"Symbol: {plain(facts.symbol)} · Sector: {plain(facts.sector or research.NOT_AVAILABLE)}")
    price, currency, change = st.columns(3)
    price.metric("Price", research.money(facts.price, None))
    currency.metric("Currency", facts.currency or research.NOT_AVAILABLE)
    change.metric("1-year change", research.percent(facts.change_1y_pct))

    st.subheader("Price over one year")
    st.line_chart(result["prices"].rename("Closing price"), y_label=facts.currency)

    st.subheader("Other numbers")
    rows = research.number_rows(facts)
    st.table({"Number": list(rows), "Value": [plain(value) for value in rows.values()]})

    st.subheader("AI explanation")
    explanation = result["explanation"]
    if explanation is None:
        st.error(plain(result["ai_error"]))
    else:
        st.write(plain(explanation.overview) or research.NOT_AVAILABLE)
        show_list("What looks strong", explanation.strengths)
        show_list("What looks risky", explanation.risks)
        show_list("What to check next", explanation.check_next)

    label = "Made-up data created" if result["is_sample"] else "Data fetched"
    st.caption(f"{label}: {facts.fetched_at:%d %b %Y, %H:%M} UTC")


st.set_page_config(page_title="Stock Research Agent")
st.title("Stock Research Agent")
st.write("Understand a company's key numbers.")

symbol = st.text_input("Stock symbol (type it, then press Enter)", placeholder="TCS.NS")
st.caption("NSE: TCS.NS, BSE: TCS.BO, US: AAPL")

left, right = st.columns(2)
research_clicked = left.button(
    "Research", type="primary", disabled=not symbol.strip(), width="stretch"
)
sample_clicked = right.button("Use sample company", width="stretch")

if research_clicked or sample_clicked:
    with st.spinner("Working..."):
        run_research(None if sample_clicked else symbol)

if "error" in st.session_state:
    st.error(st.session_state["error"])
if "result" in st.session_state:
    show_result(st.session_state["result"])

st.caption(DISCLAIMER)
