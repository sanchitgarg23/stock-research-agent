"""The screen. Start it with: python -m streamlit run app.py"""
import re
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from urllib.parse import quote

import streamlit as st

import agent
import market_data
import research
from checker import CITATION, Evidence
from models import Facts, Match, NewsItem
from sample import SAMPLE_INFO, SAMPLE_PEERS, SAMPLE_SYMBOL, sample_prices

DISCLAIMER = "For learning only. Not financial advice. Data may be delayed or wrong."
LINE_COLORS = ["#3987e5", "#d95926", "#199e70", "#c98500"]


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_fetch(symbol: str):
    return market_data.fetch(symbol)


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_news(symbol: str):
    return market_data.fetch_news(symbol)


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_results(symbol: str):
    return market_data.fetch_results(symbol)


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_search(name: str):
    return market_data.search_symbols(name)


# The agent uses the same saved data as the other tabs.
AGENT_DATA = SimpleNamespace(
    fetch=cached_fetch,
    fetch_news=cached_news,
    fetch_results=cached_results,
    search_symbols=cached_search,
)


def plain(text: str) -> str:
    """Stop Streamlit from treating outside text as formatting, links or images."""
    return re.sub(r"([\\`*_\[\]<>$~:#!|])", r"\\\1", text)


def link(text: str, url: str) -> str:
    return f"[{plain(text)}]({quote(url, safe=':/?&=%#+,;@~')})"


def unexpected(error: Exception) -> str:
    return f"Something went wrong. Please try again. ({type(error).__name__})"


def load_sample():
    prices = sample_prices()
    return market_data.make_facts(SAMPLE_SYMBOL, SAMPLE_INFO, prices.tolist()), prices


def load_news(symbol: str) -> tuple[list[NewsItem], str | None]:
    """News is an extra, so a failure here must not hide the numbers."""
    try:
        return research.without_advice(cached_news(symbol))[:8], None
    except market_data.MarketDataError as error:
        return [], str(error)
    except Exception as error:
        return [], unexpected(error)


def find_options(text: str) -> list[Match]:
    """Find stocks that fit what the user typed. Options are an extra, so a failure shows none."""
    name = " ".join(text.split())
    if len(name) < 2:
        return []
    try:
        return cached_search(name)[:5]
    except Exception:
        return []


def run_research(symbol: str | None) -> None:
    """Fetch and explain one company. A symbol of None means the sample company."""
    st.session_state.pop("result", None)
    st.session_state.pop("error", None)
    try:
        facts, prices = load_sample() if symbol is None else cached_fetch(market_data.clean_symbol(symbol))
    except market_data.MarketDataError as error:
        st.session_state["error"] = str(error)
        return
    except Exception as error:
        st.session_state["error"] = unexpected(error)
        return
    news, news_error = ([], None) if symbol is None else load_news(facts.symbol)
    # The two AI requests do not depend on each other, so send them together.
    with ThreadPoolExecutor(2) as pool:
        explaining = pool.submit(research.explain, facts)
        summarising = pool.submit(research.summarise_news, facts, news) if news else None
        explanation, ai_error = explaining.result()
        news_summary, news_ai_error = summarising.result() if summarising else (None, None)
    st.session_state["result"] = {
        "facts": facts,
        "prices": prices,
        "explanation": explanation,
        "ai_error": ai_error,
        "news": news,
        "news_error": news_error,
        "news_summary": news_summary,
        "news_ai_error": news_ai_error,
        "is_sample": symbol is None,
    }


def run_compare(text: str | None) -> None:
    """Compare 2 to 4 companies. A text of None means the sample companies."""
    st.session_state.pop("compared", None)
    st.session_state["compare_errors"] = errors = []
    loaded = []
    if text is None:
        loaded.append(load_sample())
        for name, (seed, info) in SAMPLE_PEERS.items():
            prices = sample_prices(seed)
            loaded.append((market_data.make_facts(name, info, prices.tolist()), prices))
    else:
        try:
            symbols = market_data.split_symbols(text)
        except market_data.MarketDataError as error:
            errors.append(str(error))
            return
        for name in symbols:
            try:
                loaded.append(cached_fetch(name))
            except market_data.MarketDataError as error:
                errors.append(f"{name}: {error}")
            except Exception as error:
                errors.append(f"{name}: {unexpected(error)}")
        if len(loaded) < 2:
            errors.append("At least 2 companies are needed for a comparison.")
            return
    companies = [facts for facts, _ in loaded]
    comparison, ai_error = research.compare(companies)
    st.session_state["compared"] = {
        "companies": companies,
        "chart": market_data.start_at_100({facts.symbol: prices for facts, prices in loaded}),
        "comparison": comparison,
        "ai_error": ai_error,
        "is_sample": text is None,
    }


def show_time(facts: Facts, is_sample: bool) -> None:
    label = "Made-up data created" if is_sample else "Data fetched"
    st.caption(f"{label}: {facts.fetched_at:%d %b %Y, %H:%M} UTC")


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

    show_news(result)
    show_time(facts, result["is_sample"])


def show_news(result: dict) -> None:
    st.subheader("Recent news")
    news, summary = result["news"], result["news_summary"]
    if result["is_sample"]:
        st.write("The sample company has no news.")
        return
    if result["news_error"]:
        st.error(plain(result["news_error"]))
        return
    if not news:
        st.write("No recent news was found.")
        return

    st.markdown("**AI news summary**")
    if summary is None:
        st.error(plain(result["news_ai_error"]))
    elif not summary.points:
        st.write("The AI found no headlines that are clearly about this company.")
    else:
        st.markdown("\n".join(
            f"- {plain(point.text)} "
            + " ".join(f"({link(f'source {n}', news[n - 1].url)})" for n in point.sources)
            for point in summary.points
        ))

    st.markdown("**Headlines**")
    st.caption("Yahoo Finance chooses these. Some may be about other companies.")
    lines = []
    for number, item in enumerate(news, start=1):
        details = [plain(item.publisher)] if item.publisher else []
        if item.published:
            details.append(f"{item.published:%d %b %Y}")
        lines.append(f"{number}. {link(item.title, item.url)}" + (f" ({', '.join(details)})" if details else ""))
    st.markdown("\n".join(lines))


def show_comparison(result: dict) -> None:
    companies = result["companies"]
    if result["is_sample"]:
        st.warning("Made-up data")

    st.subheader("Price change over one year")
    if result["chart"].empty:
        st.write("These companies have no trading days in common, so there is no chart.")
    else:
        colors = LINE_COLORS[:len(result["chart"].columns)]
        st.line_chart(result["chart"], y_label="Start = 100", color=colors)
        st.caption(
            "Every company starts at 100, so 120 means up 20%. "
            "The chart starts on the first day that all of them have a price."
        )

    st.subheader("Numbers side by side")
    table = research.comparison_table(companies)
    st.table({plain(name): [plain(value) for value in column] for name, column in table.items()})
    if len({facts.currency for facts in companies}) > 1:
        st.info("These companies use different currencies, so do not compare their prices or market values directly.")

    st.subheader("AI comparison")
    comparison = result["comparison"]
    if comparison is None:
        st.error(plain(result["ai_error"]))
    else:
        st.write(plain(comparison.overview) or research.NOT_AVAILABLE)
        show_list("Main differences", comparison.differences)
        show_list("What to check next", comparison.check_next)
    show_time(companies[0], result["is_sample"])


def show_options(box: str, typed: str, on_click) -> None:
    """Show one button for each stock that fits the typed text."""
    options = find_options(typed)
    if options:
        st.caption("Choose a stock:")
    for match in options:
        label = f"{match.name} · {match.symbol}" + (f" ({match.exchange})" if match.exchange else "")
        st.button(plain(label), key=f"{box} {match.symbol}", on_click=on_click, args=(match.symbol,), width="stretch")


def choose_company(symbol: str) -> None:
    """Put the chosen symbol in the box and research it on this run."""
    st.session_state["symbol"] = st.session_state["chosen"] = symbol


def add_company(symbol: str) -> None:
    """Replace the name being typed with the chosen symbol, ready for the next one."""
    earlier = [part.strip() for part in st.session_state["symbols"].split(",")[:-1]]
    st.session_state["symbols"] = ", ".join([*earlier, symbol, ""])


def one_company_tab() -> None:
    symbol = st.text_input(
        "Company name or stock symbol", placeholder="Infosys or INFY.NS", key="symbol", live="400ms"
    )
    options = st.container()
    left, right = st.columns(2)
    research_clicked = left.button(
        "Research", type="primary", disabled=not symbol.strip(), width="stretch"
    )
    sample_clicked = right.button("Use sample company", width="stretch")
    chosen = st.session_state.pop("chosen", None)
    if research_clicked or sample_clicked or chosen:
        with st.spinner("Working..."):
            run_research(None if sample_clicked else symbol)
    # Hide the options once the symbol in the box is the one shown below.
    shown = st.session_state.get("result")
    if not shown or shown["facts"].symbol != symbol.strip().upper():
        with options:
            show_options("one", symbol, choose_company)
    if "error" in st.session_state:
        st.error(st.session_state["error"])
    if "result" in st.session_state:
        show_result(st.session_state["result"])


def compare_tab() -> None:
    text = st.text_input(
        "2 to 4 company names or stock symbols, separated by commas",
        placeholder="TCS.NS, INFY.NS, WIPRO.NS",
        key="symbols",
        live="400ms",
    )
    show_options("several", text.split(",")[-1], add_company)
    left, right = st.columns(2)
    compare_clicked = left.button(
        "Compare", type="primary", disabled=not text.strip(), width="stretch"
    )
    sample_clicked = right.button("Use sample companies", width="stretch")
    if compare_clicked or sample_clicked:
        with st.spinner("Working..."):
            run_compare(None if sample_clicked else text)
    for error in st.session_state.get("compare_errors", []):
        st.error(plain(error))
    if "compared" in st.session_state:
        show_comparison(st.session_state["compared"])


def with_links(text: str, sources: list) -> str:
    """Show the answer as plain text, but make [S1] a link if that source has one."""
    shown, position = "", 0
    for match in CITATION.finditer(text):
        shown += plain(text[position:match.start()])
        url = sources[int(match[1]) - 1].url
        shown += link(match[0], url) if url else plain(match[0])
        position = match.end()
    return shown + plain(text[position:])


def show_answer(answer: agent.Answer, sources: list) -> None:
    if answer.error:
        st.error(plain(answer.error))
        return
    # Two spaces keep single line breaks, which Markdown would otherwise join.
    st.markdown(with_links(answer.text, sources).replace("\n", "  \n"))
    if answer.flags:
        problems = "\n".join(f"- **{plain(flag.number)}**: {flag.problem}" for flag in answer.flags)
        st.warning(f"Do not rely on these numbers:\n{problems}")
    elif answer.checked:
        fixed = " after one correction" if answer.corrected else ""
        count = "1 number was" if answer.checked == 1 else f"{answer.checked} numbers were"
        st.caption(f"✓ {count} checked and found in the fetched data{fixed}.")

    cited = sorted({int(number) for number in CITATION.findall(answer.text)})
    if cited:
        with st.expander("Sources"):
            for number in cited:
                source = sources[number - 1]
                label = link(source.label, source.url) if source.url else plain(source.label)
                st.markdown(f"S{number}: {label}")
    if answer.steps:
        with st.expander("What the agent did"):
            st.markdown("\n".join(f"{n}. {plain(step)}" for n, step in enumerate(answer.steps, start=1)))


def ask_tab() -> None:
    st.write("Ask about any listed company. The AI decides what to look up, and Python checks its numbers.")
    st.caption(
        'Try: "Why did TCS fall this year?", "Is Infosys growing faster than Wipro?" '
        'or "How has Apple\'s debt changed?"'
    )
    chat = st.session_state.setdefault("chat", [])
    evidence = st.session_state.setdefault("evidence", Evidence())
    for question, answer in chat:
        with st.chat_message("user"):
            st.markdown(plain(question))
        with st.chat_message("assistant"):
            show_answer(answer, evidence.sources)

    conversation = st.container()
    question = st.chat_input("Ask a question", max_chars=500)
    if question and question.strip():
        with conversation:
            with st.chat_message("user"):
                st.markdown(plain(question))
            with st.chat_message("assistant"), st.status("Researching...") as status:
                history = [(q, a.text) for q, a in chat if not a.error]
                answer = agent.answer_question(
                    question, history, evidence, AGENT_DATA,
                    on_step=lambda step: status.write(plain(step)),
                )
        chat.append((question, answer))
        st.rerun()
    if chat and st.button("Clear chat"):
        del st.session_state["chat"], st.session_state["evidence"]
        st.rerun()


st.set_page_config(page_title="Stock Research Agent")
st.title("Stock Research Agent")
st.write("Understand a company's key numbers.")

one, several, ask = st.tabs(["One company", "Compare companies", "Ask the agent"])
with one:
    one_company_tab()
with several:
    compare_tab()
with ask:
    ask_tab()

st.caption(DISCLAIMER)
