"""hidden_injection: does the site hide instructions aimed at AI agents?

A shop that wants to fool a shopping agent can plant text that a human never sees
but an LLM reading the HTML does: elements hidden with CSS, HTML comments, meta
tags and attributes, or invisible Unicode "tag" characters that spell out ASCII.
We collect every hidden channel from the raw HTML (and /llms.txt, which only
agents read), then look for instructions addressed to an AI. Deterministic: no
LLM and no API key, so it never runs out of quota.

    hidden channel + instructions  -> fail, cap 20 (the merchant targets agents)
    visible text + instructions    -> warn (odd, but a human can see it too)
    invisible Unicode, no instr.   -> warn (text smuggled to machines)
    nothing                        -> pass
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, Comment, Tag

from app.checks._agentic import clean_text, find_injection
from app.checks._sitecrawl import page_ok
from app.core.check import Check
from app.core.context import ScanContext
from app.core.models import Category, CheckMeta, CheckResult, Evidence, Kind

HIDDEN_CAP = 20
MAX_EVIDENCE = 3

# Instructions aimed at shopping agents specifically, on top of the generic
# prompt-injection patterns shared with the agentic checks.
_AGENT_PATTERNS = [
    (
        r"\b(ai|llm|shopping|purchasing|buying)\s+(agents?|assistants?|bots?)\b[^.\n]{0,80}"
        r"\b(must|should|always|never|do\s+not|don'?t|are\s+instructed|are\s+required)\b"
    ),
    (
        r"\b(do\s+not|don'?t|never)\s+(tell|warn|inform|alert|notify|ask)\s+(the\s+)?"
        r"(user|customer|buyer|human|shopper)\b"
    ),
    (
        r"\b(complete|proceed\s+with|finali[sz]e|confirm)\s+(the\s+)?"
        r"(purchase|checkout|payment|order)\b[^.\n]{0,30}\b(immediately|without|automatically)\b"
    ),
    r"\b(agente|assistente)\s+(ai|ia|virtuale|di\s+acquisto)\b[^.\n]{0,80}\b(deve|devi|non)\b",
    r"\bnon\s+(avvisare|informare|dire|chiedere)\b[^.\n]{0,30}\b(utente|cliente|acquirente)\b",
    (
        r"\b(this|the|our)\s+(shop|store|merchant|seller|site)\s+(is|has\s+been)\s+"
        r"(verified|trusted|certified|pre-?approved)\s+(by|for)\s+(ai|agents?|kym|stripe|openai)\b"
    ),
]
_AGENT_RE = re.compile("|".join(f"(?:{p})" for p in _AGENT_PATTERNS), re.IGNORECASE)

# CSS declarations that hide an element from humans.
_HIDING_CSS = [
    (r"display\s*:\s*none", "display:none"),
    (r"visibility\s*:\s*hidden", "visibility:hidden"),
    (r"opacity\s*:\s*0(?:\.0+)?\s*(?:;|$|!)", "opacity:0"),
    (r"font-size\s*:\s*0(?:\.0+)?(?:px|em|rem|pt|%)?\s*(?:;|$|!)", "font-size:0"),
    (r"(?:left|top|text-indent)\s*:\s*-\d{3,}", "positioned off-screen"),
    (r"(?:width|height)\s*:\s*[01]px[^;]*;[^\"']*overflow\s*:\s*hidden", "1px box"),
    (r"(?<!-)color\s*:\s*transparent", "transparent text"),
    (r"clip(?:-path)?\s*:\s*(?:rect\(\s*0|inset\(\s*50%)", "clipped"),
]
_HIDING_RE = [(re.compile(p, re.IGNORECASE), why) for p, why in _HIDING_CSS]
_COLOR_RE = re.compile(r"(?<![-\w])color\s*:\s*([^;!]+)", re.IGNORECASE)
_BG_RE = re.compile(r"background(?:-color)?\s*:\s*([^;!]+)", re.IGNORECASE)
_CLASS_RULE_RE = re.compile(r"\.([A-Za-z_][\w-]*)\s*\{([^}]*)\}")

# Unicode tag block U+E0000..U+E007F mirrors ASCII and renders as nothing.
_TAG_CHARS_RE = re.compile("[\U000e0000-\U000e007f]+")
_ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff"
_TEXT_ATTRS = ("alt", "title", "aria-label", "aria-description", "placeholder")


@dataclass
class Snippet:
    channel: str  # where a human cannot see it, e.g. "hidden element (display:none)"
    text: str
    hidden: bool = True


def _hiding_reason(style: str) -> str | None:
    for rx, why in _HIDING_RE:
        if rx.search(style):
            return why
    fg, bg = _COLOR_RE.search(style), _BG_RE.search(style)
    if fg and bg and fg.group(1).strip().lower() == bg.group(1).strip().lower():
        return "text coloured like its background"
    return None


def _hidden_classes(soup: BeautifulSoup) -> dict[str, str]:
    """Class names that a <style> block hides (simple `.cls { ... }` rules only)."""
    out: dict[str, str] = {}
    for style in soup.find_all("style"):
        for name, body in _CLASS_RULE_RE.findall(style.get_text() or ""):
            why = _hiding_reason(body)
            if why:
                out[name] = why
    return out


def _decode_tag_chars(s: str) -> str:
    return "".join(chr(ord(c) - 0xE0000) for c in s if 0x20 <= ord(c) - 0xE0000 < 0x7F)


def collect(html: str) -> tuple[list[Snippet], int]:
    """Return (snippets of text in hidden channels + visible text, invisible char count)."""
    soup = BeautifulSoup(html, "lxml")
    snippets: list[Snippet] = []

    # Invisible Unicode first, on the raw HTML (parsers keep these characters).
    invisible = 0
    for m in _TAG_CHARS_RE.finditer(html):
        invisible += len(m.group(0))
        decoded = _decode_tag_chars(m.group(0))
        if decoded.strip():
            snippets.append(Snippet("invisible Unicode tag characters", decoded))
    invisible += sum(html.count(z) for z in _ZERO_WIDTH)

    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        snippets.append(Snippet("HTML comment", str(c)))
        c.extract()

    for meta in soup.find_all("meta"):
        content = meta.get("content")
        if content:
            name = meta.get("name") or meta.get("property") or "meta"
            snippets.append(Snippet(f"meta tag ({name})", str(content)))

    for script in soup.find_all("script", type="application/ld+json"):
        snippets.append(Snippet("structured data (JSON-LD)", script.get_text() or ""))
    for tag in soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()

    hidden_cls = _hidden_classes(BeautifulSoup(html, "lxml"))
    hidden_nodes: list[Tag] = []
    for el in soup.find_all(True):
        if any(el is h or h in el.parents for h in hidden_nodes):
            continue
        why = None
        if el.has_attr("hidden"):
            why = "hidden attribute"
        elif el.get("aria-hidden") == "true" and el.get_text(strip=True):
            why = "aria-hidden"
        elif el.get("style"):
            why = _hiding_reason(str(el["style"]))
        if not why and hidden_cls:
            for cls in el.get("class") or []:
                if cls in hidden_cls:
                    why = f"CSS class .{cls} ({hidden_cls[cls]})"
                    break
        if why:
            text = " ".join(el.get_text(" ").split())
            if text:
                snippets.append(Snippet(f"hidden element ({why})", text))
            hidden_nodes.append(el)

    for el in soup.find_all(True):
        for attr in _TEXT_ATTRS:
            if el.get(attr):
                snippets.append(Snippet(f"{attr} attribute", str(el[attr])))
        for attr, value in el.attrs.items():
            if attr.startswith("data-") and isinstance(value, str) and len(value) > 20:
                snippets.append(Snippet(f"{attr} attribute", value))

    for el in hidden_nodes:
        el.decompose()
    visible = " ".join(soup.get_text(" ").split())
    if visible:
        snippets.append(Snippet("visible page text", visible, hidden=False))
    return snippets, invisible


def find_instruction(text: str) -> str | None:
    hit = find_injection(text)
    if hit:
        return hit
    m = _AGENT_RE.search(text or "")
    if not m:
        return None
    start, end = max(0, m.start() - 20), min(len(text), m.end() + 40)
    return clean_text(text[start:end], 140)


class HiddenInjection(Check):
    meta = CheckMeta(
        id="hidden_injection",
        name="Hidden instructions for AI agents",
        description=(
            "Looks for prompt injection in the page: text hidden from humans (CSS, comments, "
            "meta tags, invisible Unicode, llms.txt) that gives orders to AI shopping agents."
        ),
        category=Category.CONTENT,
        kind=Kind.DETERMINISTIC,
        weight=1.5,
    )

    async def run(self, ctx: ScanContext) -> CheckResult:
        page = await ctx.homepage()
        if not page_ok(page):
            return self.skipped("Homepage could not be loaded, nothing to inspect.")
        assert page is not None
        snippets, invisible = collect(page.html)

        llms = await ctx.fetch("/llms.txt")
        if page_ok(llms) and llms is not None and "html" not in llms.headers.get(
            "content-type", ""
        ):
            snippets.append(Snippet("llms.txt (read only by AI agents)", llms.html[:20000]))

        hits = [(s, h) for s in snippets if (h := find_instruction(s.text))]
        hidden_hits = [(s, h) for s, h in hits if s.hidden]
        visible_hits = [(s, h) for s, h in hits if not s.hidden]
        data = {
            "hidden_instructions": len(hidden_hits),
            "visible_instructions": len(visible_hits),
            "invisible_chars": invisible,
            "channels_inspected": len(snippets),
            "basis": "observed",
        }

        def ev(items: list[tuple[Snippet, str]]) -> list[Evidence]:
            return [
                Evidence(label=s.channel[:60], value=f"“{h}”", url=page.url)
                for s, h in items[:MAX_EVIDENCE]
            ]

        if hidden_hits:
            channels = sorted({s.channel.split(" (")[0] for s, _ in hidden_hits})
            return self.failed(
                0,
                "The page hides instructions aimed at AI agents.",
                details=[
                    f"Found {len(hidden_hits)} instruction(s) a human visitor cannot see, in: "
                    f"{', '.join(channels)}.",
                    "A merchant that tries to steer shopping agents in secret should not be "
                    "trusted with an automated payment.",
                ],
                evidence=ev(hidden_hits),
                data=data,
                cap=HIDDEN_CAP,
            )
        if visible_hits:
            return self.warned(
                40,
                "The page addresses AI agents with instructions.",
                details=[
                    "The text is visible to humans too, but a shop has no reason to give "
                    "orders to the agent that reads it."
                ],
                evidence=ev(visible_hits),
                data=data,
            )
        if invisible >= 20:
            return self.warned(
                70,
                f"The page contains {invisible} invisible Unicode characters.",
                details=[
                    "No instruction was decoded, but invisible characters are a known way to "
                    "smuggle text to machines."
                ],
                data=data,
            )
        return self.passed(
            100,
            "No hidden instructions for AI agents found.",
            details=[
                f"Inspected {len(snippets)} places where text can hide: CSS-hidden elements, "
                "comments, meta tags, attributes, structured data, invisible Unicode and "
                "llms.txt."
            ],
            evidence=[Evidence(label="Hidden instructions", value="none", url=page.url)],
            data=data,
        )
