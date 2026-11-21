import streamlit as st
import ui_common as ui
from auth import require_role

require_role("guest")

st.title("Project Management Agent")


@st.fragment(run_every="5s")
def github_listener():
    ui.check_github_events()

    if not st.session_state.chat:
        st.caption("Say hello to start the interview.")

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])


github_listener()

prompt = st.chat_input(
    "Type your message",
    disabled=st.session_state.busy
)

if prompt and not st.session_state.busy:
    print(f"----USER PROMPT {prompt}")

    st.session_state.chat.append({
        "role": "user",
        "content": prompt
    })

    st.session_state.pending = prompt
    st.session_state.busy = True
    st.rerun()

chat_status = st.container()

if st.session_state.busy and st.session_state.pending:
    try:
        with chat_status:
            with st.spinner("Agents are working..."):
                ui.run_turn(st.session_state.pending)
    finally:
        st.session_state.busy = False
        st.session_state.pending = None
    st.rerun()