
import copy

import pandas as pd
import streamlit as st

from auth import require_role
from langchain.messages import HumanMessage
from ui_common import to_dict
import schemas


require_role("guest")


STATUS_ICON = {
    "done": "✅",
    "in_progress": "🔄",
    "not_started": "⬜",
}

STATUS_OPTIONS = list(STATUS_ICON.keys())

REQUIRED_FIELDS = [
    "goal",
    "technologies",
    "deadline",
    "working_style",
    "requirements",
]

# Identyfikatory, których użytkownik nie może zmieniać.
LOCKED_ID_FIELDS = ["phase_id", "task_id"]


def state_changed(old, new):
    return to_dict(old) != to_dict(new)


def get_locked_columns(df, extra=None):
    """Zwraca tylko te zablokowane kolumny, które istnieją w tabeli."""
    fields = LOCKED_ID_FIELDS + (extra or [])
    return [field for field in fields if field in df.columns]


def get_status_config(df):
    """Konfiguracja statusu, jeśli tabela zawiera kolumnę status."""
    if "status" not in df.columns:
        return {}

    return {
        "status": st.column_config.SelectboxColumn(
            "Status",
            options=STATUS_OPTIONS,
            required=True,
        )
    }


def validate_statuses(tasks):
    """Sprawdza, czy wszystkie statusy są dozwolone."""
    for task in tasks:
        if "status" in task:
            if task["status"] not in STATUS_OPTIONS:
                raise ValueError(
                    f"Invalid task status: {task['status']}"
                )


def save_graph_state(interview, general, specific, tracking):
    # Pracujemy na kopii, aby nie modyfikować stanu przed walidacją.
    state = copy.deepcopy(st.session_state.graph_state)

    changes = []

    # ---------------- Interview ----------------

    old_interview = to_dict(state.get("interview_state"))
    new_interview = schemas.InterviewState.model_validate(interview)

    if state_changed(old_interview, new_interview):
        new_data = new_interview.model_dump()

        changed_fields = [
            key
            for key in new_data
            if old_interview.get(key) != new_data.get(key)
        ]

        state["interview_state"] = new_interview

        state["interview_messages"] = [
            *state.get("interview_messages", []),
            HumanMessage(
                content=(
                    "The user manually modified the interview state. "
                    f"Changed fields: {', '.join(changed_fields)}. "
                    "The updated state is authoritative. "
                    "Preserve the user's changes."
                )
            ),
        ]

        changes.append("Interview state")

    # ---------------- Planner ----------------

    old_planner = to_dict(state.get("planner_state"))

    planner_data = copy.deepcopy(old_planner)
    planner_data["general_plan"] = general
    planner_data["specific_plan"] = specific

    # Walidacja struktury i typów PlannerState.
    new_planner = schemas.PlannerState.model_validate(planner_data)

    if state_changed(old_planner, new_planner):
        state["planner_state"] = new_planner

        previous_plans = list(state.get("previous_plans", []))
        next_id = max((plan_id for plan_id, _ in previous_plans), default=-1) + 1
        previous_plans.append((next_id, new_planner))
        previous_plans = previous_plans[-10:]

        state["previous_plans"] = previous_plans

        state["planner_messages"] = [
            *state.get("planner_messages", []),
            HumanMessage(
                content=(
                    "The user manually modified the planner state. "
                    "The updated plan is authoritative. "
                    "Preserve all manual changes. Do not restore "
                    "previous values unless explicitly requested."
                )
            ),
        ]

        changes.append("Planner state")

    # ---------------- Tracking ----------------

    old_tracking = to_dict(state.get("tracking_state"))
    new_tracking = schemas.TrackingState.model_validate(tracking)

    if state_changed(old_tracking, new_tracking):
        new_data = new_tracking.model_dump()

        changed_fields = [
            key
            for key in new_data
            if old_tracking.get(key) != new_data.get(key)
        ]

        state["tracking_state"] = new_tracking

        state["tracking_messages"] = [
            *state.get("tracking_messages", []),
            HumanMessage(
                content=(
                    "The user manually modified the tracking state. "
                    f"Changed fields: {', '.join(changed_fields)}. "
                    "The updated state is authoritative."
                )
            ),
        ]

        changes.append("Tracking state")

    # Zapisujemy całość dopiero po poprawnej walidacji.
    if changes:
        st.session_state.graph_state = state

    return changes


# ==================================================
# INTERVIEW
# ==================================================

def render_interview(state, version):
    data = to_dict(state.get("interview_state"))

    df = pd.DataFrame([
        {"Field": field, "Value": data.get(field, "")}
        for field in REQUIRED_FIELDS
    ])

    edited = st.data_editor(
        df,
        key=f"interview_editor_{version}",
        use_container_width=True,
        hide_index=True,
        disabled=["Field"],
    )

    updated = dict(data)

    for _, row in edited.iterrows():
        updated[row["Field"]] = row["Value"]

    filled = sum(
        bool(updated.get(field))
        for field in REQUIRED_FIELDS
    )

    st.progress(
        filled / len(REQUIRED_FIELDS),
        text=f"{filled}/{len(REQUIRED_FIELDS)} required fields filled",
    )

    return updated


# ==================================================
# PLANNER
# ==================================================

def render_planner(state, version):
    data = to_dict(state.get("planner_state"))

    general = copy.deepcopy(data.get("general_plan", []))
    specific = copy.deepcopy(data.get("specific_plan", []))

    updated_general = general
    updated_specific = specific

    if not general and not specific:
        st.info("No plan yet.")
        return updated_general, updated_specific

    # ---------------- General plan ----------------

    if general:
        st.markdown("**General plan**")

        general_df = pd.DataFrame(general)

        edited_general = st.data_editor(
            general_df,
            key=f"general_editor_{version}",
            use_container_width=True,
            hide_index=True,
            disabled=get_locked_columns(general_df),
            num_rows="fixed",
        )

        updated_general = edited_general.to_dict("records")

    # ---------------- Specific plan: phases ----------------

    if specific:
        st.markdown("**Specific plan – phases**")

        # Edytujemy fazy oddzielnie.
        # Dzięki temu można zmienić nazwę fazy nawet wtedy,
        # gdy nie zawiera ona jeszcze żadnych zadań.

        phase_rows = []

        for index, phase in enumerate(specific):
            row = {
                "_phase_index": index,
                **{
                    key: value
                    for key, value in phase.items()
                    if key != "tasks"
                },
            }

            phase_rows.append(row)

        phase_df = pd.DataFrame(phase_rows)

        edited_phases = st.data_editor(
            phase_df,
            key=f"phases_editor_{version}",
            use_container_width=True,
            hide_index=True,
            disabled=get_locked_columns(
                phase_df,
                extra=["_phase_index"],
            ),
            column_config={
                "_phase_index": None,
            },
            num_rows="fixed",
        )

        # Przenosimy zmiany faz do oryginalnej struktury.
        for _, row in edited_phases.iterrows():
            index = int(row["_phase_index"])

            for key, value in row.items():
                if key in LOCKED_ID_FIELDS or key == "_phase_index":
                    continue

                updated_specific[index][key] = value

        # ---------------- Specific plan: tasks ----------------

        st.markdown("**Specific plan – tasks**")

        all_tasks = []

        for phase_index, phase in enumerate(specific):
            for task in phase.get("tasks", []):
                all_tasks.append({
                    **task,
                    "_phase_index": phase_index,
                    "phase_id": phase.get("phase_id"),
                })

        if all_tasks:
            tasks_df = pd.DataFrame(all_tasks)

            edited_tasks = st.data_editor(
                tasks_df,
                key=f"specific_editor_{version}",
                use_container_width=True,
                hide_index=True,
                disabled=get_locked_columns(
                    tasks_df,
                    extra=["_phase_index"],
                ),
                column_config={
                    "_phase_index": None,
                    **get_status_config(tasks_df),
                },
                num_rows="fixed",
            )

            tasks = edited_tasks.to_dict("records")

            # Walidacja dozwolonych statusów.
            validate_statuses(tasks)

            # Odtwarzamy zadania w odpowiednich fazach.
            for phase in updated_specific:
                phase["tasks"] = []

            for task in tasks:
                phase_index = int(task["_phase_index"])

                clean_task = {
                    key: value
                    for key, value in task.items()
                    if key not in ("_phase_index", "phase_id")
                }

                updated_specific[phase_index]["tasks"].append(
                    clean_task
                )

    return updated_general, updated_specific


# ==================================================
# TRACKING
# ==================================================

def render_tracking(state, version):
    data = to_dict(state.get("tracking_state"))

    commits = data.get("commits_msg_sha", [])

    if not commits and not data.get("last_diff"):
        st.info("No commit data yet.")
        return data

    if commits:
        st.markdown("**Fetched commits**")

        commits_df = pd.DataFrame(commits)

        edited_commits = st.data_editor(
            commits_df,
            key=f"commits_editor_{version}",
            use_container_width=True,
            hide_index=True,
            disabled=["commit_sha"] if "commit_sha" in commits_df.columns else [],
            num_rows="fixed",
        )

        data["commits_msg_sha"] = edited_commits.to_dict("records")

    if data.get("last_diff"):
        with st.expander("Last fetched diff"):
            st.code(data["last_diff"], language="diff")

    return data


# ==================================================
# MAIN
# ==================================================

state = st.session_state.graph_state

if "editor_version" not in st.session_state:
    st.session_state.editor_version = 0

version = st.session_state.editor_version

st.title("Agent states")

st.caption(
    f"Last agent chosen by the router: "
    f"**{state.get('choosed_agent') or '—'}**"
)

st.subheader("Interview agent")
updated_interview = render_interview(state, version)

st.subheader("Planner agent")
updated_general, updated_specific = render_planner(state, version)

st.subheader("Tracking agent")
updated_tracking = render_tracking(state, version)

st.divider()

if st.button(
    "💾 Save changes",
    type="primary",
    use_container_width=True,
):
    try:
        changes = save_graph_state(
            updated_interview,
            updated_general,
            updated_specific,
            updated_tracking,
        )

        if changes:
            st.session_state.editor_version += 1

            st.success(
                "Saved changes: " + ", ".join(changes)
            )

            st.rerun()

        else:
            st.info("No changes detected.")

    except Exception as exc:
        st.error(f"Could not save changes: {exc}")


with st.expander("Raw state (JSON)"):
    st.json(st.session_state.graph_state)
