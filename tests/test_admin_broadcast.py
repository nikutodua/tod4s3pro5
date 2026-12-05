import asyncio
from types import SimpleNamespace

import bot


def test_delegated_admin_can_start_broadcast_and_apk_announcement(monkeypatch):
    class FakeQuery:
        def __init__(self, data):
            self.data = data
            self.answers = []
            self.edits = []
            self.message = SimpleNamespace(edit_text=self._edit_text)

        async def answer(self, *args, **kwargs):
            self.answers.append((args, kwargs))

        async def _edit_text(self, text, **kwargs):
            self.edits.append((text, kwargs))

    async def run_action(callback_data):
        query = FakeQuery(callback_data)
        context = SimpleNamespace(user_data={})
        update = SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=12345),
            effective_chat=SimpleNamespace(type="private"),
        )
        await bot.button_callback(update, context)
        return query, context

    monkeypatch.setattr(bot, "is_private_update", lambda _update: True)
    monkeypatch.setattr(bot, "is_user_blocked", lambda _user_id: False)
    monkeypatch.setattr(bot, "register_user", lambda _user: None)
    monkeypatch.setattr(bot, "is_admin", lambda _user_id: True)
    monkeypatch.setattr(bot, "is_owner", lambda _user_id: False)

    broadcast_query, broadcast_context = asyncio.run(run_action("admin:broadcast:users"))
    assert broadcast_context.user_data["admin_state"] == {
        "step": "broadcast_text", "destination": "users"
    }
    assert "Acción solo para el administrador" not in str(broadcast_query.answers)

    apk_query, apk_context = asyncio.run(run_action("admin:apk_announcement:start"))
    assert apk_context.user_data["admin_state"] == {"step": "apk_title"}
    assert "Acción solo para el administrador" not in str(apk_query.answers)


def test_broadcast_button_url_validation():
    assert bot.valid_broadcast_button_url("https://example.org/download?source=bot")
    assert bot.valid_broadcast_button_url("http://t.me/example")
    assert not bot.valid_broadcast_button_url("javascript:alert(1)")
    assert not bot.valid_broadcast_button_url("https://user:secret@example.org")
    assert not bot.valid_broadcast_button_url("https://example.org:99999")
    assert not bot.valid_broadcast_button_url("https://example.org/a b")


def test_broadcast_sends_text_optional_button_photo_and_document_to_users_and_channel(monkeypatch):
    calls = []

    class FakeBot:
        def __init__(self, fail_channel=False):
            self.fail_channel = fail_channel

        def _record(self, kind, kwargs):
            if self.fail_channel and kwargs.get("chat_id") == bot.GLOBAL_BROADCAST_CHANNEL:
                raise RuntimeError("bot is not allowed to post")
            calls.append((kind, kwargs))

        async def send_message(self, **kwargs):
            self._record("message", kwargs)

        async def send_photo(self, **kwargs):
            self._record("photo", kwargs)

        async def send_document(self, **kwargs):
            self._record("document", kwargs)

        async def send_video(self, **kwargs):
            self._record("video", kwargs)

    monkeypatch.setattr(bot, "registered_user_ids", lambda: [101])
    telegram_bot = FakeBot()

    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        "Anuncio de prueba <seguro> & texto",
        button_label="Abrir enlace",
        button_url="https://example.org/app",
    ))
    assert result == (1, 1, 0, True)
    assert [kind for kind, _ in calls] == ["message", "message"]
    by_chat = {kwargs["chat_id"]: kwargs for _, kwargs in calls}
    for chat_id in (101, bot.GLOBAL_BROADCAST_CHANNEL):
        message = by_chat[chat_id]
        assert message["parse_mode"] is None
        assert "Anuncio de prueba <seguro> & texto" in message["text"]
        assert "📢 Mensaje del administrador" not in message["text"]
        assert message["reply_markup"].inline_keyboard[0][0].url == "https://example.org/app"
    calls.clear()

    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        "Anuncio con foto",
        media_type="photo",
        media_file_id="telegram-photo-file-id",
    ))
    assert result == (1, 1, 0, True)
    assert [kind for kind, _ in calls] == ["photo", "photo"]
    assert {kwargs["chat_id"] for _, kwargs in calls} == {101, bot.GLOBAL_BROADCAST_CHANNEL}
    assert all(kwargs["photo"] == "telegram-photo-file-id" for _, kwargs in calls)
    assert all("Anuncio con foto" in kwargs["caption"] for _, kwargs in calls)
    assert all(kwargs["parse_mode"] is None for _, kwargs in calls)
    calls.clear()

    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        "Anuncio con APK",
        media_type="document",
        media_file_id="telegram-apk-file-id",
    ))
    assert result == (1, 1, 0, True)
    assert [kind for kind, _ in calls] == ["document", "document"]
    assert {kwargs["chat_id"] for _, kwargs in calls} == {101, bot.GLOBAL_BROADCAST_CHANNEL}
    assert all(kwargs["document"] == "telegram-apk-file-id" for _, kwargs in calls)
    assert all("Anuncio con APK" in kwargs["caption"] for _, kwargs in calls)
    assert all(kwargs["parse_mode"] is None for _, kwargs in calls)
    calls.clear()

    buttons = [
        {"label": "Web", "url": "https://example.org"},
        {"label": "Ayuda", "url": "https://example.org/help"},
        {"label": "Canal", "url": "https://t.me/example"},
    ]
    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        "Anuncio con vídeo y botones",
        media_type="video",
        media_file_id="telegram-video-file-id",
        buttons=buttons,
    ))
    assert result == (1, 1, 0, True)
    assert [kind for kind, _ in calls] == ["video", "video"]
    for _, kwargs in calls:
        assert kwargs["video"] == "telegram-video-file-id"
        rows = kwargs["reply_markup"].inline_keyboard
        assert len(rows) == 3
        assert [row[0].url for row in rows] == [item["url"] for item in buttons]
    calls.clear()

    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        "No deben aparecer cuatro botones",
        buttons=buttons + [{"label": "Extra", "url": "https://example.org/extra"}],
    ))
    assert result == (1, 1, 0, True)
    for _, kwargs in calls:
        assert len(kwargs["reply_markup"].inline_keyboard) == 3
    calls.clear()

    long_body = "x" * 1100
    result = asyncio.run(bot.broadcast_admin_message(
        telegram_bot,
        long_body,
        media_type="photo",
        media_file_id="telegram-photo-file-id",
    ))
    assert result == (1, 1, 0, True)
    assert [kind for kind, _ in calls] == ["message", "photo", "message", "photo"]
    assert [kwargs["chat_id"] for _, kwargs in calls] == [
        101, 101, bot.GLOBAL_BROADCAST_CHANNEL, bot.GLOBAL_BROADCAST_CHANNEL
    ]
    assert long_body in calls[0][1]["text"]
    assert calls[1][1]["photo"] == "telegram-photo-file-id"
    assert long_body in calls[2][1]["text"]
    assert calls[3][1]["photo"] == "telegram-photo-file-id"


def test_channel_permission_failure_does_not_mark_user_delivery_as_failed(monkeypatch):
    calls = []

    class FakeBot:
        async def send_message(self, **kwargs):
            if kwargs["chat_id"] == bot.GLOBAL_BROADCAST_CHANNEL:
                raise RuntimeError("bot is not an admin")
            calls.append(kwargs)

    monkeypatch.setattr(bot, "registered_user_ids", lambda: [101])
    result = asyncio.run(bot.broadcast_admin_message(FakeBot(), "Prueba"))

    assert result == (1, 1, 0, False)
    assert len(calls) == 1
    assert calls[0]["chat_id"] == 101


def test_channel_only_broadcast_does_not_fetch_or_message_registered_users(monkeypatch):
    calls = []

    def unexpected_users_lookup():
        raise AssertionError("channel-only mode must not fetch user recipients")

    class FakeBot:
        async def send_message(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(bot, "registered_user_ids", unexpected_users_lookup)
    result = asyncio.run(bot.broadcast_admin_message(FakeBot(), "Solo canal", include_users=False))

    assert result == (0, 0, 0, True)
    assert len(calls) == 1
    assert calls[0]["chat_id"] == bot.GLOBAL_BROADCAST_CHANNEL


def test_delegated_admin_can_manage_store_and_delete_apk_announcement(monkeypatch):
    class FakeQuery:
        def __init__(self, data):
            self.data = data
            self.answers = []
            self.edits = []
            self.message = SimpleNamespace(edit_text=self._edit_text)

        async def answer(self, *args, **kwargs):
            self.answers.append((args, kwargs))

        async def _edit_text(self, text, **kwargs):
            self.edits.append((text, kwargs))

    async def run_action(callback_data):
        query = FakeQuery(callback_data)
        context = SimpleNamespace(
            user_data={}, bot=SimpleNamespace(),
            application=SimpleNamespace(bot_data={}),
        )
        update = SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=12345),
            effective_chat=SimpleNamespace(type="private"),
        )
        await bot.button_callback(update, context)
        return query, context

    monkeypatch.setattr(bot, "is_private_update", lambda _update: True)
    monkeypatch.setattr(bot, "is_user_blocked", lambda _user_id: False)
    monkeypatch.setattr(bot, "register_user", lambda _user: None)
    monkeypatch.setattr(bot, "is_admin", lambda _user_id: True)
    monkeypatch.setattr(bot, "is_owner", lambda _user_id: False)
    async def membership_ok(*_args, **_kwargs):
        return True
    monkeypatch.setattr(bot, "user_has_required_memberships", membership_ok)

    add_query, add_context = asyncio.run(run_action("admin:store:add"))
    assert add_context.user_data["admin_state"] == {"step": "store_file"}
    assert not any("solo para" in str(answer).lower() for answer in add_query.answers)

    monkeypatch.setattr(bot, "store_archive_product", lambda product_id: product_id == "f123456789ab")
    monkeypatch.setattr(bot, "store_admin_products_keyboard", lambda: bot.InlineKeyboardMarkup([]))
    remove_query, _ = asyncio.run(run_action("admin:store:archive:f123456789ab"))
    assert not any("sin acceso" in str(answer).lower() for answer in remove_query.answers)
    assert any("Producto retirado" in str(answer) for answer in remove_query.answers)

    monkeypatch.setattr(bot.sync_api, "delete_app_announcement", lambda _announcement_id: True)
    monkeypatch.setattr(bot.sync_api, "app_announcements_for_admin", lambda: [])
    delete_query, _ = asyncio.run(run_action("admin:apk_delete:apk_abcdefgh"))
    assert any("Anuncio eliminado" in str(answer) for answer in delete_query.answers)
