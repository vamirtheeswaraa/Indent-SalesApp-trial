"""Indent screen: delivery details, then items. Autosaves the draft."""
from __future__ import annotations

import streamlit as st

from core import masters
from core.auth import User
from core.sheets import SheetError
from pages_src import zepto_blr, zepto_multi
from pages_src import common, delivery, indent_actions, items, state


@st.fragment(run_every=state.THROTTLE_SECONDS)
def _autosave_tick() -> None:
    """Flushes throttled qty/price edits even when the user stops clicking."""
    state.autosave()
    err = st.session_state.get("draft_error")
    if err:
        st.caption(f"⚠️ Draft not saved to the sheet: {err}")
    elif st.session_state.get("draft_saved_at"):
        st.caption(f"Autosaved {st.session_state['draft_saved_at'][11:16]}")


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
    common.show_flash()
    _autosave_tick()

    ready = delivery.render(m)
    zepto_multi.render(m, user)              # 7 Dec (Mumbai · Zepto): one file, one indent per store
    zepto_blr.render(m, user)                # 11 Dec (Bangalore · Zepto): the store-wise template
    if ready and not zepto_multi.active() and not zepto_blr.active():
        items.render(m, user)
    elif ind["mode"] == "edit":
        c = st.columns([1, 3])
        if c[0].button("Discard changes", icon=":material/close:"):
            st.session_state["pending_action"] = "discard"
        items.dialogs_only(m, user)
    state.autosave()
    indent_actions.show_dialog(user)
