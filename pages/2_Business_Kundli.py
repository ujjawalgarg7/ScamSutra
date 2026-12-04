"""Streamlit entry point for the offline Business Kundli report."""

import streamlit as st

from scamsutra.kundli import (
    CLAIM_POINTS,
    CORROBORATED_MIN,
    MAX_INPUT,
    WEIGHTS,
    assess_business,
    load_reference_data,
)


EXAMPLES = (
    (
        "Corroborated business",
        "Business: Aurora Tin Capital\nSender website: aurora-tin.example\n"
        "Registration ID: DEMO-REG-AURORA\nSEBI-registered. SEBI ID: DEMO-SEBI-AURORA",
    ),
    (
        "Likely impersonation",
        "Business: Aurora Tin Capital\nSender website: aurora-tin-offers.example\n"
        "We are SEBI-registered. SEBI ID: DEMO-SEBI-AURORA",
    ),
    ("Same-name businesses", "Mica Harbor Services"),
)


@st.cache_resource(show_spinner=False)
def reference_data():
    return load_reference_data()


def use_example(text):
    st.session_state["kundli_input"] = text
    st.session_state["kundli_submitted"] = text


def render_report(report):
    score, verdict = st.columns([1, 2])
    score.metric("Fictional trust score", f"{report['score']} / 100")
    verdict.metric("Verdict", report["verdict"])
    st.progress(report["score"])

    entity = report["business"]
    left, right = st.columns(2)
    with left:
        st.subheader("Named business")
        if entity:
            st.text(f"{entity['name']} · {entity['status']}")
            st.caption(f"Registry record {entity['id']}")
        else:
            st.text("No unique business identified")
        if len(report["candidates"]) > 1:
            st.write("Registry candidates")
            for candidate in report["candidates"]:
                st.text(f"{candidate['name']} · {candidate['id']} · {candidate['status']}")
    with right:
        st.subheader("Sender website")
        sender = report["sender"]
        states = {
            "matched": "Matches the recorded website",
            "conflict": "Conflicts with the local records",
            "unchecked": "No website supplied",
            "unresolved": "Could not verify the website",
        }
        st.write(states[sender["state"]])
        for website in sender["websites"]:
            st.code(website, language=None)

    st.subheader("Findings and score")
    for finding in report["findings"]:
        with st.expander(f"{finding['check']} · {finding['status']} · {finding['points']:+d} points"):
            st.text(finding["detail"])
            for citation in finding["citations"]:
                record = citation["record_id"]
                reference = f"{citation['source']}#{record}" if record else citation["source"]
                st.code(reference, language=None)
    for adjustment in report["adjustments"]:
        st.text(f"{adjustment['points']:+d} points · {adjustment['reason']}")

    with st.expander("How the score works"):
        st.write(
            f"Active registry +{WEIGHTS['registry']}, active GST +{WEIGHTS['gst']}, "
            f"active SEBI +{WEIGHTS['regulator']}, public footprint +{WEIGHTS['footprint']}, "
            f"matching sender +{WEIGHTS['sender']}, and +{CLAIM_POINTS} per matched active "
            "identifier. A contradictory sender earns zero points overall. An unresolved "
            "sender or unsupported claim caps the score at 49. A closed firm is capped at 20."
        )
        st.write(f"Corroborated requires a matching sender and a score of at least {CORROBORATED_MIN}.")


def main():
    st.set_page_config(page_title="ScamSutra | Business Kundli", page_icon="🔎", layout="wide")
    st.title("Business Kundli")
    st.caption("Offline fictional records. The trust score is a heuristic for this demonstration.")
    try:
        data = reference_data()
    except ValueError as exc:
        st.error(f"Could not load reference records. {exc}")
        st.stop()

    for column, (label, example) in zip(st.columns(len(EXAMPLES)), EXAMPLES):
        column.button(label, on_click=use_example, args=(example,), use_container_width=True)

    query = st.text_area(
        "Business name or pasted message",
        key="kundli_input",
        max_chars=MAX_INPUT,
        placeholder="Aurora Tin Capital",
        height=150,
    )
    if st.button("Check business", type="primary"):
        st.session_state["kundli_submitted"] = query
    if "kundli_submitted" not in st.session_state:
        return
    if st.session_state["kundli_submitted"] != query:
        st.info("Select Check business to assess the updated input.")
        return
    try:
        report = assess_business(query, data)
    except ValueError as exc:
        st.error(str(exc))
        return
    render_report(report)


if __name__ == "__main__":
    main()
