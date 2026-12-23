"""Opt-in web answers. Only the current question goes to Tavily."""
import json
import os
import re
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from app.verification import CITE, verify_claims


def search(question, key):
    request = Request("https://api.tavily.com/search", data=json.dumps({
        "query": question, "search_depth": "basic", "max_results": 5,
    }).encode(), headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urlopen(request, timeout=12) as response:
        payload = json.load(response)
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Invalid search response")
    seen = set()
    hits = []
    for row in rows[:5]:
        if not isinstance(row, dict):
            continue
        url, content = row.get("url"), row.get("content")
        if not isinstance(url, str) or not isinstance(content, str) or not content.strip():
            continue
        if url in seen or re.search(r'[\s\\<>"\x00-\x1f]', url):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username is not None:
                continue
        except ValueError:
            continue
        seen.add(url)
        title = " ".join(str(row.get("title") or "").split())[:110] or parsed.hostname
        hits.append({"id": len(hits) + 1, "title": title, "url": url, "content": content[:1200]})
    return hits


def unavailable(message):
    return {"reply": message, "sources": [], "input_tokens": 0, "output_tokens": 0}


def answer_web(model, question, **options):
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        return unavailable("Web search is disabled. Set TAVILY_API_KEY on the server to enable it.")
    try:
        query = re.sub(r"\bgemeni\b", "Gemini", question, flags=re.I)
        hits = search(query, key)
    except HTTPError as exc:
        if exc.code in (401, 403):
            return unavailable("Tavily denied access. Check the server's TAVILY_API_KEY.")
        if exc.code in (429, 432, 433):
            return unavailable("Search limit reached. Try later or check your Tavily quota.")
        return unavailable("Web search failed. Try a shorter query or try again later.")
    except (OSError, HTTPException, ValueError):
        return unavailable("Web search is temporarily unavailable. Please try again later.")
    if not hits:
        return unavailable("No usable web results found. Try a more specific question.")

    today = datetime.now(timezone.utc).date().isoformat()
    prompt = json.dumps({"today_utc": today, "question": question, "results": hits}, ensure_ascii=False)
    result = model.generate_reply(history=[{"role": "user", "content": prompt}],
                                  response_mode="web", allow_math=False, **options)
    links = []
    sources = []
    for hit in hits:
        sources.append({k: hit[k] for k in ("id", "title", "url")})
        title = re.sub(r"([\\\[\]<>*_~$&|\x60])", r"\\\1", hit["title"])
        url = quote(hit["url"], safe=":/?#@!&'+,;=%~-._")
        links.append(f"- [{hit['id']} · {title}](<{url}>)")
    lines = [line.strip() for line in result["reply"].splitlines() if line.strip()]
    cited = [line for line in lines if CITE.search(line)]
    answer = "\n".join(cited)
    if not verify_claims(model, result, answer, {str(h["id"]): h["content"] for h in hits}):
        answer = "I couldn't verify the answer against the search excerpts. You can check the links below."
    elif len(cited) != len(lines):
        answer += "\n\nI could only verify the points above from these results."
    reply = answer + "\n\n**Sources**\n\n" + "\n".join(links)
    return {**result, "reply": reply, "sources": sources}
