import asyncio
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import bot


def _use_store_files(monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "STORE_DATA_FILE", str(tmp_path / "store.json"))
    monkeypatch.setattr(bot, "USERS_DATA_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(bot, "PLAN_DATA_FILE", str(tmp_path / "plans.json"))
    monkeypatch.setattr(bot, "ADMIN_AUDIT_FILE", str(tmp_path / "admin_audit.json"))


def _buttons(markup):
    return [button for row in markup.inline_keyboard for button in row]


def test_store_catalog_combines_premium_and_uploaded_files_with_dual_prices(monkeypatch, tmp_path):
    _use_store_files(monkeypatch, tmp_path)
    product_id = bot.store_create_product("telegram-file-id", "book.pdf", "Guía digital", 250, 40)
    bot.store_set_premium_referral_price(15, 75)

    catalog = bot.store_catalog()
    premium = next(item for item in catalog if item["id"] == "premium-15")
    product = next(item for item in catalog if item["id"] == product_id)
    text = bot.store_text()
    keyboard = bot.store_keyboard(123)
    labels = [button.text for button in _buttons(keyboard)]

    assert premium["price_cup"] == 250
    assert premium["referral_price"] == 75
    assert product["price_cup"] == 250
    assert product["referral_price"] == 40
    assert "Premium · 15 días" not in text
    assert "Guía digital" not in text
    assert "Página" not in text
    assert any("Premium · 15 días" in label and "250 CUP" in label for label in labels)
    assert any("Guía digital" in label and "250 CUP" in label and "40$" in label for label in labels)


def test_store_pagination_uses_buttons_without_page_counter(monkeypatch, tmp_path):
    _use_store_files(monkeypatch, tmp_path)
    for number in range(6):
        bot.store_create_product(f"file-{number}", f"item-{number}.zip", f"Item {number}", 20, 0)

    first_page = bot.store_keyboard(123, 0)
    last_page = bot.store_keyboard(123, 1)
    first_callbacks = [button.callback_data for button in _buttons(first_page)]
    last_callbacks = [button.callback_data for button in _buttons(last_page)]

    assert "store:page:1" in first_callbacks
    assert "store:page:0" in last_callbacks
    assert "Página" not in bot.store_text(0)
    assert "Página" not in bot.store_text(1)


def test_store_item_shows_both_payment_choices(monkeypatch, tmp_path):
    _use_store_files(monkeypatch, tmp_path)
    product_id = bot.store_create_product("telegram-file-id", "asset.zip", "Pack", 99, 12)

    callbacks = [button.callback_data for button in _buttons(bot.store_item_keyboard(bot.store_get_item(product_id)))]

    assert f"store:cash:{product_id}" in callbacks
    assert f"store:redeem:{product_id}" in callbacks


def test_referral_redemption_debits_balance_records_order_and_delivers_file(monkeypatch, tmp_path):
    _use_store_files(monkeypatch, tmp_path)
    user_id = 987654
    bot._save_json(bot.USERS_DATA_FILE, {"users": {str(user_id): {"balance": 80}}})
    product_id = bot.store_create_product("telegram-file-id", "guide.pdf", "Guía", 200, 30)

    ok, reason, order, balance = bot.store_redeem_with_balance(user_id, product_id, "Ana", "ana")

    assert (ok, reason, balance) == (True, "ok", 50)
    assert bot.get_user_balance(user_id) == 50
    assert order["amount_referral"] == 30
    assert order["status"] == "processing"
    assert order["buyer_name"] == "Ana"

    mock_bot = SimpleNamespace(send_document=AsyncMock(), send_message=AsyncMock())
    success, message = asyncio.run(bot.deliver_store_order(mock_bot, order))

    assert success
    assert "entregado" in message
    mock_bot.send_document.assert_awaited_once()
    delivered = bot.store_order(order["id"])
    assert delivered["status"] == "delivered"
    assert delivered["method"] == "saldo de referidos"
    assert mock_bot.send_message.await_count >= 1


def test_cash_order_records_buyer_item_method_amount_and_status(monkeypatch, tmp_path):
    _use_store_files(monkeypatch, tmp_path)
    product_id = bot.store_create_product("telegram-file-id", "movie.mp4", "Vídeo", 300, 50)

    order = bot.store_create_cash_order(321, product_id, "Luis", "luis")
    order = bot.store_update_order(order["id"], method="Transfermóvil", status="receipt_received")
    notice = bot.store_order_notice_text(order)

    assert order["user_id"] == 321
    assert order["item"]["title"] == "Vídeo"
    assert order["amount_cup"] == 300
    assert order["amount_referral"] == 0
    assert order["method"] == "Transfermóvil"
    assert order["status"] == "receipt_received"
    assert "300 CUP" in notice
    assert "Transfermóvil" in notice
    assert "<code>321</code>" in notice


def test_main_and_full_menu_replace_help_button_with_store():
    main = [button for button in _buttons(bot.main_keyboard(456))]
    full = [button for button in _buttons(bot.all_menu_keyboard())]

    assert any(button.callback_data == "store:open" and "Tienda" in button.text for button in main)
    assert any(button.callback_data == "store:open" for button in full)
    assert not any(button.callback_data == "help:0" for button in main + full)


class StoreHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def test_admin_upload_form_saves_both_prices(self):
        admin_check = lambda user_id: user_id == 12345
        with tempfile.TemporaryDirectory() as directory, patch.multiple(
            bot,
            STORE_DATA_FILE=f"{directory}/store.json",
            USERS_DATA_FILE=f"{directory}/users.json",
            PLAN_DATA_FILE=f"{directory}/plans.json",
            ADMIN_AUDIT_FILE=f"{directory}/audit.json",
            is_admin=admin_check,
            is_owner=lambda _user_id: False,
            ensure_membership=AsyncMock(return_value=True),
        ), patch("bot.schedule_data_backup") as backup:
            user = SimpleNamespace(id=12345, full_name="Admin delegado", first_name="Admin", username="admin")
            chat = SimpleNamespace(type="private")
            message = SimpleNamespace(
                document=SimpleNamespace(file_id="tg-file", file_name="input.pdf", file_size=1024),
                photo=None, chat_id=user.id, message_id=1, reply_text=AsyncMock(), text="",
            )
            update = SimpleNamespace(effective_user=user, effective_chat=chat, effective_message=message)
            context = SimpleNamespace(user_data={"admin_state": {"step": "store_file"}},
                                      application=SimpleNamespace(bot_data={}), bot=SimpleNamespace())

            await bot.handle_media(update, context)
            self.assertEqual(context.user_data["admin_state"]["step"], "store_name")
            for value in ("Guía", "250", "40"):
                message.text = value
                await bot.handle_text(update, context)

            item = next(item for item in bot.store_catalog() if item["title"] == "Guía")
            self.assertEqual((item["price_cup"], item["referral_price"]), (250, 40))
            self.assertIsNone(context.user_data.get("admin_state"))
            backup.assert_called_once()

    async def test_cash_receipt_is_recorded_and_privately_notified_to_admins(self):
        with tempfile.TemporaryDirectory() as directory, patch.multiple(
            bot,
            STORE_DATA_FILE=f"{directory}/store.json",
            USERS_DATA_FILE=f"{directory}/users.json",
            PLAN_DATA_FILE=f"{directory}/plans.json",
        ):
            product_id = bot.store_create_product("tg-product", "book.pdf", "Libro", 100, 20)
            order = bot.store_create_cash_order(7654321, product_id, "Cliente", "cliente")
            bot.store_update_order(order["id"], method="Transfermóvil", status="awaiting_receipt")
            user = SimpleNamespace(id=7654321, full_name="Cliente", first_name="Cliente", username="cliente")
            chat = SimpleNamespace(type="private")
            message = SimpleNamespace(
                photo=[SimpleNamespace(file_id="receipt-id")], document=None,
                chat_id=user.id, message_id=8, reply_text=AsyncMock(),
            )
            update = SimpleNamespace(effective_user=user, effective_chat=chat, effective_message=message)
            mock_bot = SimpleNamespace(send_message=AsyncMock(), copy_message=AsyncMock())
            context = SimpleNamespace(user_data={}, bot=mock_bot, application=SimpleNamespace(bot_data={}))

            await bot.handle_media(update, context)

            saved = bot.store_order(order["id"])
            self.assertEqual(saved["status"], "receipt_received")
            self.assertEqual(saved["receipt_file_id"], "receipt-id")
            mock_bot.send_message.assert_awaited()
            mock_bot.copy_message.assert_awaited()
            message.reply_text.assert_awaited_once()
