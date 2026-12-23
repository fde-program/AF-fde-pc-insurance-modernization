"""System accounts (the partner connection) can't sign in to the web desk or read claim pages."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_system_account_cannot_choose_itself_as_a_role(client):
    response = client.post("/session", data={"actor_id": "fnol.bridge"}, follow_redirects=False)
    assert response.status_code == 400


def test_system_account_cookie_is_treated_as_signed_out(app):
    with TestClient(app, cookies={"loss_desk_actor": "fnol.bridge"}) as c:
        response = c.get("/claims/JVM-CL-260015", follow_redirects=False)
        assert response.status_code == 401
        assert "JVM-EV-" not in response.text


def test_people_still_sign_in(client):
    response = client.post("/session", data={"actor_id": "maya.chen"}, follow_redirects=False)
    assert response.status_code == 303
