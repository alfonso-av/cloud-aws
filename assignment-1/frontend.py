import streamlit as st
import requests
import pandas as pd
import os
from streamlit_autorefresh import st_autorefresh

# auto-refresh job queue every 5 seconds so UI updates live. might change later this shi is annoying
st_autorefresh(interval=5000, key="queue_refresh")

BASE_URL = "http://localhost:3000" 

st.title("CAB432 A1 Frontend - Video File Transcoder")

# ---------------- SESSION STATE ----------------
# use session_state to "remember" values even if Streamlit reruns the script
# everything else grabs data from the backend
if "token" not in st.session_state:
    st.session_state["token"] = None
if "username" not in st.session_state:
    st.session_state["username"] = None
if "search_results" not in st.session_state:
    st.session_state["search_results"] = []
if "selected_metadata" not in st.session_state:
    st.session_state["selected_metadata"] = None
if "show_metadata_modal" not in st.session_state:
    st.session_state["show_metadata_modal"] = False

# ---------------- LOGIN ----------------
st.header("Login")
if not st.session_state["token"]:
    # simple login form
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        # send login request to backend
        res = requests.post(f"{BASE_URL}/login", json={"username": username, "password": password})
        if res.status_code == 200:
            st.session_state["token"] = res.json()["authToken"]
            st.session_state["username"] = username
            st.success("Logged in successfully")
        else:
            st.error("Login failed")
else:
    st.success("Logged in")
    if st.button("Logout"):
        # clear session data on logout
        st.session_state["token"] = None
        st.session_state["search_results"] = []
        st.session_state["selected_metadata"] = None
        st.session_state["show_metadata_modal"] = False
        st.rerun()

# Add auth token to headers for secure requests
token = st.session_state.get("token", None)
headers = {"Authorization": f"Bearer {token}"} if token else {}

# ---------------- ONLY SHOW APP IF LOGGED IN ----------------
if token:

    # ---------------- MOVIE SEARCH ----------------
    st.header("Search for a Movie (to get IMDb ID)")
    query = st.text_input("Enter movie title")
    if st.button("Search Movie"):
        if not query:
            st.warning("Enter a title first")
        else:
            # call backend movie search endpoint
            res = requests.get(f"{BASE_URL}/movies/search", params={"query": query}, headers=headers)
            if res.status_code == 200:
                results = res.json().get("results", [])
                st.session_state["search_results"] = results
                if results:
                    st.success(f"Found {len(results)} matches")
                else:
                    st.info("No matches found")
            else:
                st.error("Movie search failed")

    # Display movie search results
    if st.session_state["search_results"]:
        cols = st.columns(3)
        for idx, r in enumerate(st.session_state["search_results"]):
            with cols[idx % 3]:
                st.markdown(f"**{r['Title']}** ({r['Year']})")
                st.caption(f"IMDb ID: `{r['imdbID']}`")
                if r["Poster"] != "N/A":
                    st.image(r["Poster"], width=120)

    # ---------------- UPLOAD ----------------
    st.header("Upload a Video to Queue")
    uploaded = st.file_uploader("Choose a video", type=["mp4", "mov", "avi"])
    imdb_id = st.text_input("IMDb ID (optional)")
    if st.button("Add to Queue"):
        if uploaded:
            files = {"uploaded": (uploaded.name, uploaded, "video/mp4")}
            data = {"imdbID": imdb_id} if imdb_id else {}
            res = requests.post(f"{BASE_URL}/files/upload_with_movie", files=files, data=data, headers=headers)
            if res.status_code == 200:
                st.success("File uploaded (waiting to be transcoded)")
                st.rerun()  # refresh UI to see updated queue
            else:
                st.error("Upload failed")

    # ---------------- JOB QUEUE ----------------
    st.header("Job Queue")

    res = requests.get(f"{BASE_URL}/jobs", headers=headers)
    if res.status_code == 200:
        jobs = res.json().get("jobs", [])

        if not jobs:
            st.info("Upload files to push into the queue")
        else:
            # table headers
            header_cols = st.columns([2, 3, 5, 3, 3])
            header_cols[0].markdown("**Queue #**")
            header_cols[1].markdown("**Owner**")
            header_cols[2].markdown("**File Name**")
            header_cols[3].markdown("**Status**")
            header_cols[4].markdown("**Details**")

            # table rows
            for idx, job in enumerate(jobs, start=1):
                cols = st.columns([2, 3, 5, 3, 3])
                cols[0].write(idx)
                cols[1].write(job.get("owner", "N/A"))
                cols[2].write(job.get("original_file", "N/A"))

                status = job.get("status", "unknown")
                if status == "uploaded":
                    cols[3].write("🟡 Queued")
                elif status == "processing":
                    cols[3].write("🟠 Processing")
                elif status == "done":
                    cols[3].write("🟢 Done")
                elif status == "error":
                    cols[3].write("🔴 Error")
                else:
                    cols[3].write(status)

                # details button
                if job.get("file_id"):  #  make sure file_id exists
                    if cols[4].button("Details", key=f"dt_{job['file_id']}"):
                        res = requests.get(f"{BASE_URL}/files/{job['file_id']}/full_metadata", headers=headers)
                        if res.status_code == 200:
                            st.session_state["selected_metadata"] = res.json()
                            st.session_state["show_metadata_modal"] = True


    # ---------------- START TRANSCODING ----------------
    if st.button("Start Transcoding Jobs"):
        res = requests.get(f"{BASE_URL}/jobs", headers=headers)
        if res.status_code == 200:
            jobs = res.json().get("jobs", [])
            for job in jobs:
                if not job.get("job_id"):  # uploaded but not started
                    res2 = requests.post(f"{BASE_URL}/jobs", params={"file_id": job["file_id"]}, headers=headers)
                    if res2.status_code == 200:
                        st.success(f"Started job for {job['original_file']}")
        st.rerun()

    # ---------------- METADATA MODAL ----------------
    if st.session_state.get("show_metadata_modal") and st.session_state.get("selected_metadata"):
        @st.dialog("File & Movie Metadata")
        def show_modal():
            meta = st.session_state["selected_metadata"]

            st.write(f"**Filename:** {meta.get('filename', 'Unknown')}")

            if meta.get("movie_info"):
                m = meta["movie_info"]
                st.write(f"🎬 **Title:** {m.get('Title', 'N/A')}")
                st.write(f"📅 Year: {m.get('Year', 'N/A')}")
                st.write(f"🎭 Genre: {m.get('Genre', 'N/A')}")
                st.write(f"🎬 Director: {m.get('Director', 'N/A')}")
                st.write(f"⭐ Rating: {m.get('Rating', 'N/A')}")
                st.write(f"📝 Plot: {m.get('Plot', 'N/A')}")
                if m.get("Poster") and m["Poster"] != "N/A":
                    st.image(m["Poster"], width=150)
            else:
                st.info("No movie metadata attached.")

            # close button
            if st.button("Close"):
                st.session_state["show_metadata_modal"] = False
                st.rerun()

        show_modal()

    # ---------------- ALL JOBS (WITH FILTERS + PAGINATION) ----------------
    st.header("All Jobs")

    res = requests.get(f"{BASE_URL}/jobs", headers=headers)
    if res.status_code == 200:
        backend_jobs = res.json().get("jobs", [])

        if not backend_jobs:
            st.info("No jobs available")
        else:
            st.subheader("Filters & Sorting")

            # filters
            owner_filter = st.text_input("Filter by Owner (username contains):", "")
            formats = sorted(list({os.path.splitext(job["original_file"])[1] for job in backend_jobs if job.get("original_file")}))
            format_filter = st.multiselect("Filter by format", formats, default=formats)
            statuses = ["queued", "processing", "done", "error"]
            status_filter = st.multiselect("Filter by status", statuses, default=statuses)

            # sorting
            sort_option = st.selectbox("Sort by", ["Created Date (Newest)", "Created Date (Oldest)", "File Name A-Z", "File Name Z-A"])

            # apply filters
            filtered_jobs = []
            for job in backend_jobs:
                ext = os.path.splitext(job["original_file"])[1] if job.get("original_file") else ""
                status = job.get("status", "").lower()
                owner = job.get("owner", "")

                include = True
                if owner_filter and owner_filter.lower() not in owner.lower():
                    include = False
                if ext not in format_filter:
                    include = False
                if status not in status_filter:
                    include = False

                if include:
                    filtered_jobs.append(job)

            # apply sorting
            if sort_option == "File Name A-Z":
                filtered_jobs.sort(key=lambda x: x.get("original_file", "").lower())
            elif sort_option == "File Name Z-A":
                filtered_jobs.sort(key=lambda x: x.get("original_file", "").lower(), reverse=True)
            elif sort_option == "Created Date (Newest)":
                filtered_jobs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            elif sort_option == "Created Date (Oldest)":
                filtered_jobs.sort(key=lambda x: x.get("created_at", ""))

            # pagination
            st.subheader("Pagination")
            page_size = st.number_input("Jobs per page", min_value=1, max_value=100, value=10, step=1)
            total_jobs = len(filtered_jobs)
            total_pages = (total_jobs + page_size - 1) // page_size

            if "current_page" not in st.session_state:
                st.session_state["current_page"] = 1

            col_prev, col_page, col_next = st.columns([1, 2, 1])
            with col_prev:
                if st.button("⬅️ Previous") and st.session_state["current_page"] > 1:
                    st.session_state["current_page"] -= 1
            with col_page:
                st.write(f"Page {st.session_state['current_page']} of {total_pages}")
            with col_next:
                if st.button("Next ➡️") and st.session_state["current_page"] < total_pages:
                    st.session_state["current_page"] += 1

            start_idx = (st.session_state["current_page"] - 1) * page_size
            end_idx = start_idx + page_size
            jobs_to_display = filtered_jobs[start_idx:end_idx]

            # job table
            st.write(f"Showing {len(jobs_to_display)} of {total_jobs} jobs")

            header_cols = st.columns([3, 2, 2, 2, 2])
            header_cols[0].markdown("**File Name**")
            header_cols[1].markdown("**Owner**")
            header_cols[2].markdown("**Created At**")
            header_cols[3].markdown("**Status**")
            header_cols[4].markdown("**Download**")

            for job in jobs_to_display:
                cols = st.columns([3, 2, 2, 2, 2])
                cols[0].write(job.get("original_file", "N/A"))
                cols[1].write(job.get("owner", "N/A"))
                cols[2].write(job.get("created_at", "N/A"))

                # status indicator
                status = job.get("status", "")
                if status == "queued":
                    cols[3].write("🟡 Queued")
                elif status == "processing":
                    cols[3].write("🟠 Processing")
                elif status == "done":
                    cols[3].write("🟢 Done")
                elif status == "error":
                    cols[3].write("🔴 Error")
                else:
                    cols[3].write(status)

                # download button
                if status == "done":
                    if cols[4].button("Download", key=f"dl_pg_{job['job_id']}"):
                        dl_res = requests.get(f"{BASE_URL}/download/{job['job_id']}", headers=headers)
                        if dl_res.status_code == 200:
                            save_path = os.path.join("data", "outputs", job["transcoded_file"])
                            os.makedirs(os.path.dirname(save_path), exist_ok=True)
                            with open(save_path, "wb") as f:
                                f.write(dl_res.content)
                            st.success(f"Downloaded {job['transcoded_file']}")
                        else:
                            st.error("Download failed")
                else:
                    cols[4].button("Not Ready", key=f"nr_pg_{job['job_id']}", disabled=True)
