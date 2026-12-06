import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import ai_auth
import web_store


def _server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), web_store.StoreHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _post(server, route, body, token=None, device_id="0123456789abcdef", platform="android"):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-Ai-Device-Id"] = device_id
        headers["X-Ai-Platform"] = platform
    connection.request("POST", route, body=json.dumps(body), headers=headers)
    response = connection.getresponse()
    payload = json.loads(response.read().decode("utf-8"))
    status = response.status
    connection.close()
    return status, payload


def test_standalone_login_chat_and_logout_do_not_use_premium(monkeypatch, tmp_path):
    ai_auth.configure_storage(tmp_path / "accounts.json")
    ai_auth.create_or_update_account("independiente", "UnaClaveSegura2026")
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
    monkeypatch.setattr(web_store, "_AI_ACCOUNT_REQUESTS", {})

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _limit):
            return json.dumps({"choices": [{"message": {"content": "Hola desde AiTod4S3"}}]}).encode()

    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: Response())
    server, thread = _server()
    try:
        status, payload = _post(server, "/api/ai/login", {"username": "independiente", "password": "UnaClaveSegura2026", "device_id": "0123456789abcdef"})
        assert status == 200 and payload["ok"]
        token = payload["token"]
        status, response = _post(server, "/api/ai/login", {"username": "independiente", "password": "UnaClaveSegura2026", "device_id": "fedcba9876543210"})
        assert status == 409 and response["error"] == "device_in_use"
        status, response = _post(server, "/api/ai/chat", {"messages": [{"role": "user", "content": "Hola"}]}, token)
        assert status == 200 and response["reply"] == "Hola desde AiTod4S3"
        status, response = _post(server, "/api/ai/chat", {"messages": [{"role": "user", "content": "Hola desde otro teléfono"}]}, token, device_id="fedcba9876543210")
        assert status == 401 and response["error"] == "unauthorized"
        status, response = _post(server, "/api/ai/logout", {}, token)
        assert status == 200 and response["revoked"]
        status, response = _post(server, "/api/ai/chat", {"messages": [{"role": "user", "content": "Hola"}]}, token)
        assert status == 401 and response["error"] == "unauthorized"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_standalone_login_rejects_bad_credentials(monkeypatch, tmp_path):
    ai_auth.configure_storage(tmp_path / "accounts.json")
    ai_auth.create_or_update_account("independiente", "UnaClaveSegura2026")
    monkeypatch.setattr(web_store, "_AI_LOGIN_ATTEMPTS", {})
    server, thread = _server()
    try:
        status, payload = _post(server, "/api/ai/login", {"username": "independiente", "password": "incorrecta123", "device_id": "0123456789abcdef"})
        assert status == 401
        assert payload == {"ok": False, "error": "invalid_credentials"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_one_account_can_use_android_and_web_with_separate_device_bindings(monkeypatch, tmp_path):
    ai_auth.configure_storage(tmp_path / "accounts.json")
    ai_auth.create_or_update_account("multicanal", "UnaClaveSegura2026")
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
    monkeypatch.setattr(web_store, "_AI_ACCOUNT_REQUESTS", {})
    notrack_prompts = []

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _limit):
            return json.dumps({"choices": [{"message": {"content": "Respuesta web"}}]}).encode()

    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: Response())
    monkeypatch.setattr(web_store, "_notrack_web_chat", lambda prompt: notrack_prompts.append(prompt) or "Respuesta web")
    server, thread = _server()
    android_id = "0123456789abcdef"
    web_id = "fedcba9876543210"
    credentials = {"username": "multicanal", "password": "UnaClaveSegura2026"}
    try:
        status, android_login = _post(server, "/api/ai/login", {
            **credentials, "device_id": android_id,
        })
        assert status == 200
        status, web_login = _post(server, "/api/ai/login", {
            **credentials, "device_id": web_id, "platform": "web",
        })
        assert status == 200

        status, response = _post(server, "/api/ai/chat", {
            "messages": [{"role": "user", "content": "Hola desde la web"}],
        }, web_login["token"], web_id, platform="web")
        assert status == 200 and response["reply"] == "Respuesta web"
        assert len(notrack_prompts) == 1
        assert "independiente de marcas" in notrack_prompts[0]

        status, response = _post(server, "/api/ai/chat", {
            "messages": [{"role": "user", "content": "Hola desde Android"}],
        }, android_login["token"], android_id)
        assert status == 200 and response["reply"] == "Respuesta web"

        status, response = _post(server, "/api/ai/chat", {
            "messages": [{"role": "user", "content": "Token web presentado como Android"}],
        }, web_login["token"], web_id)
        assert status == 401 and response["error"] == "unauthorized"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_web_registration_creates_an_active_account_without_admin_approval(monkeypatch, tmp_path):
    ai_auth.configure_storage(tmp_path / "accounts.json")
    monkeypatch.setattr(web_store, "_AI_REGISTER_ATTEMPTS", {})
    monkeypatch.setattr(web_store, "_AI_LOGIN_ATTEMPTS", {})
    device_id = "0123456789abcdef"
    server, thread = _server()
    try:
        status, payload = _post(server, "/api/ai/register", {
            "username": "instantanea", "password": "123456",
            "device_id": device_id, "platform": "web",
        })
        assert status == 201 and payload["ok"]
        assert payload["token"]
        assert ai_auth.resolve_session(payload["token"], device_id, "web") == "instantanea"
        assert ai_auth.pending_accounts() == []

        status, login = _post(server, "/api/ai/login", {
            "username": "instantanea", "password": "123456",
            "device_id": device_id, "platform": "web",
        })
        assert status == 200 and login["ok"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_android_registration_still_waits_for_admin_approval(monkeypatch, tmp_path):
    ai_auth.configure_storage(tmp_path / "accounts.json")
    monkeypatch.setattr(web_store, "_AI_REGISTER_ATTEMPTS", {})
    device_id = "fedcba9876543210"
    server, thread = _server()
    try:
        status, payload = _post(server, "/api/ai/register", {
            "username": "solicitudandroid", "password": "claveandroid2026",
            "device_id": device_id,
        })
        assert status == 202 and payload == {"ok": True, "pending": True}
        assert not ai_auth.authenticate("solicitudandroid", "claveandroid2026")
        assert [row["username"] for row in ai_auth.pending_accounts()] == ["solicitudandroid"]
        assert ai_auth.approve_account_request("solicitudandroid")
        assert ai_auth.authenticate("solicitudandroid", "claveandroid2026")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
