"""Hukuk 100 planlı yayıncı — GitHub Actions'ta her gün 10:00 / 15:00 / 20:00 (TSİ) çalışır.

takvim/manifest.json içinden o anki zaman dilimine düşen gönderiyi bulur, anahtarı tanımlı olan
platformlarda paylaşır ve sonucu state/published.json dosyasına yazar (aynı gönderi iki kez paylaşılmaz).

Platformlar anahtarları varsa kendiliğinden açılır:
  X         : X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET
  Instagram : IG_USER_ID, IG_ACCESS_TOKEN  (+ MEDIA_BASE_URL: görsellerin herkese açık kök adresi)
  TikTok    : TIKTOK_ACCESS_TOKEN (+ MEDIA_BASE_URL; alan adı TikTok'ta doğrulanmış olmalı)
DRY_RUN=1 iken hiçbir platforma istek atılmaz, yalnızca ne yapılacağı yazılır.

NOT: API istemcileri resmî dokümantasyona göre yazıldı ancak gerçek anahtarlarla henüz denenmedi.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("Europe/Istanbul")
MANIFEST = ROOT / "takvim" / "manifest.json"
STATE = ROOT / "state" / "published.json"
WINDOW = timedelta(hours=int(os.getenv("SLOT_WINDOW_HOURS", "4")))  # Actions gecikmelerine tolerans
BANNED = ("avukatınız", "hukuk bürosu", "müvekkil", "danışmanlık hizmeti", "kesin kazan")
DRY_RUN = os.getenv("DRY_RUN", "0") == "1"


def log(msg: str) -> None:
    print(f"[{datetime.now(TZ):%Y-%m-%d %H:%M}] {msg}", flush=True)


def load_json(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def due_items(now: datetime, manifest: list[dict], state: dict) -> list[dict]:
    """Zamanı gelmiş (now - WINDOW, now] aralığındaki ve henüz tüm platformlarda paylaşılmamış gönderiler."""
    out = []
    for it in manifest:
        at = datetime.fromisoformat(f"{it['date']}T{it['time']}").replace(tzinfo=TZ)
        if now - WINDOW < at <= now:
            out.append(it)
    return out


def text_of(item: dict, name: str) -> str:
    return (ROOT / item["dir"] / name).read_text(encoding="utf-8")


def safe(text: str) -> None:
    low = text.lower()
    hit = [b for b in BANNED if b in low]
    if hit:
        raise ValueError(f"yasaklı ifade: {hit}")


# ---------------------------------------------------------------- X
class XPublisher:
    name = "x"
    API = "https://api.x.com/2"

    def __init__(self):
        keys = [os.getenv(k) for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")]
        self.enabled = all(keys)
        if self.enabled and not DRY_RUN:
            from requests_oauthlib import OAuth1Session
            self.s = OAuth1Session(*keys)

    def _upload(self, path: Path) -> str:
        with path.open("rb") as f:
            r = self.s.post(f"{self.API}/media/upload", files={"media": f},
                            data={"media_category": "tweet_image"}, timeout=120)
        if r.status_code >= 300:  # eski uç nokta yedeği
            with path.open("rb") as f:
                r = self.s.post("https://upload.twitter.com/1.1/media/upload.json", files={"media": f}, timeout=120)
            r.raise_for_status()
            return r.json()["media_id_string"]
        return r.json()["data"]["id"]

    def _tweet(self, text: str, media: list[str], reply_to: str | None = None) -> str:
        body: dict = {"text": text}
        if media:
            body["media"] = {"media_ids": media}
        if reply_to:
            body["reply"] = {"in_reply_to_tweet_id": reply_to}
        r = self.s.post(f"{self.API}/tweets", json=body, timeout=60)
        r.raise_for_status()
        return r.json()["data"]["id"]

    def publish(self, item: dict) -> str:
        text = text_of(item, "x.txt")
        safe(text)
        imgs = [ROOT / p for p in item["images"]]
        if DRY_RUN:
            return f"DRY x: {len(imgs)} görsel, {len(text)} krk"
        first = self._tweet(text, [self._upload(p) for p in imgs[:4]])
        if len(imgs) > 4:  # X tek gönderide en fazla 4 görsel alır; kalanlar yanıt olarak
            self._tweet("Devamı 👇", [self._upload(p) for p in imgs[4:8]], reply_to=first)
        return f"https://x.com/i/status/{first}"


# ---------------------------------------------------------------- Instagram (Graph API)
class InstagramPublisher:
    name = "instagram"

    def __init__(self):
        self.uid, self.token = os.getenv("IG_USER_ID"), os.getenv("IG_ACCESS_TOKEN")
        self.base = os.getenv("MEDIA_BASE_URL", "").rstrip("/")
        self.api = f"https://graph.facebook.com/{os.getenv('IG_GRAPH_VERSION', 'v21.0')}"
        self.enabled = bool(self.uid and self.token and self.base)

    def _post(self, path: str, **params) -> dict:
        import requests
        r = requests.post(f"{self.api}/{path}", data={**params, "access_token": self.token}, timeout=120)
        if r.status_code >= 300:
            raise RuntimeError(f"Instagram {path}: {r.status_code} {r.text[:300]}")
        return r.json()

    def _wait(self, cid: str) -> None:
        import requests
        for _ in range(30):
            r = requests.get(f"{self.api}/{cid}", params={"fields": "status_code", "access_token": self.token},
                             timeout=60).json()
            if r.get("status_code") == "FINISHED":
                return
            if r.get("status_code") == "ERROR":
                raise RuntimeError(f"Instagram konteyner hatası: {r}")
            time.sleep(5)
        raise TimeoutError("Instagram konteyneri hazırlanmadı")

    def url(self, rel: str) -> str:
        return f"{self.base}/{rel}"

    def publish(self, item: dict) -> str:
        caption = text_of(item, "aciklama.txt")
        safe(caption)
        if DRY_RUN:
            return f"DRY instagram: {len(item['images'])} görsel + hikaye, örnek URL {self.url(item['images'][0])}"
        children = [self._post(f"{self.uid}/media", image_url=self.url(p), is_carousel_item="true")["id"]
                    for p in item["images"]]
        for c in children:
            self._wait(c)
        if len(children) == 1:
            cid = self._post(f"{self.uid}/media", image_url=self.url(item["images"][0]), caption=caption)["id"]
        else:
            cid = self._post(f"{self.uid}/media", media_type="CAROUSEL", children=",".join(children),
                             caption=caption)["id"]
        self._wait(cid)
        post_id = self._post(f"{self.uid}/media_publish", creation_id=cid)["id"]
        try:  # gönderiye yönlendiren hikaye
            sid = self._post(f"{self.uid}/media", media_type="STORIES", image_url=self.url(item["story"]))["id"]
            self._wait(sid)
            self._post(f"{self.uid}/media_publish", creation_id=sid)
        except Exception as exc:  # hikaye başarısızsa gönderi yine de sayılır
            log(f"UYARI hikaye paylaşılamadı: {exc}")
        return post_id


# ---------------------------------------------------------------- TikTok (Content Posting API, fotoğraf)
class TikTokPublisher:
    name = "tiktok"
    API = "https://open.tiktokapis.com/v2/post/publish/content/init/"

    def __init__(self):
        self.token = os.getenv("TIKTOK_ACCESS_TOKEN")
        self.base = os.getenv("MEDIA_BASE_URL", "").rstrip("/")
        self.enabled = bool(self.token and self.base)

    def publish(self, item: dict) -> str:
        meta = json.loads(text_of(item, "tiktok.json"))
        safe(meta["title"] + meta["description"])
        if DRY_RUN:
            return f"DRY tiktok: {len(item['images'])} fotoğraf"
        import requests
        body = {"media_type": "PHOTO", "post_mode": "DIRECT_POST",
                "post_info": {"title": meta["title"], "description": meta["description"],
                              "privacy_level": os.getenv("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE"),
                              "disable_comment": False, "auto_add_music": True},
                "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0,
                                "photo_images": [f"{self.base}/{p}" for p in item["images"]]}}
        r = requests.post(self.API, json=body, timeout=60,
                          headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        data = r.json()
        if r.status_code >= 300 or data.get("error", {}).get("code") not in (None, "ok"):
            raise RuntimeError(f"TikTok: {r.status_code} {str(data)[:300]}")
        return data["data"]["publish_id"]


PUBLISHERS = (XPublisher, InstagramPublisher, TikTokPublisher)


def run(now: datetime | None = None) -> int:
    now = now or datetime.now(TZ)
    manifest, state = load_json(MANIFEST, []), load_json(STATE, {})
    pubs = [P() for P in PUBLISHERS]
    active = [p for p in pubs if p.enabled or DRY_RUN]
    log(f"aktif platformlar: {[p.name for p in active] or 'YOK (anahtar tanımlı değil)'}")
    failures = 0
    for item in due_items(now, manifest, state):
        key = f"{item['date']} {item['time']}"
        done = state.setdefault(key, {"title": item["title"]})
        for p in active:
            if p.name in done and not str(done[p.name]).startswith("HATA"):
                continue
            try:
                done[p.name] = p.publish(item)
                log(f"{key} {p.name}: {done[p.name]}")
            except Exception as exc:
                failures += 1
                done[p.name] = f"HATA {str(exc)[:200]}"
                log(f"{key} {p.name}: {done[p.name]}")
    if not DRY_RUN:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    at = os.getenv("NOW")  # test: NOW=2026-11-28T10:05
    sys.exit(run(datetime.fromisoformat(at).replace(tzinfo=TZ) if at else None))
