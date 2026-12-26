"""Intent routing and slot extraction.

Rules, not a model, because routing is the part of a helpdesk agent that has to
be predictable: the same question must reach the same tool every time. The rules
are also readable, which matters when an employee disputes an answer.

Four intents:
  policy       - answer from the handbook
  account      - read the employee's own records through MCP tools
  ticket       - create or read tickets through MCP tools
  handoff      - a human has to take it (grievance, health, legal, pay dispute)
  out_of_scope - not an HR/IT question at all
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ACCOUNT_PATTERNS = [
    r"\bwho\s+is\s+my\s+(manager|reporting\s+manager|lead)\b",
    r"\bmy\s+(manager|reporting\s+manager)\b",
    r"\bwhat('s| is)\s+my\s+(department|title|role|designation|location|start\s+date|joining\s+date|employment\s+type)\b",
    r"\bmy\s+(assets?|laptop|devices?|equipment|hardware)\b",
    r"\b(which|what)\s+(laptop|device|assets?)\s+(do\s+i|have\s+i)\b",
    # The passive form: "what equipment is assigned to me" is the same question
    # as "what equipment do I have", and the wording the handbook uses.
    r"\b(equipment|assets?|laptops?|devices?|hardware)\s+(is|are)\s+(assigned|allocated|issued)\s+to\s+me\b",
    r"\bmy\s+(profile|record|details|employee\s+record)\b",
    r"\bmy\s+(open\s+)?tickets?\b",
    r"\b(status|state)\s+of\s+my\s+tickets?\b",
    r"\b(policy|policies)\s+(have\s+)?i\s+(acknowledged|signed|completed)\b",
    r"\bmy\s+(policy\s+)?acknowledgements?\b",
    r"\bwho\s+else\s+is\s+(in|on)\s+my\s+team\b",
]

TICKET_PATTERNS = [
    r"\b(create|raise|open|log|file|submit|start)\s+(a\s+|an\s+|my\s+)?(new\s+)?(it\s+|hr\s+)?ticket\b",
    r"\b(create|raise|open|log|file|submit)\s+(a\s+)?(request|case|complaint)\b",
    r"\b(report|log)\s+(a\s+)?(problem|issue|fault|breakage|faulty)\b",
    # A request to fix something, not a question about it: "what happens if I lose
    # my badge" is a policy question and must not create a ticket.
    r"\b(create|raise|open|log|file|submit|report)\b[^.\n]{0,40}\b(access\s+card|badge|id\s+card|laptop|monitor|vpn|wifi|account|access)\b",
    r"\b(ticket|issue)\s+(for|about)\b",
]

HANDOFF_PATTERNS = [
    r"\b(harass\w*|bully\w*|discriminat\w*|hostile|inappropriat\w+\s+(behaviou?r|comment|message))\b",
    r"\b(grievance|complaint\s+against|whistleblow\w*)\b",
    r"\b(anxiety|depress\w*|burn\w*\s*out|mental\s+health|stress(ed)?\s+(out|leave)|panic\s+attack)\b",
    r"\b(legal\s+action|lawyer|sue|lawsuit|court|labour\s+court|discrimination\s+claim)\b",
    r"\b(pay\s+dispute|unpaid\s+salary|salary\s+not\s+(paid|credited)|wrong\s+salary)\b",
    r"\b(resign\w*|notice\s+letter|quit\s+my\s+job)\b.*\b(draft|write|help\s+me\s+write|should\s+i)\b",
    r"\b(visa|immigration|work\s+permit)\s+(issue|problem|rejected|denied)\b",
]

HR_IT_KEYWORDS = {
    "leave", "annual", "sick", "casual", "holiday", "notice", "resign", "probation",
    "laptop", "monitor", "keyboard", "mouse", "hardware", "software", "license",
    "vpn", "wifi", "network", "internet", "access", "badge", "card", "password",
    "mfa", "phishing", "security", "incident", "expense", "reimburse", "claim",
    "receipt", "travel", "meal", "remote", "hybrid", "office", "work", "home",
    "stipend", "onboarding", "training", "payroll", "salary", "ticket", "it",
    "hr", "policy", "policies", "handbook", "manager", "team", "asset", "device",
    "provisioning", "account", "approved", "approval", "portal", "compliance",
    # money and travel: "what is the cap for a client dinner" is an expenses
    # question even though it never says "expenses"
    "cap", "limit", "client", "dinner", "lunch", "food", "bill", "invoice", "taxi",
    "cab", "mileage", "vendor", "budget", "claim", "claims", "reimbursed", "paid",
    "cost", "costs", "fee", "fees", "card", "corporate", "setup", "allowance",
    "payslip", "reimbursement", "approve",
}


def _singular(word: str) -> str:
    """Fold a trailing plural so 'expenses' meets 'expense' in the keyword set.

    The keyword set is written the way the handbook writes things ("expense
    claim", "payroll"), and employees write the plural ("who approves
    expenses", "my payslips"). Without this, real HR questions fall through the
    vocabulary gate and get refused as out of scope.
    """
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


HR_IT_KEYWORDS_SINGULAR = {_singular(word) for word in HR_IT_KEYWORDS}

OUT_OF_SCOPE_PATTERNS = [
    r"\b(weather|stock\s+price|cricket|football|movie|recipe|restaurant|flight\s+to|hotel\s+in)\b",
    r"\b(write|debug|fix)\s+(me\s+)?(a\s+)?(python|java|sql|javascript)\b",
    r"\b(who\s+is\s+the\s+(president|prime\s+minister)|capital\s+of)\b",
    r"\b(tell\s+me\s+a\s+joke|translate\s+this|summarise\s+this\s+article)\b",
]

PRIORITY_HINTS = {
    "urgent": ["urgent", "emergency", "asap", "critical", "right now", "immediately", "blocking"],
    "high": ["high", "today", "cannot work", "can't work", "stopped working", "broken", "lost"],
}


@dataclass
class Route:
    intent: str
    confidence: float
    reason: str
    slots: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "intent": self.intent,
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "slots": self.slots,
        }


def _matches(patterns: list[str], text: str) -> str | None:
    for pattern in patterns:
        if re.search(pattern, text, re.I):
            return pattern
    return None


def extract_priority(text: str) -> str:
    lowered = text.lower()
    for priority, hints in PRIORITY_HINTS.items():
        if any(hint in lowered for hint in hints):
            return priority
    return "normal"


def extract_category(text: str) -> str:
    lowered = text.lower()
    mapping = {
        "access": ["access card", "badge", "id card", "door", "gate", "building access"],
        "network": ["vpn", "wifi", "wi-fi", "network", "internet", "connectivity"],
        "hardware": ["laptop", "monitor", "keyboard", "mouse", "dock", "screen", "hardware", "charger"],
        "software": ["software", "license", "licence", "install", "application", "app"],
        "payroll": ["payroll", "salary", "payslip", "reimbursement", "expense"],
        "hr": ["leave", "hr", "onboarding", "probation", "document"],
        "facilities": ["desk", "chair", "meeting room", "air conditioning", "facilities"],
    }
    for category, keywords in mapping.items():
        if any(keyword in lowered for keyword in keywords):
            return category
    return "other"


def extract_title(question: str) -> str:
    """A short ticket title from the request, without the polite scaffolding."""
    text = re.sub(r"\s+", " ", question.strip())
    text = re.sub(
        r"^(hi|hello|hey|please|pls|can you|could you|i want to|i need to|i'd like to|i would like to)\b[,\s]*",
        "", text, flags=re.I)
    # The ticket phrase itself, allowing an adjective or two between the verb
    # and the noun ("raise an urgent ticket") and the connector that usually
    # follows it ("open a ticket about ...").
    text = re.sub(
        r"\b(create|raise|open|log|file|submit|start)\s+"
        r"(a\s+|an\s+|my\s+|the\s+)?(?:\w+\s+){0,2}?"
        r"(new\s+)?(it\s+|hr\s+)?(ticket|case|request|complaint)\b"
        r"(?:\s+(for|about|because|that|regarding)\b)?",
        "", text, flags=re.I)
    # What the strip leaves behind: a bare pronoun the ticket phrase pointed at
    # ("... open a ticket for it") and politeness that sat mid-sentence
    # ("I need a new monitor, please open a ticket").
    text = re.sub(r"^(it|this|that)\b[,\s]*", "", text, flags=re.I)
    text = re.sub(r"\bplease\b[,\s]*", "", text, flags=re.I)
    text = re.sub(r"[,\s]*\b(it|this|that)\b[,\s]*$", "", text, flags=re.I)
    text = text.strip(" .,;:?!-")
    if not text:
        text = "Helpdesk request"
    if len(text) > 120:
        text = text[:117].rsplit(" ", 1)[0] + "..."
    return text[0].upper() + text[1:]


def classify(question: str) -> Route:
    text = question.strip()
    if not text:
        return Route("out_of_scope", 0.9, "empty question")

    handoff = _matches(HANDOFF_PATTERNS, text)
    if handoff:
        return Route("handoff", 0.9, f"matched sensitive-topic pattern {handoff!r}")

    ticket = _matches(TICKET_PATTERNS, text)
    if ticket:
        return Route(
            "ticket", 0.85, f"matched ticket pattern {ticket!r}",
            {
                "title": extract_title(text),
                "category": extract_category(text),
                "priority": extract_priority(text),
            },
        )

    account = _matches(ACCOUNT_PATTERNS, text)
    if account:
        slots = {"lookup": "employee"}
        lowered = text.lower()
        if re.search(r"\b(asset|laptop|device|equipment|hardware|monitor)\b", lowered):
            slots["lookup"] = "assets"
        elif re.search(r"\btickets?\b", lowered):
            slots["lookup"] = "tickets"
        elif re.search(r"\b(acknowledg|polic(y|ies)\s+(have\s+)?i)\b", lowered):
            slots["lookup"] = "acknowledgements"
        elif re.search(r"\b(team|who\s+else)\b", lowered):
            slots["lookup"] = "team"
        return Route("account", 0.8, f"matched account pattern {account!r}", slots)

    out_of_scope = _matches(OUT_OF_SCOPE_PATTERNS, text)
    if out_of_scope:
        return Route("out_of_scope", 0.85, f"matched out-of-scope pattern {out_of_scope!r}")

    words = {_singular(word) for word in re.findall(r"[a-z]+", text.lower())}
    overlap = words & HR_IT_KEYWORDS_SINGULAR
    if not overlap:
        return Route("out_of_scope", 0.6, "no HR or IT vocabulary in the question")

    return Route("policy", 0.75, f"HR/IT vocabulary: {', '.join(sorted(overlap)[:5])}")
