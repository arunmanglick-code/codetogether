"""Streamlit UI for the Agentic RAG platform."""

from __future__ import annotations

import json
import os

import httpx
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")

_BADGE_COLORS = {
    "direct": ("Direct", "#3b82f6", "#dbeafe"),
    "kb": ("Knowledge Base", "#22c55e", "#dcfce7"),
    "web": ("Web Search", "#f97316", "#ffedd5"),
    "fallback": ("Fallback", "#6b7280", "#f3f4f6"),
}


def _source_badge_html(source_type: str) -> str:
    label, bg, text_bg = _BADGE_COLORS.get(
        source_type, ("Unknown", "#6b7280", "#f3f4f6")
    )
    return (
        f'<span style="background:{bg};color:white;padding:4px 12px;'
        f'border-radius:12px;font-size:0.85em;font-weight:600;">{label}</span>'
    )


def _confidence_color(confidence: float) -> str:
    if confidence >= 0.7:
        return "green"
    if confidence >= 0.4:
        return "orange"
    return "red"


def _check_health(api_url: str) -> tuple[bool, str]:
    try:
        resp = httpx.get(f"{api_url}/api/health", timeout=5.0)
        if resp.status_code == 200:
            data = resp.json()
            return True, data.get("version", "unknown")
        return False, f"HTTP {resp.status_code}"
    except httpx.ConnectError:
        return False, "Connection refused"
    except httpx.TimeoutException:
        return False, "Timeout"
    except Exception as exc:
        return False, str(exc)


def _ask_sync(api_url: str, question: str, top_k: int) -> dict:
    resp = httpx.post(
        f"{api_url}/api/ask",
        json={"question": question, "top_k": top_k},
        timeout=120.0,
    )
    resp.raise_for_status()
    return resp.json()


def _ask_stream(api_url: str, question: str, top_k: int):
    with httpx.stream(
        "POST",
        f"{api_url}/api/ask/stream",
        json={"question": question, "top_k": top_k},
        timeout=120.0,
    ) as response:
        response.raise_for_status()
        buffer = ""
        for chunk in response.iter_text():
            buffer += chunk
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if line.startswith("data: "):
                    payload = line[len("data: "):]
                    try:
                        yield json.loads(payload)
                    except json.JSONDecodeError:
                        continue


def _render_answer(answer_data: dict) -> None:
    source_type = answer_data.get("source_type", "fallback")
    confidence = answer_data.get("confidence", 0.0)
    answer_text = answer_data.get("answer", "")
    sources = answer_data.get("sources", [])
    limitations = answer_data.get("limitations", "")

    st.markdown(_source_badge_html(source_type), unsafe_allow_html=True)
    st.write("")

    conf_pct = int(confidence * 100)
    conf_color = _confidence_color(confidence)
    st.markdown(
        f"**Confidence:** "
        f'<span style="color:{conf_color};font-weight:bold;">{conf_pct}%</span>',
        unsafe_allow_html=True,
    )
    st.progress(confidence)

    st.markdown("---")
    st.markdown(answer_text)

    if sources:
        st.markdown("---")
        st.markdown("**Sources**")
        for i, src in enumerate(sources, 1):
            url = src.get("url", "")
            chunk_id = src.get("chunk_id", "")
            source_name = src.get("source", "")
            text = src.get("text", "")

            if url:
                st.markdown(f"{i}. [{url}]({url})")
            elif chunk_id:
                label = f"`{chunk_id}`"
                if source_name:
                    label += f" — {source_name}"
                st.markdown(f"{i}. {label}")
            elif source_name:
                st.markdown(f"{i}. {source_name}")
            else:
                st.markdown(f"{i}. (unnamed source)")

            if text:
                st.caption(f"   {text[:200]}")

    if limitations:
        st.warning(f"**Limitations:** {limitations}")


def main() -> None:
    st.set_page_config(page_title="Agentic RAG", page_icon="\U0001f50d", layout="wide")
    st.title("Agentic RAG Platform")
    st.caption("Ask questions — answers are grounded in your knowledge base or web search.")

    # ---- Sidebar ----
    with st.sidebar:
        st.header("Configuration")
        api_url = st.text_input("API URL", value=API_BASE_URL)
        top_k = st.slider("Top-K results", min_value=1, max_value=20, value=5)
        use_streaming = st.toggle("Streaming mode", value=False)

        st.markdown("---")
        st.subheader("API Status")
        if st.button("Check Health"):
            healthy, info = _check_health(api_url)
            if healthy:
                st.success(f"Connected (v{info})")
            else:
                st.error(f"Unreachable: {info}")

    # ---- Main area ----
    question = st.chat_input("Ask a question...")

    if "history" not in st.session_state:
        st.session_state.history = []

    for entry in st.session_state.history:
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            _render_answer(entry["answer"])

    if not question:
        return

    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):
        if use_streaming:
            _handle_streaming(api_url, question, top_k)
        else:
            _handle_sync(api_url, question, top_k)


def _handle_sync(api_url: str, question: str, top_k: int) -> None:
    try:
        with st.spinner("Thinking..."):
            data = _ask_sync(api_url, question, top_k)
        _render_answer(data)
        st.session_state.history.append({"question": question, "answer": data})
    except httpx.ConnectError:
        st.error(
            "Could not connect to the API. "
            "Make sure the server is running and the URL is correct."
        )
    except httpx.TimeoutException:
        st.error("The request timed out. Try a simpler question or increase the timeout.")
    except httpx.HTTPStatusError as exc:
        st.error(f"API error: HTTP {exc.response.status_code}")
    except Exception as exc:
        st.error(f"Unexpected error: {exc}")


def _handle_streaming(api_url: str, question: str, top_k: int) -> None:
    progress_container = st.expander("Pipeline progress", expanded=True)
    answer_container = st.container()

    try:
        nodes_seen: list[dict] = []
        answer_data = None

        for event in _ask_stream(api_url, question, top_k):
            event_type = event.get("event", "")
            payload = event.get("data", {})

            if event_type == "node_complete":
                node_name = payload.get("node", "?")
                elapsed = payload.get("elapsed_ms", 0)
                nodes_seen.append(payload)
                with progress_container:
                    st.write(f"✅ **{node_name}** — {elapsed}ms")

            elif event_type == "answer":
                answer_data = payload

        if answer_data:
            with answer_container:
                _render_answer(answer_data)
            st.session_state.history.append(
                {"question": question, "answer": answer_data}
            )
        else:
            with answer_container:
                st.warning("No answer received from the streaming endpoint.")

    except httpx.ConnectError:
        st.error(
            "Could not connect to the API. "
            "Make sure the server is running and the URL is correct."
        )
    except httpx.TimeoutException:
        st.error("The streaming request timed out.")
    except httpx.HTTPStatusError as exc:
        st.error(f"API error: HTTP {exc.response.status_code}")
    except Exception as exc:
        st.error(f"Unexpected error: {exc}")


if __name__ == "__main__":
    main()
