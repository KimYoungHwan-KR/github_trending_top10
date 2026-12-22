import html, json, re, urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from collect import KST, add_korean, badge, card, chip, header

HUB = "https://huggingface.co"
DATA = Path("data-hf")
ICON = '<img src="https://huggingface.co/front/assets/huggingface_logo-noborder.svg" width="28" alt="">'


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "github-trending-top10"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", errors="replace")


def excerpt(repo):
    """Start of the model card, without front matter, markup or links."""
    try:
        card = get(f"{HUB}/{repo}/raw/main/README.md")
    except OSError:
        return None
    card = card.replace("\r\n", "\n").lstrip("\ufeff")
    card = re.sub(r"\A---\n.*?\n---\n", "", card, flags=re.S)
    card = re.sub(r"<!--.*?-->|<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", card, flags=re.S)
    card = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", card)
    return " ".join(card.split())[:1200] or None


def base_of(model):
    """The original model of a quantized copy (GGUF etc.), otherwise the model itself."""
    for tag in model.get("tags", []):
        if tag.startswith("base_model:quantized:"):
            return tag.split(":", 2)[2]
    return model["id"]


def models():
    found = {}
    for m in json.loads(get(f"{HUB}/api/models?sort=trendingScore&limit=60")):
        key = base_of(m)
        if key in found:
            if m["id"] != key:
                found[key]["variants"] += 1
            continue
        if len(found) == 10:
            continue
        # If a copy ranks first, show the original at that rank.
        info = m if m["id"] == key else None
        if info is None:
            try:
                info = json.loads(get(f"{HUB}/api/models/{key}"))
            except OSError:
                info = m
        found[key] = {
            "repo": info["id"],
            "url": f"{HUB}/{info['id']}",
            "kind": info.get("pipeline_tag"),
            "likes": info.get("likes"),
            "created_at": info.get("createdAt"),
            "downloads": info.get("downloads"),
            "variants": 0 if m["id"] == info["id"] else 1,
        }
    for e in found.values():
        e["description"] = excerpt(e["repo"])
    return list(found.values())


def spaces():
    entries = []
    for s in json.loads(get(f"{HUB}/api/spaces?sort=trendingScore&limit=10&full=true")):
        card = s.get("cardData") or {}
        title, short = card.get("title"), card.get("short_description")
        entries.append({
            "repo": s["id"],
            "url": f"{HUB}/spaces/{s['id']}",
            "kind": None,  # the summary already names the app
            "likes": s.get("likes"),
            "created_at": s.get("createdAt"),
            "description": " - ".join(x for x in (title, short) if x) or excerpt("spaces/" + s["id"]),
        })
    return entries


def like_counts(kind, entries):
    """Likes of many trending repositories, so that the next run can compare."""
    found = {m["id"]: m.get("likes") or 0
             for m in json.loads(get(f"{HUB}/api/{kind}?sort=trendingScore&limit=200"))}
    found.update({e["repo"]: e["likes"] or 0 for e in entries})
    return found


def previous(date):
    older = sorted(p for p in DATA.glob("*.json") if p.stem < date)
    return json.loads(older[-1].read_text(encoding="utf-8")) if older else None


def add_gains(lists, old):
    """Set e["gained"]: likes added since the previous record, or None if unknown."""
    if not old:
        return
    since = datetime.fromisoformat(old["captured_at"])
    for kind, entries in lists.items():
        before = {e["repo"]: e["likes"] or 0 for e in old["lists"][kind]}
        before.update(old.get("like_counts", {}).get(kind, {}))
        for e in entries:
            created = e.get("created_at")
            if e["repo"] in before:
                e["gained"] = (e["likes"] or 0) - before[e["repo"]]
            elif created and datetime.fromisoformat(created.replace("Z", "+00:00")) > since:
                e["gained"] = e["likes"] or 0
            else:
                e["gained"] = None


def plain(value):
    # Text from other people's pages is shown as plain text.
    value = html.escape(value, quote=False)
    return re.sub(r"([\\`*_\[\]|~@#])", r"\\\1", value)


def section(entries, old):
    seen = None if old is None else {e["repo"] for e in old}
    lines = []
    # Most likes gained first. Unknown ones, and the first record, keep the trending order.
    entries = sorted(entries, key=lambda e: (e.get("gained") is None, -(e.get("gained") or 0)))
    for rank, e in enumerate(entries, 1):
        flag = " 🆕" if seen is not None and e["repo"] not in seen else ""
        chips = [chip(e["kind"])] if e.get("kind") else []
        chips.append(chip(f"❤️ {e['likes'] or 0:,}"))
        if e.get("gained") is not None:
            chips.append(chip(f"🔥 {e['gained']:+,}"))
        if e.get("downloads") is not None:
            chips.append(chip(f"⬇️ {e['downloads']:,}"))
        if e.get("variants"):
            chips.append(chip(f"📦 변환판 {e['variants']}개"))
        text = plain(e.get("description_ko") or "설명 없음")
        lines += card(rank, {**e, "flag": flag, "text": text}, chips)
    return lines


def page(date, clock, lists, old, first_button):
    if old:
        rule = f"순위는 **직전 기록({old['date']}) 이후 늘어난 ❤️** 가 많은 순입니다."
    else:
        rule = "첫 기록이라 트렌딩 점수 순입니다. 다음 날부터 **늘어난 ❤️** 순으로 매깁니다."
    old = old and old["lists"]
    return [
        *header(ICON, "Hugging Face Trending Top 10", date, clock, [
            badge("모델", "FF9D00", "#models", "huggingface"),
            badge("Spaces", "7c3aed", "#spaces", "huggingface"),
            first_button,
        ]),
        "🆕 = 직전 기록의 Top 10에 없던 항목",
        "",
        "---",
        "",
        '<a name="models"></a>',
        "",
        "## 🤖 모델",
        "",
        rule,
        "",
        *section(lists["models"], old and old["models"]),
        "---",
        "",
        '<a name="spaces"></a>',
        "",
        "## 🚀 Spaces",
        "",
        rule,
        "",
        *section(lists["spaces"], old and old["spaces"]),
    ]


def add_to_readme(block):
    """Put the Hugging Face lists below the GitHub lists that collect.py wrote."""
    readme = Path("README.md")
    text = readme.read_text(encoding="utf-8")
    footer = "---\n\n지난 기록은 [data](data) 폴더에 있습니다."
    if footer not in text:
        print("::warning::README footer not found; Hugging Face lists were not added")
        return
    block = "\n".join(["---", "", '<a name="hf"></a>', "", *block])
    text = text.replace("(huggingface.md)", "(#hf)")
    text = text.replace(footer, block + "\n" + footer.replace("폴더", "폴더와 [data-hf](data-hf) 폴더", 1))
    readme.write_text(text, encoding="utf-8")


def main():
    now = datetime.now(KST)
    date = (now - timedelta(hours=6)).date().isoformat()
    lists = {"models": models(), "spaces": spaces()}
    counts = {kind: like_counts(kind, entries) for kind, entries in lists.items()}
    add_korean(lists["models"] + lists["spaces"])
    for e in lists["models"] + lists["spaces"]:
        e.pop("description", None)  # keep only the summary, not other people's text
    old = previous(date)
    add_gains(lists, old)
    captured = now.isoformat(timespec="seconds")
    DATA.mkdir(exist_ok=True)
    out = DATA / f"{date}.json"
    out.write_text(json.dumps({"date": date, "captured_at": captured, "lists": lists,
                              "like_counts": counts},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    clock = captured[11:16]
    own = page(date, clock, lists, old, badge("GitHub", "24292f", "README.md", "github"))
    own += ["---", "", "지난 기록은 [data-hf](data-hf) 폴더에 있습니다.", ""]
    Path("huggingface.md").write_text("\n".join(own), encoding="utf-8")
    add_to_readme(page(date, clock, lists, old, badge("맨 위로", "57606a", "#top")))
    print(f"saved {out}, huggingface.md and README.md")


if __name__ == "__main__":
    main()
