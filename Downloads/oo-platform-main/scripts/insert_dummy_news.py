"""Insert dummy news items into MongoDB for testing the live feed.

Usage:
    python -m scripts.insert_dummy_news                  # insert 5 items at once
    python -m scripts.insert_dummy_news --count 10       # insert 10 items
    python -m scripts.insert_dummy_news --interval 10    # insert one item every 10 seconds
"""

import argparse
import random
import time
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.redis.redis_pubsub import publish_news

COLLECTION = "telegram_news"

HEADLINES_WITH_TAGS = [
    (
        "عاجل: الرئيس المصري يلتقي ولي العهد السعودي في الرياض لبحث التعاون الاقتصادي",
        [
            {"id": "tag-egypt", "name": "Egypt"},
            {"id": "tag-saudi", "name": "Saudi Arabia"},
        ],
    ),
    (
        "ارتفاع أسعار النفط بعد تصريحات أوبك حول خفض الإنتاج",
        [{"id": "tag-opec", "name": "OPEC"}, {"id": "tag-oil", "name": "Oil"}],
    ),
    (
        "البنك المركزي الأوروبي يثبت أسعار الفائدة ويشير إلى تخفيضات مستقبلية",
        [{"id": "tag-ecb", "name": "European Central Bank"}],
    ),
    (
        "زلزال بقوة 6.2 يضرب سواحل تركيا ويشعر به سكان سوريا ولبنان",
        [
            {"id": "tag-turkey", "name": "Turkey"},
            {"id": "tag-syria", "name": "Syria"},
            {"id": "tag-lebanon", "name": "Lebanon"},
        ],
    ),
    (
        "قمة المناخ في دبي تتوصل إلى اتفاق تاريخي حول الطاقة المتجددة",
        [
            {"id": "tag-uae", "name": "UAE"},
            {"id": "tag-climate", "name": "Climate Summit"},
        ],
    ),
    (
        "ايلون ماسك يعلن عن شريحة ذكاء اصطناعي جديدة لشركة تسلا",
        [{"id": "tag-musk", "name": "Elon Musk"}, {"id": "tag-tesla", "name": "Tesla"}],
    ),
    (
        "الأمم المتحدة تحذر من تفاقم الأزمة الإنسانية في غزة",
        [
            {"id": "tag-un", "name": "United Nations"},
            {"id": "tag-gaza", "name": "Gaza"},
        ],
    ),
    (
        "أسعار الذهب تسجل مستوى قياسي جديد مع تزايد المخاوف الجيوسياسية",
        [{"id": "tag-gold", "name": "Gold"}],
    ),
    (
        "محادثات دبلوماسية نادرة بين إيران والولايات المتحدة في جنيف",
        [
            {"id": "tag-iran", "name": "Iran"},
            {"id": "tag-usa", "name": "United States"},
        ],
    ),
    (
        "أرامكو السعودية تعلن عن استثمارات ضخمة في الطاقة النظيفة",
        [
            {"id": "tag-aramco", "name": "Saudi Aramco"},
            {"id": "tag-saudi", "name": "Saudi Arabia"},
        ],
    ),
    (
        "البرلمان المصري يقر قانون تنظيم المحتوى الرقمي والذكاء الاصطناعي",
        [
            {"id": "tag-egypt", "name": "Egypt"},
            {"id": "tag-ai", "name": "Artificial Intelligence"},
        ],
    ),
    (
        "فيضانات تجتاح باكستان وتشرد الآلاف بعد أمطار موسمية غزيرة",
        [{"id": "tag-pakistan", "name": "Pakistan"}],
    ),
    (
        "بوتين وشي جين بينغ يعقدان قمة في بكين لتعزيز العلاقات الثنائية",
        [
            {"id": "tag-putin", "name": "Vladimir Putin"},
            {"id": "tag-xi", "name": "Xi Jinping"},
            {"id": "tag-russia", "name": "Russia"},
            {"id": "tag-china", "name": "China"},
        ],
    ),
    (
        "شركة أبل تكشف عن أحدث إصداراتها من هواتف آيفون في مؤتمرها السنوي",
        [{"id": "tag-apple", "name": "Apple"}],
    ),
    (
        "الجامعة العربية تدعو لاجتماع طارئ لبحث التطورات في السودان",
        [
            {"id": "tag-arab-league", "name": "Arab League"},
            {"id": "tag-sudan", "name": "Sudan"},
        ],
    ),
]

SOURCES = [
    ("Al Jazeera", "AjaNews"),
    ("Al Arabiya", "AlArabiya"),
    ("Sky News Arabia", "SkyNewsArabia"),
    ("Reuters Arabic", "ReutersAr"),
    ("BBC Arabic", "BBCArabic"),
]


def _serialize_for_redis(item: dict) -> dict:
    """Convert to a JSON-safe dict (remove _id, convert datetimes)."""
    out = {k: v for k, v in item.items() if k != "_id"}
    for key in ("timestamp", "collected_at"):
        if isinstance(out.get(key), datetime):
            out[key] = out[key].isoformat()
    return out


def make_dummy_item() -> dict:
    source_name, source_id = random.choice(SOURCES)
    msg_id = random.randint(100_000, 999_999)
    now = datetime.now(timezone.utc)
    headline, tags = random.choice(HEADLINES_WITH_TAGS)

    return {
        "id": f"dummy-{uuid.uuid4().hex[:12]}",
        "text_content": headline,
        "timestamp": now,
        "message_id": msg_id,
        "source": source_name,
        "source_type": "telegram",
        "source_id": source_id,
        "media": None,
        "grouped_id": None,
        "reference_urls": [f"https://t.me/{source_id}/{msg_id}"],
        "collected_at": now,
        "entity_tags": tags,
        "entity_ids": [t["id"] for t in tags],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Insert dummy news for testing")
    parser.add_argument(
        "--count", type=int, default=5, help="number of items to insert (default: 5)"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="seconds between inserts; 0 = insert all at once (default: 0)",
    )
    args = parser.parse_args()

    with MongoDBHandler() as mongo:
        if args.interval > 0:
            print(
                f"Inserting {args.count} items, one every {args.interval}s. Ctrl+C to stop."
            )
            for i in range(args.count):
                item = make_dummy_item()
                mongo.insert_one(COLLECTION, item)
                publish_news([_serialize_for_redis(item)])
                tag_names = [t["name"] for t in item.get("entity_tags", [])]
                print(
                    f"  [{i+1}/{args.count}] {item['text_content'][:60]}"
                    f"\n           Tags: {', '.join(tag_names)}"
                )
                if i < args.count - 1:
                    time.sleep(args.interval)
        else:
            items = [make_dummy_item() for _ in range(args.count)]
            mongo.insert_many(COLLECTION, items)
            publish_news([_serialize_for_redis(it) for it in items])
            for item in items:
                tag_names = [t["name"] for t in item.get("entity_tags", [])]
                print(f"  {item['text_content'][:60]}")
                print(f"    Tags: {', '.join(tag_names)}")

        print(f"\nDone — {args.count} dummy items inserted + published.")


if __name__ == "__main__":
    main()
