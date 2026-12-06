from auth import require_role
import storage
import streamlit as st
import pandas as pd

require_role("admin")

st.title("Admin panel")

supabase = storage.supabase

users_response = (
    supabase.table("users")
    .select("*")
    .execute()
)

users_data = users_response.data

# Table generion was implemented by AI
if users_data:
    df = pd.DataFrame(users_data)

    st.subheader("Change user role")

    edited_df = st.data_editor(
        df,
        use_container_width=True,
        hide_index=True,
        disabled=["email", "created_at", "last_login"],
        column_config={
            "email": st.column_config.TextColumn("Email"),
            "role": st.column_config.SelectboxColumn(
                "Role",
                options=["user", "admin"],
                required=True
            ),
            "created_at": st.column_config.TextColumn("Created at"),
            "last_login": st.column_config.TextColumn("Last login"),
        },
        key="users_editor"
    )

    if st.button("Save changes"):
        changes_count = 0
        response = (
            supabase.table("users")
            .select("email")
            .eq("role", "admin")
            .execute()
        )
        admin_emails = {user["email"] for user in response.data}
        admin_count = len(admin_emails)

        # Last admin checking was implemented with AI
        for index, row in edited_df.iterrows():
            old_role = df.loc[index, "role"]
            new_role = row["role"]

            if old_role != new_role:
                if old_role == "admin" and new_role != "admin":
                    if admin_count <= 1:
                        st.error(
                            f"Cannot remove the last admin: {row['email']}."
                        )
                        continue
                    admin_count -= 1

                elif old_role != "admin" and new_role == "admin":
                    admin_count += 1

                supabase.table("users").update(
                    {"role": new_role}
                ).eq("email", row["email"]).execute()
                changes_count += 1

        if changes_count > 0:
            st.success(f"Saved changes for {changes_count} users.")
            st.rerun()
        else:
            st.info("No changes were made.")

    st.divider()

    st.subheader("Delete user")

    selected_email = st.selectbox(
        "Choose user account to remove",
        options=[user["email"] for user in users_data],
        key="delete_user_select"
    )

    # Next function was used by AI
    selected_user = next(
        user for user in users_data
        if user["email"] == selected_email
    )

    if selected_user["role"] == "admin":
        st.warning("Picked user is an administrator.")

    confirm_delete = st.checkbox(
        f"I confirm deletion of user: {selected_email}",
        key="confirm_delete"
    )

    if st.button(
        "Remove user",
        type="primary",
        disabled=not confirm_delete
    ):

        # Last admin condition was implemented with AI
        admins_response = (
            supabase.table("users")
            .select("email")
            .eq("role", "admin")
            .execute()
        )

        admins_count = len(admins_response.data)

        if selected_user["role"] == "admin" and admins_count <= 1:
            st.error("You can't remove last admin!")

        else:
            supabase.table("oauth_states").delete().eq(
                "email", selected_email
            ).execute()

            supabase.table("conversations").delete().eq(
                "user_email", selected_email
            ).execute()

            supabase.table("users").delete().eq(
                "email", selected_email
            ).execute()

            st.success(f"User {selected_email} was removed.")
            st.rerun()

else:
    st.info("None users in database.")