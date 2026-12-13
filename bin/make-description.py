"""Generate YouTube + Instagram descriptions for any episode across any channel.

    python bin/make-description.py [--channel <ch>] <EPISODE_ID> [--translation "..."]

Reads `content/<channel>/<EPISODE_ID>/authored.yaml` and channel defaults from
`config/channels/<channel>.yaml`. Writes:
  content/<channel>/<EPISODE_ID>/description-yt.txt
  content/<channel>/<EPISODE_ID>/description-ig.txt

Called automatically during `bin/render-verse` (`[6b/7]`), or standalone via `./run.sh describe`.
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agent.channels import channel_config, resolve_channel  # noqa: E402

TAG = re.compile(r"\{\w+(?:\s+[\d.]+)?\}")
SPEAKER_TAG = re.compile(r"\[\[\w+:\s*(.*?)\]\]", re.S)


def _plain(text: str) -> str:
    """Strip Parler tone/pause tags and speaker wrappers from prose."""
    cleaned = SPEAKER_TAG.sub(lambda m: m.group(1), text)
    return re.sub(r"\s+", " ", TAG.sub(" ", cleaned)).strip()


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _verse_range(vid: str) -> tuple[str, str, str] | None:
    """Parse `bg-01-04-06` -> ('Chapter 1', 'Verses 4-6', '7'); return None for non-Gita IDs."""
    m = re.match(r"^bg-(\d+)-(\d+)(?:-(\d+))?(?:-[a-z]\w*)?$", vid)
    if not m:
        return None
    ch, start, end = m.groups()
    chap = f"Chapter {int(ch)}"
    if end:
        return (chap, f"Verses {int(start)}-{int(end)}", str(int(end) + 1))
    return (chap, f"Verse {int(start)}", str(int(start) + 1))


def _recap(authored: dict[str, Any], max_sentences: int = 3) -> str:
    """Build a concise 3-4 sentence recap from either `script:` or `narration:`."""
    script = authored.get("script")
    if isinstance(script, dict):
        parts = [script.get("setup", ""), *(script.get("beats") or []), script.get("payoff", "")]
        full = " ".join(_plain(p) for p in parts if p)
    elif authored.get("narration"):
        full = _plain(str(authored["narration"]))
        max_sentences = max(max_sentences, 4)
    else:
        return ""
    sents = re.split(r"(?<=[.!?])\s+", full.strip())
    return " ".join(sents[:max_sentences]).strip()


def _format_hashtags(base: list[str], extra_tags: list[str], limit: int = 8) -> str:
    """Merge channel hashtags with episode metadata tags into `#Tag` format."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in [*base, *extra_tags]:
        tag = str(raw).strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            words = re.findall(r"[A-Za-z0-9]+", tag)
            if not words:
                continue
            tag = "#" + "".join(w[:1].upper() + w[1:] for w in words)
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            out.append(tag)
        if len(out) >= limit:
            break
    return " ".join(out)


def _platform_tail(
    *,
    platform: str,
    ch_name: str,
    publish: dict[str, Any],
    ep_tags: list[str],
    default_hashtags: list[str],
) -> str:
    """Render YouTube or Instagram footer block from channel publish metadata."""
    yt_h = str(publish.get("youtube_handle") or "").strip()
    ig_h = str(publish.get("instagram_handle") or "").strip()
    lines: list[str] = []

    if platform == "yt":
        if yt_h:
            lines.append(f"Subscribe to {yt_h} for more from {ch_name}.")
        if ig_h:
            lines.append(f"Instagram: {ig_h}")
        raw_tags = list(publish.get("hashtags_yt") or default_hashtags)
    else:
        if ig_h:
            lines.append(f"Follow {ig_h} for more from {ch_name}.")
        if yt_h:
            lines.append(f"YouTube: {yt_h}")
        raw_tags = list(publish.get("hashtags_ig") or default_hashtags)

    tags_line = _format_hashtags(raw_tags, ep_tags)
    if lines and tags_line:
        return "\n".join(lines) + "\n\n" + tags_line + "\n"
    if lines:
        return "\n".join(lines) + "\n"
    return (tags_line + "\n") if tags_line else ""


def build_descriptions(
    repo: Path,
    episode_id: str,
    *,
    channel: str | None = None,
    translation: str = "",
) -> tuple[Path, Path]:
    """Generate `description-yt.txt` and `description-ig.txt` for an episode."""
    ch_id = resolve_channel(repo, episode_id, channel)
    ch = channel_config(repo, ch_id)
    job = repo / "content" / ch_id / episode_id
    yp = job / "authored.yaml"
    if not yp.exists():
        raise FileNotFoundError(f"missing: {yp}")

    authored = yaml.safe_load(yp.read_text()) or {}
    meta = authored.get("metadata") or {}
    yt_meta = meta.get("youtube") or {}
    publish = ch.get("publish") or {}
    ch_name = str(ch.get("name") or ch_id.replace("-", " ").title())
    ep_tags = [str(t) for t in (meta.get("tags") or [])]

    recap = _recap(authored)
    padas = (authored.get("recitation") or {}).get("padas") or []
    verse_info = _verse_range(episode_id)

    sections: list[str] = []
    if padas or verse_info:
        chap, label, next_v = verse_info or ("", episode_id, "")
        header = f"Bhagavad Gita {chap}, {label}, explained in 60 seconds."
        sections.append(header)
        if recap:
            sections.append(recap)
        if padas:
            deva = "\n".join(pd["deva"] for pd in padas if pd.get("deva"))
            translit = "\n".join(
                " ".join(_ascii(w["iast"]) for w in pd.get("words", [])) for pd in padas
            ).strip()
            if deva:
                sections.append(deva)
            if translit:
                sections.append(translit)
        trans_line = (
            translation.strip()
            or str(authored.get("translation") or meta.get("translation") or "").strip()
            or "<fill in English translation>"
        )
        sections.append(f'"{trans_line}"')
        if verse_info:
            sections.append(f"📖 {label} of 700\n▶️ Next: Verse {next_v}")
    else:
        title = (
            str(
                authored.get("title") or yt_meta.get("title") or authored.get("topic") or ""
            ).strip()
            or episode_id.replace("-", " ").title()
        )
        sections.append(f"{title} | {ch_name}")
        if recap:
            sections.append(recap)
        note = (
            translation.strip()
            or str(authored.get("moral") or authored.get("translation") or "").strip()
        )
        if note:
            sections.append(f'"{note}"')
        source = str(authored.get("source") or authored.get("canonical_source") or "").strip()
        if source:
            sections.append(f"📖 Source: {source}")
        nxt = (authored.get("next_teaser") or {}).get("title")
        if nxt:
            sections.append(f"▶️ Next: {nxt}")

    body = "\n\n".join(s for s in sections if s).rstrip() + "\n"
    slug_tag = "#" + "".join(w.capitalize() for w in re.findall(r"[A-Za-z0-9]+", ch_id))
    fallback_tags = [slug_tag, "#Shorts"]

    yt_path = job / "description-yt.txt"
    ig_path = job / "description-ig.txt"
    yt_tail = _platform_tail(
        platform="yt",
        ch_name=ch_name,
        publish=publish,
        ep_tags=ep_tags,
        default_hashtags=fallback_tags,
    )
    ig_tail = _platform_tail(
        platform="ig",
        ch_name=ch_name,
        publish=publish,
        ep_tags=ep_tags,
        default_hashtags=fallback_tags,
    )
    yt_path.write_text(body + ("\n" + yt_tail if yt_tail else ""))
    ig_path.write_text(body + ("\n" + ig_tail if ig_tail else ""))
    return yt_path, ig_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_id")
    ap.add_argument("--channel", default=None)
    ap.add_argument("--translation", default="", help="override the quote/translation line")
    args = ap.parse_args()

    try:
        yt_path, ig_path = build_descriptions(
            REPO, args.episode_id, channel=args.channel, translation=args.translation
        )
    except FileNotFoundError as exc:
        sys.exit(str(exc))

    print(f"    wrote {yt_path.relative_to(REPO)}")
    print(f"    wrote {ig_path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
