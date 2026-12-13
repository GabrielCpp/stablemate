"""The limits, the patterns and the refusals of the page check."""

import re

MAX_WORDS = 900
MAX_PARTS = 7
MAX_POINTS = 7
MAX_POINT_WORDS = 30
MAX_POINTER_WORDS = 25
MIN_INTRO_WORDS = 10
MIN_TITLE_WORDS = 2
POINTERS = "pointers"
NEW_DECISIONS = "new decisions"
FENCED = "a fenced block is code. Move it to the skill or the code it shows."
MISPLACED = "Pointers is the last section of the page and holds no section of its own."
ONE_TITLE = "the page starts with one title line, a single top heading."
MAX_STORY_WORDS = 350
STORY = ("context", "acceptance criteria", "technical notes")
MACHINE = frozenset({"dependencies", "fixtures", "implementation status", "epics"})
FORMAT_TITLES = frozenset({"outcome", "areas", "constraints", "acceptance", "non-goals"})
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
