import asyncio
from types import SimpleNamespace

import bot


def _update(text):
    replies = []

    async def reply_text(body, **kwargs):
        replies.append((body, kwargs))

    user = SimpleNamespace(id=812345, is_bot=False, username="usuario")
    message = SimpleNamespace(text=text, reply_text=reply_text)
    update = SimpleNamespace(
        effective_message=message,
        effective_user=user,
        effective_chat=SimpleNamespace(type="private"),
    )
    return update, replies


def _context(user_data=None):
    return SimpleNamespace(
        user_data={} if user_data is None else user_data,
        application=SimpleNamespace(),
    )


def _allow_private_chat(monkeypatch):
    async def membership(_update, _context):
        return True

    monkeypatch.setattr(bot, "is_private_update", lambda _update: True)
    monkeypatch.setattr(bot, "ensure_membership", membership)
    monkeypatch.setattr(bot, "store_open_order_for_user", lambda _user_id: None)
    monkeypatch.setattr(bot, "schedule_data_backup", lambda *_args: None)


def test_plain_cuban_number_is_registered_without_pressing_inline_button(monkeypatch):
    _allow_private_chat(monkeypatch)
    saved = []
    monkeypatch.setattr(bot, "set_user_todus_number", lambda user_id, number: saved.append((user_id, number)) or True)
    update, replies = _update("58449084")
    context = _context()

    asyncio.run(bot.handle_text(update, context))

    assert saved == [(812345, "5358449084")]
    assert len(replies) == 1
    assert "guardado" in replies[0][0].casefold()
    assert not context.user_data.get("awaiting_todus_number")


def test_invalid_number_gets_an_explanation_and_keeps_registration_state(monkeypatch):
    _allow_private_chat(monkeypatch)
    monkeypatch.setattr(bot, "set_user_todus_number", lambda *_args: True)
    update, replies = _update("1234")
    context = _context({"awaiting_todus_number": True})

    asyncio.run(bot.handle_text(update, context))

    assert len(replies) == 1
    assert "inválido" in replies[0][0].casefold()
    assert context.user_data["awaiting_todus_number"] is True


def test_storage_failure_is_reported_instead_of_silently_swallowed(monkeypatch):
    _allow_private_chat(monkeypatch)
    monkeypatch.setattr(bot, "set_user_todus_number", lambda *_args: False)
    update, replies = _update("5358449084")

    asyncio.run(bot.handle_text(update, _context()))

    assert len(replies) == 1
    assert "no se pudo guardar" in replies[0][0].casefold()
