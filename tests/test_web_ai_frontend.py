from pathlib import Path


WEB = Path(__file__).resolve().parents[1] / "web"


def test_homepage_is_an_independent_dark_ai_chat_not_the_old_storefront():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    routes = (WEB / "manus-routes.json").read_text(encoding="utf-8")

    assert "AI Chat · Asistente" in html
    assert "¿Qué tienes" in html
    assert "Planes disponibles" not in html
    assert "ToDus S3" not in html
    assert "Transfermóvil" not in html
    assert "#101010" in css
    assert "conversation-list" in html
    assert "composer" in html
    assert "ToDus S3" not in routes


def test_frontend_uses_authenticated_web_chat_and_approved_account_requests():
    source = (WEB / "app.js").read_text(encoding="utf-8")

    for route in ("/api/ai/login", "/api/ai/register", "/api/ai/logout", "/api/ai/chat"):
        assert route in source
    assert "platform: 'web'" in source
    assert "X-Ai-Platform" in source
    assert "X-Ai-Device-Id" in source
    assert "Solicitud enviada. Espera la aprobación" in source
    assert "api.notrack.ai" not in source
    assert "sk-notrack-" not in source
