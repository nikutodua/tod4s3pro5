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
    password_field = html.split('id="passwordInput"', 1)[1].split(">", 1)[0]
    assert 'minlength="6"' in password_field
    assert "maxlength" not in password_field
    assert "app.js?v=ai-chat-2" in html
    assert "styles.css?v=ai-chat-2" in html
    assert "ToDus S3" not in routes


def test_frontend_uses_authenticated_chat_and_immediate_web_registration():
    source = (WEB / "app.js").read_text(encoding="utf-8")

    for route in ("/api/ai/login", "/api/ai/register", "/api/ai/logout", "/api/ai/chat"):
        assert route in source
    assert "platform: 'web'" in source
    assert "X-Ai-Platform" in source
    assert "X-Ai-Device-Id" in source
    assert "Cuenta creada. ¡Empecemos!" in source
    assert "Solicitar acceso" not in source
    assert "Crear cuenta" in source
    assert "api.notrack.ai" not in source
    assert "sk-notrack-" not in source
