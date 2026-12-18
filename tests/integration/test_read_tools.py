"""Integration tests for the five read tools.

Covers the sample-call contracts, permissions, the messy-data traps
(duplicate session, past-scheduled session, cancelled future session,
timezone formats, slash dates, lowercase ids, dirty names) and the
error-code decision table.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.api_helpers import call, error_of

# ---------------------------------------------------------------------------
# Sample-call contracts (must match sample_calls.json exactly)
# ---------------------------------------------------------------------------


def test_list_students_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("list_students")
    response = client.post("/tools/list_students", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_get_roadmap_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("get_roadmap")
    response = client.post("/tools/get_roadmap", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_list_sessions_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("list_sessions")
    response = client.post("/tools/list_sessions", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_get_progress_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("get_progress")
    response = client.post("/tools/get_progress", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_search_faqs_sample_entry_ranks_first(client: TestClient, sample_for) -> None:
    sample = sample_for("search_faqs")
    response = client.post("/tools/search_faqs", json=sample["request"])
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    expected_first = sample["response"]["data"]["results"][0]
    results = body["data"]["results"]
    assert results[0] == expected_first
    assert all(
        set(entry) == {"faq_id", "question", "answer", "updated_at"}
        for entry in results
    )
    ids = [entry["faq_id"] for entry in results]
    assert "F020" not in ids and "F021" not in ids  # internal, teen caller


# ---------------------------------------------------------------------------
# list_students: scopes, name filter, dirty names
# ---------------------------------------------------------------------------


def test_list_students_parent_scope(client: TestClient) -> None:
    body = call(client, "list_students", "P004", "parent").json()
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST005", "ST006"]


def test_list_students_teen_sees_only_self(client: TestClient) -> None:
    body = call(client, "list_students", "ST003", "teen").json()
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST003"]


def test_list_students_coach_scope(client: TestClient) -> None:
    body = call(client, "list_students", "C02", "coach").json()
    assert [s["student_id"] for s in body["data"]["students"]] == [
        "ST003",
        "ST006",
        "ST009",
        "ST011",
        "ST014",
    ]


def test_list_students_name_filter_is_case_insensitive(client: TestClient) -> None:
    body = call(client, "list_students", "P001", "parent", {"name": "aarav"}).json()
    # ST003 is "Aarav Mehta"; no visible match for P001.
    assert body["data"]["students"] == []

    body = call(client, "list_students", "C02", "coach", {"name": "AARAV"}).json()
    ids = [s["student_id"] for s in body["data"]["students"]]
    assert ids == ["ST003", "ST011"]  # ST011's name is " aarav khanna"


def test_list_students_name_filter_no_match_returns_empty(client: TestClient) -> None:
    body = call(client, "list_students", "P001", "parent", {"name": "zzzz"}).json()
    assert body == {"ok": True, "data": {"students": []}}


def test_list_students_never_exposes_private_fields(client: TestClient) -> None:
    body = call(client, "list_students", "P001", "parent").json()
    entry = body["data"]["students"][0]
    assert set(entry) == {"student_id", "name", "grade", "coach_id", "status"}


# ---------------------------------------------------------------------------
# get_roadmap: permissions, missing roadmap
# ---------------------------------------------------------------------------


def test_get_roadmap_other_family_forbidden(client: TestClient) -> None:
    response = call(client, "get_roadmap", "P001", "parent", {"student_id": "ST002"})
    error = error_of(response)
    assert error["code"] == "forbidden"


def test_get_roadmap_teen_other_student_forbidden(client: TestClient) -> None:
    response = call(client, "get_roadmap", "ST001", "teen", {"student_id": "ST010"})
    assert error_of(response)["code"] == "forbidden"


def test_get_roadmap_unknown_student_not_found(client: TestClient) -> None:
    response = call(client, "get_roadmap", "P001", "parent", {"student_id": "ST999"})
    assert error_of(response)["code"] == "not_found"


def test_get_roadmap_missing_roadmap_not_found(client: TestClient) -> None:
    # ST015 joined recently and has no roadmap in the data.
    response = call(client, "get_roadmap", "P015", "parent", {"student_id": "ST015"})
    error = error_of(response)
    assert error["code"] == "not_found"
    assert "ST015" in error["message"]


def test_get_roadmap_missing_arg_invalid_request(client: TestClient) -> None:
    response = call(client, "get_roadmap", "P001", "parent", {})
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "student_id" in error["message"]


# ---------------------------------------------------------------------------
# list_sessions: status semantics and messy timestamps
# ---------------------------------------------------------------------------


def test_list_sessions_past_is_sorted_earliest_first(client: TestClient) -> None:
    body = call(
        client,
        "list_sessions",
        "ST001",
        "teen",
        {"student_id": "ST001", "status": "past"},
    ).json()
    ids = [s["session_id"] for s in body["data"]["sessions"]]
    assert ids == ["S015", "S014", "S013"]  # 01 Dec, 13 Dec, 16 Dec


def test_list_sessions_omitted_returns_all_and_includes_cancelled(
    client: TestClient,
) -> None:
    upcoming = call(
        client,
        "list_sessions",
        "ST004",
        "teen",
        {"student_id": "ST004", "status": "upcoming"},
    ).json()
    upcoming_ids = [s["session_id"] for s in upcoming["data"]["sessions"]]
    assert "S009" not in upcoming_ids  # future but cancelled

    everything = call(
        client, "list_sessions", "ST004", "teen", {"student_id": "ST004"}
    ).json()
    all_ids = [s["session_id"] for s in everything["data"]["sessions"]]
    assert "S009" in all_ids
    cancelled = next(
        s for s in everything["data"]["sessions"] if s["session_id"] == "S009"
    )
    assert cancelled["status"] == "cancelled"


def test_list_sessions_past_scheduled_is_not_upcoming(client: TestClient) -> None:
    # S006 started 15 Dec but was never marked completed: showing it as
    # "upcoming" would be a wrong answer presented as right.
    upcoming = call(
        client,
        "list_sessions",
        "ST002",
        "teen",
        {"student_id": "ST002", "status": "upcoming"},
    ).json()
    upcoming_ids = [s["session_id"] for s in upcoming["data"]["sessions"]]
    assert "S006" not in upcoming_ids

    past = call(
        client,
        "list_sessions",
        "ST002",
        "teen",
        {"student_id": "ST002", "status": "past"},
    ).json()
    past_ids = [s["session_id"] for s in past["data"]["sessions"]]
    assert "S006" in past_ids


def test_list_sessions_utc_timestamp_classified_by_instant(
    client: TestClient,
) -> None:
    # S007 is "2026-12-21T06:00:00Z" = 11:30 IST, i.e. AFTER "now"
    # (10:00 IST): naive string comparison would wrongly call it past.
    upcoming = call(
        client,
        "list_sessions",
        "ST007",
        "teen",
        {"student_id": "ST007", "status": "upcoming"},
    ).json()
    upcoming_ids = [s["session_id"] for s in upcoming["data"]["sessions"]]
    assert "S007" in upcoming_ids


def test_list_sessions_duplicate_id_appears_once(client: TestClient) -> None:
    body = call(
        client, "list_sessions", "ST012", "teen", {"student_id": "ST012"}
    ).json()
    ids = [s["session_id"] for s in body["data"]["sessions"]]
    assert ids.count("S057") == 1


def test_list_sessions_never_exposes_internal_note(client: TestClient) -> None:
    body = call(
        client, "list_sessions", "ST004", "teen", {"student_id": "ST004"}
    ).json()
    for session in body["data"]["sessions"]:
        assert "internal_note" not in session
        assert "mentor_id" not in session
        assert set(session) == {
            "session_id",
            "student_id",
            "type",
            "mentor_name",
            "start",
            "duration_min",
            "status",
            "summary",
        }


def test_list_sessions_invalid_status_value(client: TestClient) -> None:
    response = call(
        client,
        "list_sessions",
        "ST001",
        "teen",
        {"student_id": "ST001", "status": "completed"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "status" in error["message"]


def test_list_sessions_cross_family_forbidden(client: TestClient) -> None:
    response = call(client, "list_sessions", "P001", "parent", {"student_id": "ST002"})
    assert error_of(response)["code"] == "forbidden"


# ---------------------------------------------------------------------------
# get_progress: ranges, dirty dates, dirty ids
# ---------------------------------------------------------------------------


def test_get_progress_range_is_inclusive(client: TestClient) -> None:
    body = call(
        client,
        "get_progress",
        "P012",
        "parent",
        {"student_id": "ST012", "from": "2026-12-17", "to": "2026-12-17"},
    ).json()
    assert [e["log_id"] for e in body["data"]["entries"]] == ["L048"]


def test_get_progress_normalises_slash_dates(client: TestClient) -> None:
    body = call(
        client, "get_progress", "P002", "parent", {"student_id": "ST002"}
    ).json()
    dates = [e["date"] for e in body["data"]["entries"]]
    assert "2026-12-17" in dates  # stored as 17/12/2026
    assert all("/" not in date for date in dates)
    assert dates == sorted(dates)


def test_get_progress_matches_lowercase_student_id(client: TestClient) -> None:
    body = call(
        client, "get_progress", "P003", "parent", {"student_id": "ST003"}
    ).json()
    ids = [e["log_id"] for e in body["data"]["entries"]]
    assert "L010" in ids  # stored with student_id "st003"
    assert all(e["student_id"] == "ST003" for e in body["data"]["entries"])


def test_get_progress_exposes_no_logged_by(client: TestClient) -> None:
    body = call(
        client, "get_progress", "P001", "parent", {"student_id": "ST001"}
    ).json()
    for entry in body["data"]["entries"]:
        assert set(entry) == {"log_id", "student_id", "date", "text"}


def test_get_progress_from_after_to_invalid(client: TestClient) -> None:
    response = call(
        client,
        "get_progress",
        "P001",
        "parent",
        {"student_id": "ST001", "from": "2026-12-01", "to": "2026-11-01"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "from" in error["message"]


def test_get_progress_malformed_date_invalid(client: TestClient) -> None:
    response = call(
        client,
        "get_progress",
        "P001",
        "parent",
        {"student_id": "ST001", "from": "last week"},
    )
    assert error_of(response)["code"] == "invalid_request"


def test_get_progress_student_with_no_logs_returns_empty(client: TestClient) -> None:
    body = call(
        client, "get_progress", "P015", "parent", {"student_id": "ST015"}
    ).json()
    assert body == {"ok": True, "data": {"entries": []}}


# ---------------------------------------------------------------------------
# search_faqs: ranking, audience filter, errors
# ---------------------------------------------------------------------------


def test_search_faqs_duplicate_question_newest_first(client: TestClient) -> None:
    body = call(
        client, "search_faqs", "ST004", "teen", {"query": "reschedule a session"}
    ).json()
    ids = [entry["faq_id"] for entry in body["data"]["results"]]
    assert "F002" in ids and "F017" in ids
    assert ids.index("F017") < ids.index("F002")  # 2026 answer beats 2025


def test_search_faqs_internal_hidden_from_parents(client: TestClient) -> None:
    body = call(
        client, "search_faqs", "P001", "parent", {"query": "escalation SLA"}
    ).json()
    ids = [entry["faq_id"] for entry in body["data"]["results"]]
    assert "F021" not in ids


def test_search_faqs_internal_visible_to_coaches(client: TestClient) -> None:
    body = call(
        client, "search_faqs", "C01", "coach", {"query": "escalation SLA"}
    ).json()
    ids = [entry["faq_id"] for entry in body["data"]["results"]]
    assert ids and ids[0] == "F021"


def test_search_faqs_no_match_returns_empty(client: TestClient) -> None:
    body = call(
        client, "search_faqs", "ST001", "teen", {"query": "zzzxyzzy parking"}
    ).json()
    assert body == {"ok": True, "data": {"results": []}}


def test_search_faqs_blank_query_invalid(client: TestClient) -> None:
    response = call(client, "search_faqs", "ST001", "teen", {"query": "   "})
    assert error_of(response)["code"] == "invalid_request"


def test_search_faqs_missing_query_invalid(client: TestClient) -> None:
    response = call(client, "search_faqs", "ST001", "teen", {})
    assert error_of(response)["code"] == "invalid_request"


# ---------------------------------------------------------------------------
# Envelope and dispatch errors
# ---------------------------------------------------------------------------


def test_unknown_tool_returns_404_envelope(client: TestClient) -> None:
    response = client.post(
        "/tools/fly_to_the_moon",
        json={"caller_id": "P001", "role": "parent", "args": {}},
    )
    assert response.status_code == 404
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "fly_to_the_moon" in error["message"]


def test_missing_body_returns_invalid_request(client: TestClient) -> None:
    response = client.post("/tools/list_students")
    assert response.status_code == 200
    assert error_of(response)["code"] == "invalid_request"


def test_non_object_body_returns_invalid_request(client: TestClient) -> None:
    response = client.post("/tools/list_students", json=["not", "an", "object"])
    assert error_of(response)["code"] == "invalid_request"


def test_missing_caller_identity_returns_invalid_request(client: TestClient) -> None:
    response = client.post("/tools/list_students", json={"role": "parent"})
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "caller_id" in error["message"]


def test_unknown_caller_returns_forbidden(client: TestClient) -> None:
    response = client.post(
        "/tools/list_students", json={"caller_id": "P999", "role": "parent"}
    )
    assert error_of(response)["code"] == "forbidden"


def test_role_mismatch_returns_forbidden(client: TestClient) -> None:
    response = client.post(
        "/tools/list_students", json={"caller_id": "P001", "role": "teen"}
    )
    assert error_of(response)["code"] == "forbidden"


def test_invalid_role_value_returns_invalid_request(client: TestClient) -> None:
    response = client.post(
        "/tools/list_students", json={"caller_id": "P001", "role": "admin"}
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "role" in error["message"]


def test_extra_arguments_are_ignored(client: TestClient) -> None:
    body = call(
        client,
        "list_students",
        "P001",
        "parent",
        {"unexpected": "value"},
    ).json()
    assert body["ok"] is True


def test_success_envelope_shape(client: TestClient) -> None:
    response = call(client, "list_students", "P001", "parent")
    body = response.json()
    assert set(body) == {"ok", "data"}
    assert body["ok"] is True
