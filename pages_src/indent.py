"""Indent screen: delivery details, then items. Autosaves the draft."""
from __future__ import annotations

import streamlit as st

from core import masters
from core.auth import User
from core.sheets import SheetError
from pages_src import common, delivery, indent_actions, items, state


@st.fragment(run_every=state.THROTTLE_SECONDS)
def _autosave_tick() -> None:
    """Flushes throttled qty/price edits even when the user stops clicking."""
    state.autosave()
    err = st.session_state.get("draft_error")
    if err:
        st.caption(f"⚠️ Draft not saved to the sheet: {err}")
    # 30 Nov: "Autosaved hh:mm" shows in the indent summary panel


def render(user: User) -> None:
    """Indent page: delivery choices (pills) on top, items right below."""
    try:
        m = masters.load_masters()
    except SheetError as e:
        common.sheet_error(e, "Master data could not be loaded.")
        return

    gone = state.drop_closed_edit()
    if gone:
        st.info(f"The open edit of {gone} was cleared: its edit time has closed. Start a new indent below.")
    ind = state.get()
    if ind["mode"] == "edit":
        common.page_head(f"Correct indent {ind['indent_id']}",
                         f"Editing on top of version {ind['base_version']} · saving makes a new version; "
                         "the old one stays in the sheet", user)
    else:
        common.page_head("Create indent", "", user)
    step_box = st.empty()
    common.show_flash()
    _autosave_tick()

    ready = delivery.render(m)
    on = 2 if st.session_state.get("review_open") else (1 if ready else 0)
    step_box.markdown(common.steps(["Delivery", "Items", "Review & submit" if ind["mode"] != "edit"
                                    else "Review & update"], on), unsafe_allow_html=True)
    if ready:
        items.render(m, user)
    elif ind["mode"] == "edit":
        c = st.columns([1, 3])
        if c[0].button("Discard changes", icon=":material/close:"):
            st.session_state["pending_action"] = "discard"
        items.dialogs_only(m, user)
    state.autosave()
    indent_actions.show_dialog(user)
