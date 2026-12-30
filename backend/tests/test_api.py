def _register_and_login(client, email, full_name, password="Password123!", authority_secret=None):
    reg_payload = {
        "email": email,
        "full_name": full_name,
        "password": password,
        "authority_secret": authority_secret,
    }
    res = client.post("/users/register", json=reg_payload)
    assert res.status_code == 201, res.text

    login_res = client.post("/users/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_user_me_returns_full_profile(client):
    headers = _register_and_login(client, "citizen@example.com", "Asha Devi")
    me_res = client.get("/users/me", headers=headers)
    assert me_res.status_code == 200
    user = me_res.json()["user"]
    assert user["email"] == "citizen@example.com"
    assert user["full_name"] == "Asha Devi"
    assert user["is_authority"] is False


def test_create_upvote_search_and_authority_status(client):
    citizen_headers = _register_and_login(client, "c1@example.com", "Citizen One")
    authority_headers = _register_and_login(
        client, "auth@example.com", "Official One", authority_secret="TEST_ADMIN_KEY"
    )

    create_res = client.post(
        "/issues/create",
        headers=citizen_headers,
        json={
            "title": "Deep pothole near Gandhi Maidan",
            "description": "Large waterlogged pothole blocking two-wheelers.",
            "category": "Road",
            "latitude": 25.6150,
            "longitude": 85.1410,
            "landmark": "Gandhi Maidan Gate 4",
        },
    )
    assert create_res.status_code == 201, create_res.text
    issue = create_res.json()
    issue_id = issue["id"]
    assert issue["upvote_count"] == 0
    assert issue["has_upvoted"] is False

    # Upvote toggles on and off
    up1 = client.post(f"/issues/{issue_id}/upvote", headers=citizen_headers)
    assert up1.status_code == 200
    assert up1.json()["upvote_count"] == 1
    assert up1.json()["has_upvoted"] is True

    up2 = client.post(f"/issues/{issue_id}/upvote", headers=citizen_headers)
    assert up2.status_code == 200
    assert up2.json()["upvote_count"] == 0
    assert up2.json()["has_upvoted"] is False

    # Search filter works
    search_res = client.get("/issues/fetch?search=Gandhi", headers=citizen_headers)
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1

    # Citizen cannot change status
    forbidden = client.patch(
        f"/issues/{issue_id}/status",
        headers=citizen_headers,
        json={"status": "Resolved"},
    )
    assert forbidden.status_code == 403

    # Authority can change status
    resolved = client.patch(
        f"/issues/{issue_id}/status",
        headers=authority_headers,
        json={"status": "Resolved"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "Resolved"


def test_duplicate_detection_finds_nearby_open_issue(client):
    headers = _register_and_login(client, "dup@example.com", "Reporter")

    client.post(
        "/issues/create",
        headers=headers,
        json={
            "title": "Broken streetlight near Main Road",
            "description": "Streetlight pole is dark at night near the crossing.",
            "category": "Electricity",
            "latitude": 25.5358,
            "longitude": 84.8511,
            "landmark": "Main Crossing",
        },
    )

    dup_res = client.post(
        "/issues/check-duplicates",
        headers=headers,
        json={
            "title": "Streetlight not working on Main Road",
            "description": "Pole is dark at night near crossing.",
            "category": "Electricity",
            "latitude": 25.5361,
            "longitude": 84.8513,
            "radius_meters": 250.0,
        },
    )
    assert dup_res.status_code == 200, dup_res.text
    dups = dup_res.json()["duplicates"]
    assert len(dups) == 1
    assert dups[0]["distance_meters"] < 100.0


def test_upload_image_requires_auth(client):
    res = client.post("/issues/upload-image", files={"file": ("test.png", b"123", "image/png")})
    assert res.status_code in (401, 403)


def test_rate_limit_blocks_excessive_issue_creation(client):
    headers = _register_and_login(client, "spam@example.com", "Spammer")
    for idx in range(5):
        res = client.post(
            "/issues/create",
            headers=headers,
            json={
                "title": f"Issue {idx}",
                "description": "Testing rate limit",
                "category": "Road",
                "latitude": 25.53 + idx * 0.01,
                "longitude": 84.85,
            },
        )
        assert res.status_code == 201

    blocked = client.post(
        "/issues/create",
        headers=headers,
        json={
            "title": "Issue 6",
            "description": "Should be rate limited",
            "category": "Road",
            "latitude": 25.60,
            "longitude": 84.85,
        },
    )
    assert blocked.status_code == 429


def test_timeline_proof_of_fix_reopen_and_comments(client):
    citizen_headers = _register_and_login(client, "c2@example.com", "Ravi Kumar")
    authority_headers = _register_and_login(
        client, "auth2@example.com", "Ward Officer", authority_secret="TEST_ADMIN_KEY"
    )

    create_res = client.post(
        "/issues/create",
        headers=citizen_headers,
        json={
            "title": "Burst water pipe",
            "description": "Clean water leaking on main lane",
            "category": "Water",
            "latitude": 25.54,
            "longitude": 84.86,
            "landmark": "Station Road",
        },
    )
    assert create_res.status_code == 201
    issue_id = create_res.json()["id"]

    # Authority acknowledges and resolves with proof photo & note
    ack_res = client.patch(
        f"/issues/{issue_id}/status",
        headers=authority_headers,
        json={"status": "Acknowledged", "note": "Assigned to plumbing team"},
    )
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "Acknowledged"

    res_res = client.patch(
        f"/issues/{issue_id}/status",
        headers=authority_headers,
        json={
            "status": "Resolved",
            "note": "Replaced joint valve",
            "proof_image_url": "https://example.com/after.jpg",
        },
    )
    assert res_res.status_code == 200
    assert res_res.json()["proof_image_url"] == "https://example.com/after.jpg"
    assert res_res.json()["resolution_note"] == "Replaced joint valve"

    # Reporter reopens if issue persists
    reopen_res = client.post(
        f"/issues/{issue_id}/reopen",
        headers=citizen_headers,
        json={"note": "Still leaking slowly"},
    )
    assert reopen_res.status_code == 200
    assert reopen_res.json()["status"] == "Reopened"

    # Timeline should have 4 events
    tl_res = client.get(f"/issues/{issue_id}/timeline")
    assert tl_res.status_code == 200
    events = tl_res.json()
    assert len(events) == 4
    assert [e["new_status"] for e in events] == ["Reported", "Acknowledged", "Resolved", "Reopened"]

    # Comments
    c_post = client.post(
        f"/issues/{issue_id}/comments",
        headers=citizen_headers,
        json={"content": "Please check again today."},
    )
    assert c_post.status_code == 201
    assert c_post.json()["author_name"] == "Ravi Kumar"

    c_list = client.get(f"/issues/{issue_id}/comments")
    assert c_list.status_code == 200
    assert len(c_list.json()) == 1


def test_ai_analyze_preview_priority_sort_and_weekly_digest(client):
    headers = _register_and_login(client, "ai@example.com", "AI Tester")

    # Heuristic / Gemini preview analysis
    analyze_res = client.post(
        "/issues/analyze-preview",
        headers=headers,
        data={
            "title": "",
            "description": "Massive garbage dump overflowing with foul smell near school gate",
            "landmark": "Model School",
        },
    )
    assert analyze_res.status_code == 200, analyze_res.text
    analysis = analyze_res.json()
    assert analysis["category"] == "Sanitation"
    assert analysis["severity"] >= 4
    assert analysis["ai_provider"] in ("heuristic", "gemini")

    # Create a low-priority and a high-priority issue
    low_res = client.post(
        "/issues/create",
        headers=headers,
        json={
            "title": "Minor paint fade",
            "description": "Crosswalk paint is faded",
            "category": "Road",
            "severity": 1,
            "location_context": "General",
            "latitude": 25.51,
            "longitude": 84.81,
        },
    )
    assert low_res.status_code == 201

    high_res = client.post(
        "/issues/create",
        headers=headers,
        json={
            "title": "Live electric wire sparking",
            "description": "Dangerous spark outside hospital",
            "category": "Electricity",
            "severity": 5,
            "location_context": "Hospital",
            "latitude": 25.52,
            "longitude": 84.82,
            "landmark": "PMCH Gate",
        },
    )
    assert high_res.status_code == 201
    assert high_res.json()["priority_score"] > low_res.json()["priority_score"]

    # Sort by priority puts high-priority issue first
    sorted_res = client.get("/issues/fetch?sort=priority", headers=headers)
    assert sorted_res.status_code == 200
    items = sorted_res.json()
    assert items[0]["title"] == "Live electric wire sparking"

    # Weekly digest
    digest_res = client.get("/analytics/weekly-digest")
    assert digest_res.status_code == 200, digest_res.text
    digest = digest_res.json()
    assert digest["total_new"] == 2
    assert "summary" in digest and len(digest["summary"]) > 10


def test_field_worker_assignment_sla_csv_and_analytics(client):
    citizen_headers = _register_and_login(client, "cit4@example.com", "Citizen Four")
    authority_headers = _register_and_login(
        client, "auth4@example.com", "Authority Four", authority_secret="TEST_ADMIN_KEY"
    )
    # Field worker cannot register with ADMIN_KEY when FIELD_WORKER_KEY is separate
    bad_fw = client.post(
        "/users/register",
        json={
            "email": "fw_bad@example.com",
            "full_name": "Bad Worker",
            "password": "Password123!",
            "authority_secret": "TEST_ADMIN_KEY",
            "role": "field_worker",
        },
    )
    assert bad_fw.status_code == 403

    # Register two field workers using separate FIELD_WORKER_KEY
    reg_fw = client.post(
        "/users/register",
        json={
            "email": "fw@example.com",
            "full_name": "Field Worker One",
            "password": "Password123!",
            "authority_secret": "TEST_FW_KEY",
            "role": "field_worker",
        },
    )
    assert reg_fw.status_code == 201
    fw_id = reg_fw.json()["id"]
    assert reg_fw.json()["role"] == "field_worker"
    assert reg_fw.json()["is_authority"] is False

    reg_fw2 = client.post(
        "/users/register",
        json={
            "email": "fw2@example.com",
            "full_name": "Field Worker Two",
            "password": "Password123!",
            "authority_secret": "TEST_FW_KEY",
            "role": "field_worker",
        },
    )
    assert reg_fw2.status_code == 201
    fw2_id = reg_fw2.json()["id"]

    fw_login = client.post("/users/login", json={"email": "fw@example.com", "password": "Password123!"})
    fw_headers = {"Authorization": f"Bearer {fw_login.json()['access_token']}"}
    fw2_login = client.post("/users/login", json={"email": "fw2@example.com", "password": "Password123!"})
    fw2_headers = {"Authorization": f"Bearer {fw2_login.json()['access_token']}"}

    # Citizen creates an Electricity issue (24h SLA)
    create_res = client.post(
        "/issues/create",
        headers=citizen_headers,
        json={
            "title": "Transformer oil leak",
            "description": "Oil dripping from pole transformer",
            "category": "Electricity",
            "severity": 5,
            "latitude": 25.55,
            "longitude": 84.85,
            "landmark": "Boring Road",
        },
    )
    assert create_res.status_code == 201
    issue_id = create_res.json()["id"]
    assert create_res.json()["sla_due_at"] is not None

    # Authority lists field workers and assigns issue
    workers_res = client.get("/users/field-workers", headers=authority_headers)
    assert workers_res.status_code == 200
    assert any(w["id"] == fw_id for w in workers_res.json())

    assign_res = client.patch(
        f"/issues/{issue_id}/assign",
        headers=authority_headers,
        json={"assigned_worker_ids": [fw_id, fw2_id]},
    )
    assert assign_res.status_code == 200
    assigned_data = assign_res.json()
    assert assigned_data["supervising_authority_name"] == "Authority Four"
    assert len(assigned_data["assigned_workers"]) == 2

    # Both field workers see it in assigned_to_me and second worker can resolve it
    fw_queue = client.get("/issues/fetch?assigned_to_me=true", headers=fw2_headers)
    assert fw_queue.status_code == 200
    assert len(fw_queue.json()) == 1

    resolve_res = client.patch(
        f"/issues/{issue_id}/status",
        headers=fw2_headers,
        json={"status": "Resolved", "note": "Sealed transformer gasket"},
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "Resolved"

    # CSV export
    csv_res = client.get("/issues/export/csv", headers=authority_headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Transformer oil leak" in csv_res.text

    # Enhanced analytics summary
    summary = client.get("/analytics/summary").json()
    assert "avg_resolution_hours" in summary
    assert "sla_compliance_pct" in summary
    assert "daily_trends" in summary and len(summary["daily_trends"]) == 7
    assert "heatmap_points" in summary and len(summary["heatmap_points"]) == 1


def test_anonymous_reporting_and_user_preferences(client):
    anon_res = client.post(
        "/issues/create",
        json={
            "title": "Blocked drain near market",
            "description": "Drain overflowing onto sidewalk",
            "category": "Water",
            "latitude": 25.56,
            "longitude": 84.87,
            "landmark": "Sabzi Mandi",
            "reporter_contact": "citizen_anon@example.com",
        },
    )
    assert anon_res.status_code == 201, anon_res.text
    anon_issue = anon_res.json()
    assert anon_issue["is_anonymous"] is True
    assert anon_issue["reporter_id"] is None

    # Public fetch works without auth
    fetch_res = client.get("/issues/fetch")
    assert fetch_res.status_code == 200
    assert any(i["id"] == anon_issue["id"] for i in fetch_res.json())

    # User Telegram preference update
    headers = _register_and_login(client, "tg@example.com", "Telegram User")
    pref_res = client.patch(
        "/users/me/preferences",
        headers=headers,
        json={"telegram_chat_id": "123456789"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["telegram_chat_id"] == "123456789"


def test_withdraw_and_admin_delete_issue(client):
    reporter = _register_and_login(client, "rep@example.com", "Reporter User")
    other = _register_and_login(client, "other@example.com", "Other Citizen")

    # Register an admin explicitly (role="admin" with TEST_ADMIN_KEY)
    reg_admin = client.post(
        "/users/register",
        json={
            "email": "superadmin@example.com",
            "full_name": "Super Admin",
            "password": "Password123!",
            "role": "admin",
            "authority_secret": "TEST_ADMIN_KEY",
        },
    )
    assert reg_admin.status_code == 201, reg_admin.text
    admin_login = client.post(
        "/users/login",
        json={"email": "superadmin@example.com", "password": "Password123!"},
    )
    admin = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    create_res = client.post(
        "/issues/create",
        headers=reporter,
        json={
            "title": "Accidental duplicate report",
            "description": "Submitted twice by mistake.",
            "category": "Road",
            "latitude": 25.54,
            "longitude": 84.85,
        },
    )
    assert create_res.status_code == 201
    issue_id = create_res.json()["id"]

    # Non-reporter cannot withdraw
    assert client.post(f"/issues/{issue_id}/withdraw", headers=other, json={}).status_code == 403

    # Reporter can withdraw an unassigned Reported issue
    wd = client.post(
        f"/issues/{issue_id}/withdraw",
        headers=reporter,
        json={"note": "Duplicate mistake"},
    )
    assert wd.status_code == 200, wd.text
    assert wd.json()["status"] == "Withdrawn"
    assert wd.json()["is_overdue"] is False

    # Hidden from default public feed for everyone
    assert all(i["id"] != issue_id for i in client.get("/issues/fetch").json())

    # Private visibility: anonymous & other citizens CANNOT see it even with ?status=Withdrawn or direct URL
    assert client.get("/issues/fetch?status=Withdrawn").json() == []
    assert client.get("/issues/fetch?status=Withdrawn", headers=other).json() == []
    assert client.get(f"/issues/{issue_id}").status_code == 404
    assert client.get(f"/issues/{issue_id}", headers=other).status_code == 404
    assert client.get(f"/issues/{issue_id}/timeline", headers=other).status_code == 404
    assert client.get(f"/issues/{issue_id}/comments", headers=other).status_code == 404

    # Original reporter and admin CAN still view it under ?status=Withdrawn and direct URL
    assert any(i["id"] == issue_id for i in client.get("/issues/fetch?status=Withdrawn", headers=reporter).json())
    assert any(i["id"] == issue_id for i in client.get("/issues/fetch?status=Withdrawn", headers=admin).json())
    assert client.get(f"/issues/{issue_id}", headers=reporter).status_code == 200
    assert client.get(f"/issues/{issue_id}", headers=admin).status_code == 200

    # Excluded from analytics total
    assert client.get("/analytics/summary").json()["total"] == 0

    # Staff cannot move a withdrawn issue back to In Progress
    assert (
        client.patch(
            f"/issues/{issue_id}/status",
            headers=admin,
            json={"status": "In Progress"},
        ).status_code
        == 400
    )

    # Non-admin cannot permanently delete
    assert client.delete(f"/issues/{issue_id}", headers=reporter).status_code == 403

    # Admin can permanently delete
    del_res = client.delete(f"/issues/{issue_id}", headers=admin)
    assert del_res.status_code == 200, del_res.text
    assert client.get(f"/issues/{issue_id}").status_code == 404
