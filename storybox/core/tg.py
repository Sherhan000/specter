"""Telegram через Telethon (твой собственный аккаунт): вход, публикация историй,
архив историй, зрители и реакции. Telethon работает в отдельном потоке asyncio."""
import asyncio
import platform
import threading
import time
import traceback

from telethon import TelegramClient, errors, functions, types, utils

from . import config, db, editor
from .config import UserError


def _reaction(r):
    if isinstance(r, types.ReactionEmoji):
        return r.emoticon
    if isinstance(r, (types.ReactionCustomEmoji, types.ReactionPaid)):
        return "⭐"
    return ""


def _rpc_message(e):
    name = (getattr(e, "message", "") or type(e).__name__).upper()
    known = {
        "PREMIUM_ACCOUNT_REQUIRED": "Для этого нужен Telegram Premium (например, срок не 24 часа).",
        "STORIES_TOO_MUCH": "Лимит историй на сегодня исчерпан.",
        "STORY_PERIOD_INVALID": "Такой срок истории недоступен.",
        "BOOSTS_REQUIRED": "Каналу нужны бусты, чтобы публиковать истории.",
        "CHAT_ADMIN_REQUIRED": "Нужны права админа в этом канале.",
        "MEDIA_FILE_INVALID": "Telegram не принял файл. Включи «Подготовить для сторис».",
        "MEDIA_VIDEO_STORY_MISSING": "Telegram не принял видео. Включи «Подготовить для сторис».",
        "MEDIA_EMPTY": "Telegram не принял файл. Включи «Подготовить для сторис».",
        "STORY_ID_INVALID": "Telegram больше не показывает данные этой истории.",
    }
    for k, v in known.items():
        if k in name:
            return v
    return f"Ошибка Telegram: {name}"


class Telegram:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True, name="telegram").start()
        self.client = None
        self._key = None
        self._me = None
        self._phone = None
        self._code_hash = None
        self._items = {}  # (peer, story_id) -> StoryItem
        self._auto = None

    # ---------- служебное ----------

    def call(self, coro, timeout=1800):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    async def _client(self, need_auth=True):
        s = config.load()
        api_id, api_hash = str(s.get("api_id") or "").strip(), str(s.get("api_hash") or "").strip()
        if not api_id.isdigit() or not api_hash:
            raise UserError("Сначала впиши api_id и api_hash в Настройках (их дают на my.telegram.org)")
        if self.client and self._key != (api_id, api_hash):
            await self.client.disconnect()
            self.client = None
        if self.client is None:
            self.client = TelegramClient(
                str(config.SESSION_FILE), int(api_id), api_hash,
                device_model="StoryBox (локально)", system_version=platform.system(),
                app_version="1.0", receive_updates=False, connection_retries=2, timeout=15)
            self._key = (api_id, api_hash)
        try:
            if not self.client.is_connected():
                await asyncio.wait_for(self.client.connect(), 25)
            authorized = await asyncio.wait_for(self.client.is_user_authorized(), 25)
        except Exception as e:  # noqa: BLE001 — любая сетевая ошибка: начать заново в следующий раз
            client, self.client = self.client, None
            try:
                await asyncio.wait_for(client.disconnect(), 5)
            except Exception:  # noqa: BLE001
                pass
            raise UserError("Нет связи с Telegram. Проверь интернет и попробуй снова.") from e
        if need_auth and not authorized:
            raise UserError("Сначала войди в Telegram в Настройках")
        return self.client

    async def _peer(self, c, peer_id):
        if peer_id in (None, "", "me"):
            return types.InputPeerSelf()
        try:
            return await c.get_input_entity(types.PeerChannel(int(peer_id)))
        except ValueError:
            await self._peers()  # подтянуть каналы в кеш и попробовать снова
            return await c.get_input_entity(types.PeerChannel(int(peer_id)))

    @staticmethod
    def _key_of(peer_id):
        return "me" if peer_id in (None, "", "me") else str(peer_id)

    # ---------- вход ----------

    async def _status(self):
        s = config.load()
        if not str(s.get("api_id") or "").strip() or not s.get("api_hash"):
            return {"configured": False, "authorized": False}
        try:
            c = await self._client(need_auth=False)
            if not await c.is_user_authorized():
                return {"configured": True, "authorized": False, "code_sent": bool(self._code_hash)}
            if self._me is None:
                self._me = await c.get_me()
            self._start_auto()
        except UserError as e:
            return {"configured": True, "authorized": False, "error": str(e)}
        me = self._me
        return {"configured": True, "authorized": True,
                "me": {"id": me.id, "name": utils.get_display_name(me), "username": me.username or "",
                       "premium": bool(me.premium)}}

    async def _send_code(self, phone):
        c = await self._client(need_auth=False)
        phone = "".join(ch for ch in (phone or "") if ch.isdigit() or ch == "+")
        try:
            r = await c.send_code_request(phone)
        except errors.PhoneNumberInvalidError as e:
            raise UserError("Неверный номер. Пиши с кодом страны, например +7 900 000 00 00") from e
        except errors.FloodWaitError as e:
            raise UserError(f"Telegram просит подождать {e.seconds} сек.") from e
        except errors.RPCError as e:
            raise UserError(_rpc_message(e)) from e
        self._phone, self._code_hash = phone, r.phone_code_hash
        return {"ok": True}

    async def _sign_in(self, code):
        c = await self._client(need_auth=False)
        if not self._code_hash:
            raise UserError("Сначала запроси код")
        try:
            await c.sign_in(self._phone, (code or "").strip(), phone_code_hash=self._code_hash)
        except errors.SessionPasswordNeededError:
            return {"need_password": True}
        except errors.PhoneCodeInvalidError as e:
            raise UserError("Неверный код") from e
        except errors.PhoneCodeExpiredError as e:
            raise UserError("Код устарел, запроси новый") from e
        self._code_hash = None
        return {"ok": True}

    async def _password(self, password):
        c = await self._client(need_auth=False)
        try:
            await c.sign_in(password=password)
        except errors.PasswordHashInvalidError as e:
            raise UserError("Неверный облачный пароль") from e
        self._code_hash = None
        return {"ok": True}

    async def _logout(self):
        c = await self._client(need_auth=False)
        await c.log_out()
        self.client, self._me = None, None
        return {"ok": True}

    # ---------- куда публиковать ----------

    async def _peers(self):
        c = await self._client()
        out = [{"id": "me", "title": "Мой профиль"}]
        try:
            r = await c(functions.stories.GetChatsToSendRequest())
            out += [{"id": str(ch.id), "title": ch.title} for ch in r.chats]
        except errors.RPCError:
            pass
        return out

    # ---------- публикация ----------

    async def _publish(self, job, path, caption, privacy, period_h, pinned, peer_id, noforwards, base=0):
        c = await self._client()
        info = editor.probe(path)
        peer = await self._peer(c, peer_id)

        def cb(sent, total):
            job(base + sent * (95 - base) / max(total, 1), "Загружаю в Telegram...")

        f = await c.upload_file(str(path), progress_callback=cb)
        if info["kind"] == "image":
            media = types.InputMediaUploadedPhoto(file=f)
        else:
            media = types.InputMediaUploadedDocument(
                file=f, mime_type="video/mp4", nosound_video=not info["has_audio"],
                attributes=[types.DocumentAttributeVideo(
                    duration=float(info["duration"]), w=info["width"], h=info["height"],
                    supports_streaming=True, nosound=not info["has_audio"])])
        if self._key_of(peer_id) != "me":
            privacy = "all"  # у каналов истории всегда публичные
        rules = {
            "contacts": [types.InputPrivacyValueAllowContacts()],
            "close": [types.InputPrivacyValueAllowCloseFriends()],
        }.get(privacy, [types.InputPrivacyValueAllowAll()])
        period = int(period_h or 24) * 3600
        job(96, "Публикую...")
        try:
            res = await c(functions.stories.SendStoryRequest(
                peer=peer, media=media, privacy_rules=rules, caption=caption or None,
                period=None if period == 86400 else period, pinned=bool(pinned),
                noforwards=bool(noforwards)))
        except errors.RPCError as e:
            raise UserError(_rpc_message(e)) from e
        story_id = None
        for u in getattr(res, "updates", []) or []:
            if isinstance(u, types.UpdateStory) and isinstance(u.story, types.StoryItem):
                story_id = u.story.id
        return {"ok": True, "story_id": story_id}

    # ---------- истории ----------

    def _story_dict(self, it):
        v = it.views
        exp = it.expire_date.timestamp() if it.expire_date else 0
        return {
            "id": it.id,
            "date": int(it.date.timestamp()) if it.date else 0,
            "expire": int(exp),
            "active": exp > time.time(),
            "caption": it.caption or "",
            "kind": "video" if isinstance(it.media, types.MessageMediaDocument) else "photo",
            "pinned": bool(it.pinned),
            "privacy": ("close" if it.close_friends else "contacts" if it.contacts
                        else "selected" if it.selected_contacts else "all"),
            "views": (v.views_count or 0) if v else 0,
            "reactions_count": (v.reactions_count or 0) if v else 0,
            "forwards": (v.forwards_count or 0) if v else 0,
            "reactions": [{"emoji": _reaction(rc.reaction), "count": rc.count}
                          for rc in ((v.reactions or []) if v else [])],
        }

    async def _stories(self, peer_id):
        c = await self._client()
        peer = await self._peer(c, peer_id)
        key = self._key_of(peer_id)
        items = {}
        try:
            r = await c(functions.stories.GetPeerStoriesRequest(peer=peer))
            for it in r.stories.stories:
                items[it.id] = it
        except errors.RPCError as e:
            raise UserError(_rpc_message(e)) from e
        for req in (functions.stories.GetStoriesArchiveRequest, functions.stories.GetPinnedStoriesRequest):
            offset = 0
            while True:
                try:
                    r = await c(req(peer=peer, offset_id=offset, limit=100))
                except errors.RPCError:
                    break  # нет прав на архив (чужой канал) — не страшно
                for it in r.stories:
                    if not isinstance(items.get(it.id), types.StoryItem):
                        items[it.id] = it
                if len(r.stories) < 100:
                    break
                offset = r.stories[-1].id
        skipped = [i for i, it in items.items() if not isinstance(it, types.StoryItem)
                   and not isinstance(it, types.StoryItemDeleted)]
        for i in range(0, len(skipped), 100):
            r = await c(functions.stories.GetStoriesByIDRequest(peer=peer, id=skipped[i:i + 100]))
            for it in r.stories:
                items[it.id] = it
        stories = [it for it in items.values() if isinstance(it, types.StoryItem)]
        no_views = [it.id for it in stories if it.views is None]
        if no_views:
            try:
                for i in range(0, len(no_views), 100):
                    r = await c(functions.stories.GetStoriesViewsRequest(peer=peer, id=no_views[i:i + 100]))
                    for sid, v in zip(no_views[i:i + 100], r.views):
                        items[sid].views = v
            except errors.RPCError:
                pass
        result = []
        for it in stories:
            self._items[(key, it.id)] = it
            result.append(self._story_dict(it))
        result.sort(key=lambda s: -s["date"])
        db.save_stories(key, result)
        return result

    async def _item(self, c, peer_id, story_id):
        key = self._key_of(peer_id)
        it = self._items.get((key, story_id))
        if it is None:
            r = await c(functions.stories.GetStoriesByIDRequest(peer=await self._peer(c, peer_id), id=[story_id]))
            for x in r.stories:
                if isinstance(x, types.StoryItem):
                    self._items[(key, x.id)] = x
            it = self._items.get((key, story_id))
        if it is None:
            raise UserError("История не найдена (возможно, удалена)")
        return it

    async def _thumb(self, peer_id, story_id):
        out = config.THUMBS / f"story_{self._key_of(peer_id)}_{story_id}.jpg"
        if out.exists():
            return out
        c = await self._client()
        it = await self._item(c, peer_id, story_id)
        thumb = -1
        if isinstance(it.media, types.MessageMediaPhoto) and it.media.photo:
            sizes = [s for s in it.media.photo.sizes
                     if isinstance(s, (types.PhotoSize, types.PhotoSizeProgressive)) and s.w >= 300]
            if sizes:
                thumb = min(sizes, key=lambda s: s.w)
        try:
            await c.download_media(it.media, file=str(out), thumb=thumb)
        except (errors.RPCError, TypeError, ValueError):
            return None
        return out if out.exists() else None

    async def _download(self, job, peer_id, ids):
        c = await self._client()
        key = self._key_of(peer_id)
        files = []
        for n, sid in enumerate(ids):
            it = await self._item(c, peer_id, int(sid))
            ext = ".mp4" if isinstance(it.media, types.MessageMediaDocument) else ".jpg"
            stamp = it.date.astimezone().strftime("%Y-%m-%d_%H-%M") if it.date else "x"
            out = config.FOLDERS["stories"] / f"story_{key}_{stamp}_{it.id}{ext}"
            if not out.exists():
                def cb(got, total, n=n):
                    job((n + got / max(total, 1)) * 100 / len(ids), f"Скачиваю {n + 1} из {len(ids)}...")
                await c.download_media(it.media, file=str(out), progress_callback=cb)
            files.append(config.rel_path(out))
        return {"files": files}

    # ---------- зрители ----------

    async def _fetch_viewers(self, c, peer_id, story_id):
        peer = await self._peer(c, peer_id)
        rows, offset = [], ""
        while True:
            r = await c(functions.stories.GetStoryViewsListRequest(
                peer=peer, id=int(story_id), offset=offset, limit=100))
            users = {u.id: u for u in r.users}
            for v in r.views:
                if isinstance(v, types.StoryView):
                    u = users.get(v.user_id)
                    rows.append({
                        "user_id": v.user_id,
                        "name": utils.get_display_name(u) if u else str(v.user_id),
                        "username": (getattr(u, "username", None) or "") if u else "",
                        "date": int(v.date.timestamp()) if v.date else 0,
                        "reaction": _reaction(v.reaction) if v.reaction else "",
                    })
            if not r.next_offset or not r.views or len(rows) >= 10000:
                break
            offset = r.next_offset
        db.save_viewers(self._key_of(peer_id), int(story_id), rows)
        return rows

    async def _viewers(self, peer_id, story_id):
        c = await self._client()
        note = ""
        try:
            await self._fetch_viewers(c, peer_id, story_id)
        except errors.RPCError as e:
            note = _rpc_message(e) + " Показываю то, что сохранено раньше."
        return {"viewers": db.get_viewers(self._key_of(peer_id), int(story_id)), "note": note}

    async def _refresh(self, job, peer_id):
        job(2, "Загружаю истории...")
        stories = await self._stories(peer_id)
        c = await self._client()
        premium = bool(self._me and self._me.premium)
        now = time.time()
        # без Premium Telegram отдаёт зрителей, пока история активна и ещё 24 часа после
        cand = [s for s in stories if s["views"] > 0 and (premium or s["expire"] > now - 86400)][:60]
        for i, s in enumerate(cand):
            job(5 + i * 93 / max(len(cand), 1), f"Собираю зрителей: история {i + 1} из {len(cand)}")
            try:
                await self._fetch_viewers(c, peer_id, s["id"])
            except errors.RPCError:
                pass
            await asyncio.sleep(0.3)
        return db.analytics(self._key_of(peer_id))

    def _start_auto(self):
        if self._auto is None:
            self._auto = asyncio.ensure_future(self._auto_loop())

    async def _auto_loop(self):
        """Пока программа открыта, раз в N минут сохраняет зрителей свежих историй."""
        await asyncio.sleep(15)
        while True:
            mins = int(config.load().get("auto_refresh_min") or 0)
            if mins > 0:
                try:
                    c = await self._client()
                    stories = await self._stories("me")
                    now = time.time()
                    for s in stories:
                        if s["views"] > 0 and s["expire"] > now - 86400:
                            await self._fetch_viewers(c, "me", s["id"])
                            await asyncio.sleep(0.5)
                except UserError:
                    pass
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
            await asyncio.sleep(max(5, mins or 30) * 60)

    # ---------- синхронные обёртки для Flask ----------

    def status(self):
        return self.call(self._status(), 60)

    def send_code(self, phone):
        return self.call(self._send_code(phone), 120)

    def sign_in(self, code):
        return self.call(self._sign_in(code), 120)

    def password(self, pw):
        return self.call(self._password(pw), 120)

    def logout(self):
        return self.call(self._logout(), 60)

    def peers(self):
        return self.call(self._peers(), 120)

    def stories(self, peer_id):
        return self.call(self._stories(peer_id), 600)

    def thumb(self, peer_id, story_id):
        return self.call(self._thumb(peer_id, story_id), 120)

    def viewers(self, peer_id, story_id):
        return self.call(self._viewers(peer_id, story_id), 300)

    def publish(self, job, path, **kw):
        return self.call(self._publish(job, path, **kw))

    def download(self, job, peer_id, ids):
        return self.call(self._download(job, peer_id, ids))

    def refresh(self, job, peer_id):
        return self.call(self._refresh(job, peer_id))

    def analytics(self, peer_id):
        return db.analytics(self._key_of(peer_id))
