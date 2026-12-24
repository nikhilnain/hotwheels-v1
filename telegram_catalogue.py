import asyncio
import hashlib
import logging
import time
from pathlib import Path

import requests
import catalogue_manager as cm

log = logging.getLogger("hotwheels.telegram")

HERE = Path(__file__).resolve().parent
TELEGRAM_STATE = HERE / "telegram_state.json"
PAGE_SIZE = 10


class TelegramCatalogue:
    def __init__(self, cfg):
        tg = cfg["alerts"]["telegram"]
        self.token = tg["bot_token"]
        self.chat_id = str(tg["chat_id"])
        self.base = f"https://api.telegram.org/bot{self.token}"
        self.offset = 0

        if TELEGRAM_STATE.exists():
            try:
                import json
                self.offset = json.loads(
                    TELEGRAM_STATE.read_text()
                ).get("offset", 0)
            except Exception:
                log.warning("Could not read Telegram update state")

    def api(self, method, data=None):
        response = requests.post(
            f"{self.base}/{method}",
            json=data or {},
            timeout=(10, 35)
        )
        response.raise_for_status()
        result = response.json()

        if not result.get("ok"):
            raise RuntimeError(result.get("description", "Telegram API error"))

        return result.get("result")

    def save_offset(self):
        import json
        tmp = TELEGRAM_STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"offset": self.offset}))
        tmp.replace(TELEGRAM_STATE)

    def products(self, mode="c"):
        items = cm.pending_review() if mode == "r" else cm.get_products()
        return [
            p for p in items
            if p.get("status") != "archived"
        ]

    def keyboard(self, products, page, mode="c", total=None):
        rows = []

        if total is None:
            total = len(self.products(mode))

        for product in products:
            current = product["preference"]
            product_id = hashlib.sha1(
                product["key"].encode("utf-8")
            ).hexdigest()[:12]
            buttons = []

            for status, label in (
                ("W", "WATCH"),
                ("I", "IGNORE"),
                ("U", "UNDECIDED")
            ):
                preference = {
                    "W": "WATCH",
                    "I": "IGNORE",
                    "U": "UNDECIDED"
                }[status]

                selected = current == preference
                buttons.append({
                    "text": ("✓ " if selected else "") + label,
                    "callback_data": f"s:{mode}:{page}:{product_id}:{status}"
                })

            rows.append(buttons)

        if products:
            rows.append([
                {"text": "WATCH PAGE", "callback_data": f"b:{mode}:{page}:W"},
                {"text": "IGNORE PAGE", "callback_data": f"b:{mode}:{page}:I"}
            ])

        navigation = []

        if page > 0:
            navigation.append({
                "text": "← Previous",
                "callback_data": f"p:{mode}:{page - 1}"
            })

        if (page + 1) * PAGE_SIZE < total:
            navigation.append({
                "text": "Next →",
                "callback_data": f"p:{mode}:{page + 1}"
            })

        if navigation:
            rows.append(navigation)

        rows.append([{
            "text": "Finish review" if mode == "r" else "Close catalogue",
            "callback_data": f"f:{mode}"
        }])

        return {"inline_keyboard": rows}

    def render(self, page, mode="c"):
        all_products = self.products(mode)
        total = len(all_products)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(0, min(page, pages - 1))

        selected = all_products[
            page * PAGE_SIZE:(page + 1) * PAGE_SIZE
        ]

        heading = (
            "HOT WHEELS — PENDING REVIEW"
            if mode == "r"
            else "HOT WHEELS CATALOGUE"
        )

        count_label = (
            "products awaiting review"
            if mode == "r"
            else "active products"
        )

        lines = [
            heading,
            f"Page {page + 1}/{pages} | {total} {count_label}",
            "",
            "Select a preference for each product:"
        ]

        for index, product in enumerate(selected, start=page * PAGE_SIZE + 1):
            lines.append(
                f"{index}. {product['name']} — {product['preference']}"
            )

        if not selected:
            lines.append("No products are waiting for review.")

        return (
            "\n".join(lines),
            self.keyboard(selected, page, mode, total),
            page
        )

    async def show_catalogue(
        self, chat_id, page=0, message_id=None, mode="c"
    ):
        text, markup, page = self.render(page, mode)

        if message_id is None:
            await asyncio.to_thread(
                self.api,
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": text,
                    "reply_markup": markup
                }
            )
        else:
            await asyncio.to_thread(
                self.api,
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "text": text,
                    "reply_markup": markup
                }
            )

    async def answer_callback(self, callback_id, message):
        await asyncio.to_thread(
            self.api,
            "answerCallbackQuery",
            {
                "callback_query_id": callback_id,
                "text": message
            }
        )

    def mark_review_notified(self):
        catalogue = cm.load_catalogue()

        for record in catalogue["products"].values():
            if (
                record.get("status") != "archived"
                and record.get("review_pending")
            ):
                record["review_notified"] = True

        cm.save_json(cm.CATALOGUE_FILE, catalogue)

    async def check_new_reviews(self):
        pending = [
            p for p in cm.pending_review()
            if p.get("status") != "archived"
            and not p.get("review_notified")
        ]

        if not pending:
            return

        await self.show_catalogue(
            self.chat_id,
            page=0,
            mode="r"
        )
        self.mark_review_notified()
        log.info("Sent catalogue review prompt for %d pending products",
                 len(pending))

    async def handle_message(self, message):
        chat = message.get("chat", {})
        if str(chat.get("id")) != self.chat_id:
            return

        command = message.get("text", "").split()
        if not command:
            return

        cmd = command[0].split("@")[0].lower()

        if cmd == "/catalogue":
            await self.show_catalogue(self.chat_id, mode="c")

        elif cmd == "/review":
            await self.show_catalogue(self.chat_id, mode="r")

        elif cmd in ("/start", "/help"):
            await asyncio.to_thread(
                self.api,
                "sendMessage",
                {
                    "chat_id": self.chat_id,
                    "text": (
                        "HOT WHEELS STOCK BOT\n\n"
                        "/catalogue - Browse all active products\n"
                        "/review - Review products awaiting your decision\n"
                        "/help - Show these commands"
                    )
                }
            )

    async def handle_callback(self, callback):
        message = callback.get("message", {})
        chat = message.get("chat", {})

        if str(chat.get("id")) != self.chat_id:
            return

        data = callback.get("data", "")
        message_id = message.get("message_id")
        parts = data.split(":")
        notice = "Updated"
        mode = "c"
        page = 0

        try:
            if parts[0] == "s" and len(parts) == 5:
                mode = parts[1]
                page = int(parts[2])
                product_id = parts[3]
                status = parts[4]

                if mode not in ("c", "r"):
                    raise ValueError("Invalid catalogue mode")

                products = self.products(mode)
                matches = [
                    product for product in products
                    if hashlib.sha1(
                        product["key"].encode("utf-8")
                    ).hexdigest()[:12] == product_id
                ]

                if len(matches) != 1:
                    raise ValueError("Product no longer available")

                preference = {
                    "W": "WATCH",
                    "I": "IGNORE",
                    "U": "UNDECIDED"
                }[status]

                cm.set_preference(matches[0]["key"], preference)
                notice = f"Set to {preference}"

            elif parts[0] == "b" and len(parts) == 4:
                mode = parts[1]
                page = int(parts[2])
                status = parts[3]

                if mode not in ("c", "r"):
                    raise ValueError("Invalid catalogue mode")

                preference = {"W": "WATCH", "I": "IGNORE"}[status]

                selected = self.products(mode)[
                    page * PAGE_SIZE:(page + 1) * PAGE_SIZE
                ]

                for product in selected:
                    cm.set_preference(product["key"], preference)

                notice = f"Page set to {preference}"

            elif parts[0] == "p" and len(parts) == 3:
                mode = parts[1]
                page = int(parts[2])

                if mode not in ("c", "r"):
                    raise ValueError("Invalid catalogue mode")

            elif parts[0] == "f" and len(parts) == 2:
                mode = parts[1]

                if mode == "r":
                    keys = [
                        product["key"]
                        for product in self.products("r")
                    ]
                    cm.finish_review(keys=keys)
                    notice = "Review completed"
                elif mode == "c":
                    notice = "Catalogue closed"
                else:
                    raise ValueError("Invalid catalogue mode")

                await self.answer_callback(callback["id"], notice)
                await self.show_catalogue(
                    self.chat_id,
                    page=0,
                    message_id=message_id,
                    mode="c"
                )
                return

            else:
                raise ValueError("Unknown catalogue action")

            await self.answer_callback(callback["id"], notice)
            await self.show_catalogue(
                self.chat_id,
                page=page,
                message_id=message_id,
                mode=mode
            )

        except Exception:
            log.exception("Telegram catalogue callback failed")
            await self.answer_callback(callback["id"], "Action failed")

    async def poll(self):
        result = await asyncio.to_thread(
            self.api,
            "getUpdates",
            {
                "offset": self.offset,
                "timeout": 20,
                "allowed_updates": ["message", "callback_query"]
            }
        )

        for update in result or []:
            self.offset = update["update_id"] + 1

            if "message" in update:
                await self.handle_message(update["message"])

            elif "callback_query" in update:
                await self.handle_callback(update["callback_query"])

            self.save_offset()

    async def run(self):
        log.info("Telegram catalogue controller started")

        while True:
            try:
                await self.check_new_reviews()
                await self.poll()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Telegram controller error")
                await asyncio.sleep(5)


async def run_telegram(cfg):
    controller = TelegramCatalogue(cfg)
    await controller.run()
