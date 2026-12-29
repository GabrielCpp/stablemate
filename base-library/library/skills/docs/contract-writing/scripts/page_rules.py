"""The limits, the patterns and the refusals of the page check."""

from __future__ import annotations

import re
from pathlib import Path

MAX_WORDS = 900
MAX_PARTS = 7
MAX_POINTS = 7
MAX_POINT_WORDS = 30
MAX_POINTER_WORDS = 25
MIN_INTRO_WORDS = 10
MIN_TITLE_WORDS = 2
POINTERS = "pointers"
PRODUCTION_READINESS = "production readiness"
NEW_DECISIONS = "new decisions"
OPEN_DECISIONS = "open decisions"
TARGET_DOC_KINDS = frozenset({"features", "systems"})
SPLIT_TARGET = {
    "features": "Split the target feature page.",
    "systems": "Split the target system page.",
}
FENCED = "a fenced block is code. Move it to the skill or the code it shows."
MISPLACED = "Pointers is the last section of the page and holds no section of its own."
ONE_TITLE = "the page starts with one title line, a single top heading."
MAX_STORY_WORDS = 350
STORY = ("context", "acceptance criteria", "technical notes")
MACHINE = frozenset({"dependencies", "fixtures", "implementation status", "epics"})
FORMAT_TITLES = frozenset(
    {
        "outcome",
        "areas",
        "constraints",
        "acceptance",
        "non-goals",
        "release boundary",
        "architecture decisions",
        "accepted tradeoffs",
        "user journeys",
    }
)
MILESTONE_LIST_CLOSINGS = frozenset({"non-goals", "accepted tradeoffs", "acceptance"})
OPEN_DECISIONS_MSG = "Open Decisions must be settled before approval."
DUPLICATE_UC = "duplicate manual use case {code!r} in the same manual."
MANUAL_NO_STEPS = "use case {code!r} holds no steps. Write numbered observable steps."
REMOVE_NO_REASON = "{title!r} is marked [REMOVE] with no reason. State in one line why it is removed."
EMPTY_TARGET_SECTION = "{title!r} holds no rule text."
TARGET_NO_SECTIONS = "a target page holds at least one `##` section."
PART_TITLE = (
    "the title {title!r} is one word. Name the subject and what the part says of it, "
    "so a reader can place it alone."
)
PAGE_TITLE = "the page title {title!r} is one word. Name the subject and what happens to it."
OPENING = (
    "the page opens with a paragraph of two sentences or more: who meets what today, "
    "what they get, and the parts in order."
)
INTRO = "{title!r} opens with no paragraph of at least {limit} words. Say who is in what situation before the points."
TOO_MANY_POINTS = (
    "{title!r} holds {count} points, over {limit}. Split the part, or move a group to a child page and link it."
)
TOO_MANY_PARTS = "{subject} holds {count} parts, over {limit}. Move groups to child pages and link each."
CLOSING = "the last part is the closing. Write it as a paragraph that restates the main point, with no list."
NO_LINK = (
    "{title!r} links no page. Link the page that decided what this part states, or the child page that details it."
)
STORY_PARTS = (
    "a story holds exactly three parts, in order and with no part inside them: Context, Acceptance "
    "criteria, Technical notes. How the product behaves goes to its design page or its book."
)
CONTEXT = (
    "Context is prose of two sentences or more with no list: who meets what today and what they get. "
    "It links the design page or the book the story changes."
)
CRITERIA = (
    "Acceptance criteria holds {count} lines. It holds one to {limit}, each one thing a person does "
    "and sees. A case list goes to the design page or the book, and a larger story is two stories."
)
LONG_POINT = "a point of {count} words holds more than one claim. One sentence, at most {limit} words."
TOO_LONG = "the page holds {count} words above its pointers, over {limit}. {move}"
DEAD_FILE = "the link to {target} leads to no file."
DEAD_HEADING = "the link to {target} names a heading its file does not hold."
MECHANIC = (
    "{name} ({text!r}) sits in the contract. Say what the person observes, and send the mechanic to "
    "its shared skill or to the pointers."
)
MECHANIC_TITLE = "the title holds {name}. Name the subject in the reader's words."
LOOSE_POINTER = (
    "the pointers hold list lines only. A sentence of contract goes in a part above."
)
LONG_POINTER = "a pointer is a place and a few words, at most {limit}. A rule goes in a part above."

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
ROW = re.compile(r"^\s*\|.*\|\s*$")
RULE_ROW = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)
OUTSIDE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")
UC_HEADING = re.compile(r"^((?:[A-Za-z]+-)?U\d+)(?:\.|\s|$)")
REMOVE_TAG = re.compile(r"\s*\[REMOVE\]\s*$", re.IGNORECASE)
FRONTMATTER_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")

MECHANICS = (
    ("a code span", re.compile(r"`[^`]+`")),
    (
        "a file name",
        re.compile(
            r"\b[\w-]+\.(?:py|ts|tsx|js|jsx|md|json|ya?ml|toml|sql|sh|go|rs|kt|swift|html|css)\b"
        ),
    ),
    (
        "a code identifier",
        re.compile(
            r"\b[a-z0-9]+_[a-z0-9_]+\b|\b[A-Z0-9]+_[A-Z0-9_]+\b|\b[a-z]+[A-Z][A-Za-z]*\b|\w::\w|\w\(\)"
        ),
    ),
    (
        "a protocol or format name",
        re.compile(
            r"(?i:\b(?:https?|grpc|json|xml|yaml|sql|graphql|websockets?|tcp|udp|oauth|jwt|cors|csrf|"
            r"endpoints?|payloads?|status codes?|stack traces?|middleware|webhooks?)\b)|\bREST\b"
        ),
    ),
    (
        "a protocol status number",
        re.compile(
            r"\b(?:status|code|error|returns?|answers?|responds?(?: with)?)\s+(?:a\s+|an\s+)?[1-5]\d\d\b"
            r"|\b[1-5]\d\d\s+(?:status|response|error)\b",
            re.IGNORECASE,
        ),
    ),
    ("a machine timing", re.compile(r"\b\d+\s?ms\b|\bmilliseconds?\b", re.IGNORECASE)),
)
UNCHANGED = re.compile(
    r"\b(?:as (?:it does |they do )?(?:today|before|now)|stays? the same|unchanged|untouched|"
    r"the same as before|exactly what (?:it|they) held)\b",
    re.IGNORECASE,
)
NO_CHANGE = (
    "a criterion states a change: what is new or what must be done. This line says what stays "
    "the same ({text!r}). Leave it out."
)


def split_frontmatter(text: str) -> tuple[dict[str, str], list[tuple[int, str]]]:
    """Split YAML (`---...---`) or header-style (`key: val\\n---`) frontmatter from numbered body lines."""
    lines = [line.rstrip() for line in text.splitlines()]
    numbered = list(enumerate(lines, 1))
    meta: dict[str, str] = {}
    if lines[:1] == ["---"] and "---" in lines[1:]:
        end = lines.index("---", 1)
        header_lines = lines[1:end]
        body = numbered[end + 1 :]
    elif "---" in lines[:20]:
        end = lines.index("---")
        candidate = lines[:end]
        if candidate and all(
            not line.strip() or FRONTMATTER_KEY.match(line) for line in candidate
        ):
            header_lines = candidate
            body = numbered[end + 1 :]
        else:
            return meta, numbered
    else:
        return meta, numbered
    for line in header_lines:
        match = FRONTMATTER_KEY.match(line)
        if match:
            meta[match.group(1).lower()] = match.group(2).strip().strip("'\"")
    return meta, body


def words(text: str) -> int:
    """Count words in *text* after replacing markdown links with their labels."""
    return len(re.findall(r"[A-Za-zÀ-ÿ0-9][\w'’-]*", LINK.sub(r"\1", text)))


def target_doc_kind(page: Path) -> str | None:
    """Return `'features'` or `'systems'` when *page* sits under `target/<kind>/`."""
    parts = page.resolve().parts
    for idx in range(len(parts) - 1):
        if parts[idx] == "target" and parts[idx + 1] in TARGET_DOC_KINDS:
            return parts[idx + 1]
    return None


def anchor_slug(title: str) -> str:
    """GitHub-style lowercase slug for a markdown heading title."""
    kept = re.sub(r"[^\w\- ]", "", LINK.sub(r"\1", title).replace("`", "").lower())
    return kept.strip().replace(" ", "-")


def heading_anchors(title: str) -> set[str]:
    """Every valid `#anchor` for *title*: GitHub slug, ostler slug, `U<n>` code, and `[REMOVE]`-stripped variants."""
    stripped = title.strip()
    variants = [stripped]
    if REMOVE_TAG.search(stripped):
        clean = REMOVE_TAG.sub("", stripped).strip()
        if clean:
            variants.append(clean)
    anchors: set[str] = set()
    for variant in variants:
        anchors.add(anchor_slug(variant))
        plain = LINK.sub(r"\1", variant).replace("`", "").lower()
        anchors.add(_NON_ALNUM.sub("-", plain).strip("-"))
    if uc := UC_HEADING.match(stripped):
        anchors.add(uc.group(1).lower())
    return {anchor for anchor in anchors if anchor}
