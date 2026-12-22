import html, json, re, urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from collect import KST, add_korean

HUB = "https://huggingface.co"
DATA = Path("data-hf")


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
            "description": " - ".join(x for x in (title, short) if x) or excerpt("spaces/" + s["id"]),
        })
    return entries


def previous(date):
    older = sorted(p for p in DATA.glob("*.json") if p.stem < date)
    return json.loads(older[-1].read_text(encoding="utf-8"))["lists"] if older else None


def plain(value):
    # Text from other people's pages is shown as plain text.
    value = html.escape(value, quote=False)
    return re.sub(r"([\\`*_\[\]|~@#])", r"\\\1", value)


def section(entries, old):
    seen = None if old is None else {e["repo"] for e in old}
    lines = []
    for rank, e in enumerate(entries, 1):
        new = " 🆕" if seen is not None and e["repo"] not in seen else ""
        stats = [plain(e["kind"])] if e.get("kind") else []
        stats.append(f"❤️ {e['likes'] or 0:,}")
        if e.get("downloads") is not None:
            stats.append(f"⬇️ {e['downloads']:,}")
        if e.get("variants"):
            stats.append(f"변환판 {e['variants']}개 묶음")
        lines += [
            f"### {rank}. [{e['repo']}]({e['url']}){new}",
            "",
            plain(e.get("description_ko") or "설명 없음"),
            "",
            " · ".join(stats),
            "",
            *(["---", ""] if rank < len(entries) else []),
        ]
    return lines


def add_to_readme(lines):
    """Put the Hugging Face lists below the GitHub lists that collect.py wrote."""
    readme = Path("README.md")
    page = readme.read_text(encoding="utf-8")
    footer = "---\n\n지난 기록은 [data](data) 폴더에 있습니다."
    if footer not in page:
        print("::warning::README footer not found; Hugging Face lists were not added")
        return
    # Title of huggingface.md, then everything from the date line down (no second menu).
    start = next(i for i, line in enumerate(lines) if line.endswith("KST)"))
    block = "\n".join(["---", "", '<a name="hf"></a>', "", lines[0], "", *lines[start:-4]])
    page = page.replace("(huggingface.md)", "(#hf)")
    page = page.replace(footer, block + "\n" + footer.replace("폴더", "폴더와 [data-hf](data-hf) 폴더", 1))
    readme.write_text(page, encoding="utf-8")


def main():
    now = datetime.now(KST)
    date = (now - timedelta(hours=6)).date().isoformat()
    lists = {"models": models(), "spaces": spaces()}
    add_korean(lists["models"] + lists["spaces"])
    for e in lists["models"] + lists["spaces"]:
        e.pop("description", None)  # keep only the summary, not other people's text
    old = previous(date)
    captured = now.isoformat(timespec="seconds")
    DATA.mkdir(exist_ok=True)
    out = DATA / f"{date}.json"
    out.write_text(json.dumps({"date": date, "captured_at": captured, "lists": lists},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        '# <img src="https://huggingface.co/front/assets/huggingface_logo-noborder.svg" width="28" alt=""> Hugging Face Trending Top 10',
        "",
        '<picture><source media="(prefers-color-scheme: dark)" srcset="https://github.githubassets.com/favicons/favicon-dark.png"><img src="https://github.githubassets.com/favicons/favicon.png" width="16" alt=""></picture> [GitHub](README.md) · <img src="https://huggingface.co/front/assets/huggingface_logo-noborder.svg" width="16" alt=""> **Hugging Face**',
        "",
        "---",
        "",
        f"**{date}** 기준 (수집: {captured[:16].replace('T', ' ')} KST)",
        "",
        "[모델](#모델) · [Spaces](#spaces)",
        "",
        "🆕는 직전 기록의 Top 10에 없던 항목입니다.",
        "",
        "## 모델", "", *section(lists["models"], old and old["models"]),
        "---", "", "## Spaces", "", *section(lists["spaces"], old and old["spaces"]),
        "---", "", "지난 기록은 [data-hf](data-hf) 폴더에 있습니다.", "",
    ]
    Path("huggingface.md").write_text("\n".join(lines), encoding="utf-8")
    add_to_readme(lines)
    print(f"saved {out}, huggingface.md and README.md")


if __name__ == "__main__":
    main()
