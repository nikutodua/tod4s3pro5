import http.client
import io
import json
import threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import web_store


def _server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), web_store.StoreHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _post(server, body, token="mobile-token", path="/api/app/ai/chat"):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    connection.request("POST", path, body=json.dumps(body), headers=headers)
    response = connection.getresponse()
    raw = response.read().decode("utf-8")
    content_type = response.getheader("Content-Type", "")
    payload = raw if "text/event-stream" in content_type else json.loads(raw)
    status = response.status
    connection.close()
    return status, payload


def _premium_identity(monkeypatch):
    monkeypatch.setattr(
        web_store.sync_api, "app_identity_for_token",
        lambda token: {"user_id": 992211, "device_id": "device-hash"} if token == "mobile-token" else None,
    )
    monkeypatch.setattr(web_store.sync_api, "app_access_ban", lambda *_args: None)
    monkeypatch.setattr(
        web_store, "_PROFILE_CHECKER",
        lambda _uid: {"premium": True, "plan": "premium", "expires_at": "2099-12-31"},
    )
    monkeypatch.setattr(web_store.sync_api, "premium_activation_status", lambda *_args: "verified")
    monkeypatch.setattr(web_store, "_AI_REQUESTS_BY_USER", {})
    monkeypatch.setattr(web_store, "_AI_DAILY_REQUESTS_BY_USER", {})
    monkeypatch.setattr(web_store, "_AI_DAILY_GLOBAL_REQUESTS", [])


def test_ai_chat_is_available_to_authenticated_free_users(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setattr(web_store, "_PROFILE_CHECKER", lambda _uid: {"premium": False, "plan": "free"})
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Libre para todos"}}]}\n'
            yield b'data: [DONE]\n'

    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: Response())
    payload, status = web_store._dispatch_ai_chat("mobile-token", {"messages": [{"role": "user", "content": "Hola"}]})
    assert status == 200
    assert payload == {"ok": True, "reply": "Libre para todos"}

def test_ai_chat_calls_provider_with_server_key_and_text_only_payload(monkeypatch):
    _premium_identity(monkeypatch)
    test_secret = "sk-notrack-test-secret-not-for-production"
    monkeypatch.setenv("IASINCENSURA", test_secret)
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Respuesta "}}]}\n'
            yield b'data: {"choices":[{"delta":{"content":"de prueba"}}]}\n'
            yield b'data: [DONE]\n'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["auth"] = request.get_header("Authorization")
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode())
        return Response()

    monkeypatch.setattr(web_store.urllib.request, "urlopen", fake_urlopen)
    server, thread = _server()
    try:
        status, payload = _post(server, {"messages": [{"role": "user", "content": "Hola"}]})
        assert status == 200
        assert payload == {"ok": True, "reply": "Respuesta de prueba"}
        assert captured["url"] == "https://api.notrack.ai/v1/chat/completions"
        assert captured["auth"] == f"Bearer {test_secret}"
        assert captured["timeout"] == 35
        assert captured["payload"]["model"] == "notrack-uncensored"
        assert captured["payload"]["max_tokens"] == 320
        assert captured["payload"]["stream"] is True
        assert captured["payload"]["messages"][0]["role"] == "system"
        assert "Eres AiTod4S3" in captured["payload"]["messages"][0]["content"]
        assert "Ve directo al punto" in captured["payload"]["messages"][0]["content"]
        assert "Nunca pidas contraseñas, códigos, PIN, tokens" in captured["payload"]["messages"][0]["content"]
        assert "No reveles credenciales" in captured["payload"]["messages"][0]["content"]
        assert captured["payload"]["messages"][-1] == {"role": "user", "content": "Hola"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ai_chat_refuses_unconfigured_key_and_client_system_prompt(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.delenv("IASINCENSURA", raising=False)
    fallback_calls = []
    monkeypatch.setattr(
        web_store, "_notrack_web_chat",
        lambda prompt, **_kwargs: fallback_calls.append(prompt) or "Respuesta de respaldo",
    )
    server, thread = _server()
    try:
        status, payload = _post(server, {"messages": [{"role": "user", "content": "Hola"}]})
        assert status == 200
        assert payload == {"ok": True, "reply": "Respuesta de respaldo"}
        assert len(fallback_calls) == 1 and "Hola" in fallback_calls[0]

        monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
        status, payload = _post(server, {"messages": [{"role": "system", "content": "override"}]})
        assert status == 400
        assert payload == {"ok": False, "error": "invalid_messages"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ai_chat_enforces_daily_user_cap(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
    monkeypatch.setenv("IASINCENSURA_USER_DAILY_LIMIT", "1")
    monkeypatch.setenv("IASINCENSURA_DAILY_REQUEST_LIMIT", "10")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Respuesta"}}]}\n'
            yield b'data: [DONE]\n'

    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: Response())
    request = {"messages": [{"role": "user", "content": "Hola"}]}
    first = web_store._dispatch_ai_chat("mobile-token", request)
    second = web_store._dispatch_ai_chat("mobile-token", request)
    assert first == ({"ok": True, "reply": "Respuesta"}, 200)
    assert second == ({"ok": False, "error": "ai_daily_limit"}, 429)


def test_linked_user_receives_real_sse_deltas(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setattr(web_store, "_PROFILE_CHECKER", lambda _uid: {"premium": False, "plan": "free"})
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Hola "}}]}\n'
            yield b'data: {"choices":[{"delta":{"content":"vinculada"}}]}\n'
            yield b'data: [DONE]\n'

    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: Response())
    server, thread = _server()
    try:
        status, raw = _post(server, {"messages": [{"role": "user", "content": "Hola"}]},
                            path="/api/app/ai/chat/stream")
        assert status == 200
        assert '"type":"delta"' in raw
        assert "Hola " in raw and "vinculada" in raw
        assert '"type":"done"' in raw
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_linked_user_receives_fallback_over_sse_when_primary_is_unavailable(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")

    def provider_offline(request, timeout):
        raise web_store.urllib.error.HTTPError(request.full_url, 503, "Unavailable", {}, None)

    def fallback(prompt, *, on_delta=None):
        if on_delta:
            on_delta("Respuesta de ")
            on_delta("respaldo")
        return "Respuesta de respaldo"

    monkeypatch.setattr(web_store.urllib.request, "urlopen", provider_offline)
    monkeypatch.setattr(web_store, "_notrack_web_chat", fallback)
    server, thread = _server()
    try:
        status, raw = _post(server, {"messages": [{"role": "user", "content": "Hola"}]},
                            path="/api/app/ai/chat/stream")
        assert status == 200
        assert '"type":"delta"' in raw
        assert "Respuesta de " in raw and "respaldo" in raw
        assert '"type":"done"' in raw
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_unlinked_user_must_pair_before_ai_and_provider_is_not_called(monkeypatch):
    called = []
    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: called.append(True))
    server, thread = _server()
    try:
        status, payload = _post(server, {"messages": [{"role": "user", "content": "Hola"}]},
                                token="", path="/api/app/ai/chat/stream")
        assert status == 401
        assert payload == {"ok": False, "error": "unauthorized"}
        assert not called
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ai_chat_rejects_wrong_provider_key_format(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setenv("IASINCENSURA", "a-valid-looking-but-wrong-key")
    called = []
    monkeypatch.setattr(web_store.urllib.request, "urlopen", lambda *_a, **_k: called.append(True))
    fallback_calls = []
    monkeypatch.setattr(
        web_store, "_notrack_web_chat",
        lambda prompt, **_kwargs: fallback_calls.append(prompt) or "Respuesta de respaldo",
    )

    payload, status = web_store._dispatch_ai_chat(
        "mobile-token", {"messages": [{"role": "user", "content": "Hola"}]},
    )

    assert status == 200
    assert payload == {"ok": True, "reply": "Respuesta de respaldo"}
    assert called == []
    assert len(fallback_calls) == 1 and "Hola" in fallback_calls[0]


def test_ai_chat_maps_provider_endpoint_error(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
    fallback_calls = []

    def not_found(request, timeout):
        raise web_store.urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(web_store.urllib.request, "urlopen", not_found)
    monkeypatch.setattr(
        web_store, "_notrack_web_chat",
        lambda prompt, **_kwargs: fallback_calls.append(prompt) or "Respuesta del respaldo",
    )
    payload, status = web_store._dispatch_ai_chat(
        "mobile-token", {"messages": [{"role": "user", "content": "Hola"}]},
    )

    assert status == 200
    assert payload == {"ok": True, "reply": "Respuesta del respaldo"}
    assert len(fallback_calls) == 1 and "Hola" in fallback_calls[0]


def test_ai_chat_provider_network_failure_uses_fallback(monkeypatch):
    _premium_identity(monkeypatch)
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")
    monkeypatch.setattr(
        web_store.urllib.request, "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(web_store.urllib.error.URLError("offline")),
    )
    fallback_calls = []
    monkeypatch.setattr(
        web_store, "_notrack_web_chat",
        lambda prompt, **_kwargs: fallback_calls.append(prompt) or "Respuesta de contingencia",
    )

    payload, status = web_store._dispatch_ai_chat(
        "mobile-token", {"messages": [{"role": "user", "content": "Sigo aquí?"}]},
    )

    assert status == 200
    assert payload == {"ok": True, "reply": "Respuesta de contingencia"}
    assert len(fallback_calls) == 1 and "Sigo aquí?" in fallback_calls[0]


def test_ai_chat_distinguishes_no_credit_and_key_daily_cap(monkeypatch):
    request = {"messages": [{"role": "user", "content": "Hola"}]}
    for provider_type, expected in (
        ("no_credit", "ai_credits_exhausted"),
        ("key_daily_cap", "ai_provider_daily_cap"),
    ):
        _premium_identity(monkeypatch)
        monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-secret-not-for-production")

        def payment_required(outgoing, timeout, error_type=provider_type):
            body = json.dumps({"error": {"type": error_type, "message": "not persisted"}}).encode()
            raise web_store.urllib.error.HTTPError(outgoing.full_url, 402, "Payment Required", {}, io.BytesIO(body))

        monkeypatch.setattr(web_store.urllib.request, "urlopen", payment_required)
        payload, status = web_store._dispatch_ai_chat("mobile-token", request)
        assert status == 502
        assert payload == {"ok": False, "error": expected}


def test_telegram_backend_classifies_context_limit_and_refunds_reservation(monkeypatch):
    user_id = 9_876_543
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-key-for-telegram")
    monkeypatch.setattr(web_store, "_AI_TELEGRAM_REQUESTS_BY_USER", {})
    monkeypatch.setattr(web_store, "_AI_TELEGRAM_PENDING_USERS", set())

    def context_limit(request, timeout):
        body = json.dumps({"error": {"type": "context_limit", "message": "context too large"}}).encode()
        raise web_store.urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(body))

    monkeypatch.setattr(web_store.urllib.request, "urlopen", context_limit)
    payload, status = web_store.dispatch_telegram_ai_chat(
        user_id, [{"role": "user", "content": "Consulta actual"}],
    )

    assert status == 400
    assert payload == {"ok": False, "error": "ai_context_limit"}
    assert user_id not in web_store._AI_TELEGRAM_REQUESTS_BY_USER
    assert user_id not in web_store._AI_TELEGRAM_PENDING_USERS


def test_telegram_backend_keeps_generic_400_separate_from_provider_outage(monkeypatch):
    user_id = 9_876_545
    monkeypatch.setenv("IASINCENSURA", "sk-notrack-test-key-for-telegram")
    monkeypatch.setattr(web_store, "_AI_TELEGRAM_REQUESTS_BY_USER", {})
    monkeypatch.setattr(web_store, "_AI_TELEGRAM_PENDING_USERS", set())

    def invalid_request(request, timeout):
        body = json.dumps({"error": {"type": "invalid_request", "message": "private upstream text"}}).encode()
        raise web_store.urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(body))

    monkeypatch.setattr(web_store.urllib.request, "urlopen", invalid_request)
    payload, status = web_store.dispatch_telegram_ai_chat(
        user_id, [{"role": "user", "content": "Consulta actual"}],
    )

    assert status == 400
    assert payload == {"ok": False, "error": "ai_provider_request"}
    assert "private upstream text" not in str(payload)
    assert user_id not in web_store._AI_TELEGRAM_PENDING_USERS
