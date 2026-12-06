"""Fetch real-world chemistry information from PubChem and Wikipedia.

Only these two hosts are ever contacted, and only a search term or compound name is sent.
Replies are cached in data/research/, kept apart from the lesson index.
"""
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from app.config import ROOT, setting

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
PUBCHEM_API = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name"
USER_AGENT = "ValencyAI/0.1 (educational chemistry tutor)"
CACHE_SECONDS = 7 * 24 * 3600
ARTICLE_CHARS = 8000
SECOND_ARTICLE_CHARS = 3500
INTRO_CHARS = 3500
_SKIP_SECTIONS = {"references", "see also", "external links", "further reading", "notes", "bibliography"}
# Words students use, and the headings Wikipedia uses for the same thing.
_SYNONYMS = {"use": "application", "used": "application", "uses": "application", "dangerous": "safety",
             "harmful": "health", "toxic": "toxicity", "made": "production", "make": "production",
             "found": "occurrence", "discovered": "history discovery",
             "material": "electrode electrolyte component composition design",
             "materials": "electrode electrolyte component composition design"}


class ResearchError(Exception):
    pass


def _cache_dir() -> Path:
    return Path(setting("RESEARCH_CACHE", str(ROOT / "data" / "research")))


def _wikipedia_agent() -> str:
    """Wikimedia's robot policy asks every automated client to say how its operator can be reached."""
    contact = setting("WIKIPEDIA_CONTACT").strip()
    if not contact or not contact.isascii() or not contact.isprintable():
        raise ResearchError("Wikipedia needs a contact address: set WIKIPEDIA_CONTACT in .env")
    return f"ValencyAI/0.1 ({contact})"


def fetch_json(url: str, params: dict | None = None) -> dict | None:
    """GET with a one-week cache. Returns None when the item does not exist."""
    key = hashlib.sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    path = _cache_dir() / f"{key}.json"
    try:
        if time.time() - path.stat().st_mtime < CACHE_SECONDS:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    # The contact address is sent to Wikipedia only.
    agent = _wikipedia_agent() if url == WIKIPEDIA_API else USER_AGENT
    try:
        response = httpx.get(url, params=params, headers={"User-Agent": agent}, timeout=20)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        status = f" {error.response.status_code}" if isinstance(error, httpx.HTTPStatusError) else ""
        raise ResearchError(f"Could not reach {httpx.URL(url).host}: {type(error).__name__}{status}") from error
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _words(text: str) -> set[str]:
    words = set(re.findall(r"[a-z]{3,}", text.lower()))
    words |= {extra for w in words for extra in _SYNONYMS.get(w, "").split()}
    return {w.rstrip("s") for w in words}


def _sections(parts: list[str]) -> list[tuple[str, str]]:
    """(heading, body) pairs. A subsection is named with the headings above it, e.g. "Design > Electrolytes"."""
    found, above = [], []
    for i in range(1, len(parts) - 2, 3):
        level, heading, body = len(parts[i]), parts[i + 1], parts[i + 2].strip()
        above = [(depth, name) for depth, name in above if depth < level] + [(level, heading)]
        if not any(name.lower() in _SKIP_SECTIONS for _, name in above):
            found.append((" > ".join(name for _, name in above), body))
    return found


def pick_sections(article: str, question: str, limit: int = ARTICLE_CHARS) -> str:
    """The introduction plus the sections that best match the question."""
    parts = re.split(r"^(={2,})\s*(.+?)\s*\1\s*$", article, flags=re.MULTILINE)
    intro = parts[0].strip()[:min(INTRO_CHARS, limit)]
    wanted = _words(question)
    scored = []
    for position, (heading, body) in enumerate(_sections(parts)):
        if body:
            score = 10 * len(wanted & _words(heading)) + len(wanted & _words(body[:1500]))
            scored.append((-score, position, heading, body))
    chosen, size = [intro], len(intro)
    for _, _, heading, body in sorted(scored):
        room = limit - size
        if room < 300:
            break
        text = f"{heading}:\n{body[:min(room, 1800)]}"
        chosen.append(text)
        size += len(text)
    return "\n\n".join(chosen)


def _page_url(title: str) -> str:
    return f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'), safe='()_,')}"


def prefer_named(titles: list[str], names: list[str]) -> list[str]:
    """Moves articles about the thing actually named ahead of the search engine's order."""
    asked = [f" {name.lower()} " for name in names if name]

    def rank(title: str) -> int:
        return -len(title) if any(f" {title.lower()} " in name for name in asked) else 0

    return sorted(titles, key=rank)


def wikipedia(topic: str, question: str, compound: str = "") -> list[dict]:
    found = fetch_json(WIKIPEDIA_API, {"action": "query", "list": "search", "srsearch": topic,
                                       "srlimit": 5, "format": "json"})
    try:
        titles = prefer_named([hit["title"] for hit in found["query"]["search"]], [topic, compound])[:2]
    except (KeyError, TypeError):
        return []
    results = []
    for rank, title in enumerate(titles):
        data = fetch_json(WIKIPEDIA_API, {"action": "query", "prop": "extracts", "explaintext": 1, "titles": title,
                                          "redirects": 1, "format": "json", "formatversion": 2})
        try:
            article = data["query"]["pages"][0]["extract"]
        except (KeyError, IndexError, TypeError):
            continue
        # The second article gets less room.
        text = pick_sections(article, question, ARTICLE_CHARS if rank == 0 else SECOND_ARTICLE_CHARS)
        if text:
            results.append({"title": f"Wikipedia: {title}", "url": _page_url(title), "text": text})
    return results


def pubchem(compound: str) -> dict | None:
    base = f"{PUBCHEM_API}/{quote(compound, safe='')}"
    data = fetch_json(f"{base}/property/MolecularFormula,MolecularWeight,IUPACName/JSON")
    try:
        record = data["PropertyTable"]["Properties"][0]
        cid = int(record["CID"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    lines = [f"Molecular formula: {record.get('MolecularFormula', 'unknown')}",
             f"Molecular weight: {record.get('MolecularWeight', 'unknown')} g/mol",
             f"IUPAC name: {record.get('IUPACName', 'unknown')}"]
    described = fetch_json(f"{base}/description/JSON") or {}
    information = described.get("InformationList", {}).get("Information", [])
    lines += [item["Description"][:900] for item in information if item.get("Description")][:2]
    return {"title": f"PubChem: {compound}", "url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
            "text": "\n".join(lines)}
