#!/usr/bin/python3
"""
PreToolUse hook: Claude never spends money or destroys an account on its own.

User rule (2026-10-25): when Claude drives Chrome, the desktop or a device, a
step that could cost money or wipe something (buy, subscribe, pay, delete an
account) must wait for the user's yes. Caught the same day: five blind remote
presses on the Fire TV landed on HBO Max's paid sign-up button.

How it decides, per tool call:
  - card number typed anywhere            -> deny (Claude never enters one)
  - paid / destructive words in what the action does (action_summary, typed
    text, URL, script)                     -> deny: back out now, find a way with
                                              no payment, no deletion and no
                                              credentials; only if none exists,
                                              stop with an IRREDUCIBLE line
    (User, 2026-10-25: "it doesn't even need to wait for me" — no prompt.)
  - a click / key / type with no action_summary -> deny until it says what it does
Phone (adb) commands: phone.py.
Read-only actions (screenshot, scroll, find, read_page …) pass untouched.

Self-test: python3 spend-guard.py --selftest
"""
from __future__ import annotations

import json
import re
import sys
from hook_common import hook_payload

MONEY = re.compile(
    r"\b(buy|purchas\w*|pay(ing|ment)?|checkout|check\s+out|plac\w*\s+(the\s+|an?\s+|your\s+)?order|order\s+now|"
    r"subscri\w+|free\s+trial|start\s+(the\s+)?trial|rent|upgrade\s+(to|plan)|1-click|"
    r"add\s+(a\s+)?(card|payment)|send\s+money|transfer|withdraw\w*|donat\w*|tip|"
    r"kauf\w*|bestell\w*|kostenpflichtig\w*|zahlungspflichtig\w*|abonnier\w*|abo|leih\w*|"
    r"bezahl\w*|zahlung\w*|probemonat|überweis\w*|spende\w*|jetzt\s+testen)\b",
    re.I,
)
DESTROY = re.compile(
    r"\b((delete|close|deactivate|cancel|terminate|remove)\s+(my\s+|your\s+|the\s+|this\s+)?"
    r"(account|profile|subscription|membership|plan)|permanently\s+delete|delete\s+(all|forever)|"
    r"empty\s+(the\s+)?(trash|bin)|factory\s+reset|wipe|"
    r"konto\s+(löschen|schließen|kündigen)|kündig\w*|endgültig\s+löschen|werkseinstellung\w*)\b",
    re.I,
)
# A URL path follows a host or a quote ("amazon.de/gp/buy", '/checkout'), never a space:
# a JS regex literal like `/upgrade/i` (reading a switch's firmware page) is not a URL.
MONEY_URL = re.compile(
    r"(?<=[\w.\-'\"`])(/checkout|/gp/buy|/buy/|/payment|/billing|/subscribe|/upgrade|/purchase|"
    r"paypal\.com/(checkoutnow|webapps)|pay\.google\.com|/close-?account|/delete-?account)",
    re.I,
)

# The user's own dev sites: opening a page there costs nothing (a Pay button there
# only reaches a payment provider's test mode). Only the navigation passes; clicks
# and typing on those pages are still checked like anywhere else.
OWN_DEV_HOST = re.compile(r"^https?://([\w-]+\.)*(home\.arpa|localhost)(:\d+)?(/|$)|^https?://dev\.example\.com(/|$)", re.I)

# Setup is code (user, 2026-12-09: "never ever click GUI to set up things"; Claude clicked through the Azure
# portal to make a Speech resource): a cloud console is no place to build. Provider CLI or OpenTofu in a repo
# script; the user's sign-in, secret or payment is a pause in that script. ~/.claude/lessons/iac-hitl-plus.md
CONSOLE = re.compile(
    r"^https?://([\w-]+\.)*(portal\.azure\.com|entra\.microsoft\.com|console\.cloud\.google\.com|"
    r"console\.aws\.amazon\.com|dash\.cloudflare\.com|console\.hetzner\.(cloud|com)|dashboard\.stripe\.com|"
    r"console\.scaleway\.com|cloud\.digitalocean\.com)(/|$|\?|#)",
    re.I,
)

READ_ONLY_TOOLS = re.compile(
    r"(find|read_page|get_page_text|tabs_context\w*|tabs_close\w*|read_console\w*|"
    r"read_network\w*|list_connected_browsers|select_browser|switch_browser|shortcuts_list|"
    r"gif_creator|screenshot|zoom|list_\w+)$"
)
READ_ONLY_ACTIONS = {"screenshot", "wait", "scroll", "zoom", "scroll_to", "hover", "mouse_move", "cursor_position"}
ACTING_ACTIONS = {"left_click", "right_click", "double_click", "triple_click", "left_click_drag", "key", "type"}


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for d in reversed(digits):
        n = int(d)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        total, alt = total + n, not alt
    return total % 10 == 0


def has_card_number(text: str) -> bool:
    for m in re.finditer(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)", text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits):
            return True
    return False


def decide(tool: str, inp: dict) -> tuple[str, str]:
    """Return ("allow"|"ask"|"deny", reason)."""
    short = tool.split("__")[-1]
    action = str(inp.get("action", ""))
    if short == "resize_window":
        return "deny", (
            "BLOCKED: never resize the user's Chrome to check a screen size (its window may be full screen or tiled). "
            "Any screen at any size: the `safari` tool (Safari's engine; opens as the kitchen iPad, 1024 x 768) or the "
            "`pixel` tool (Chrome's engine; opens as a Pixel 7). Set the size with browser_resize. Rule: ~/.claude/CLAUDE.md."
        )
    if READ_ONLY_TOOLS.search(short) or action in READ_ONLY_ACTIONS:
        return "allow", ""
    if short in ("navigate", "tabs_create_mcp") and CONSOLE.match(str(inp.get("url", ""))):
        return "deny", (
            "setup-is-code BLOCKED: no clicking in a cloud console. Read ~/.claude/lessons/iac-hitl-plus.md, then build "
            "it with the provider CLI or OpenTofu in a repo script (make setup-<thing>); the user's sign-in, secret or "
            "payment is a one-line pause in that script."
        )
    if short == "navigate" and OWN_DEV_HOST.match(str(inp.get("url", ""))):
        return "allow", ""

    blob = json.dumps(inp, ensure_ascii=False)
    if has_card_number(blob):
        return "deny", "spend-guard: that looks like a card number. Claude never types one; the user enters payment details."

    summary = str(inp.get("action_summary", ""))
    if action in ACTING_ACTIONS and not summary.strip() and "claude-in-chrome" in tool:
        return "deny", "spend-guard: set action_summary (what this click/key/type does) so the guard can check it, then retry."

    for rx in (MONEY, DESTROY, MONEY_URL):
        hit = rx.search(blob)
        if hit:
            what = summary or str(inp.get("url") or inp.get("text") or inp.get("value") or "")[:160]
            return "deny", _back_out(f"{what or short!r} may cost money or delete something (matched {hit.group(0)!r})")
    return "allow", ""


def _back_out(what: str) -> str:
    return (
        f"spend-guard BLOCKED: {what}.\n"
        "1. Back out now: Escape / Back / close the dialog. Don't press anything on that screen.\n"
        "2. Find a way that pays nothing, deletes nothing and needs no credentials: a free or\n"
        "   read-only path, a setting instead of a purchase, a restart or cache clear instead of\n"
        "   a data wipe, a different menu entry, an API or CLI that only reads.\n"
        "3. Only if no such way exists: stop and say so on an 'IRREDUCIBLE:' line that names the\n"
        "   ways you tried and why each failed. Paying, deleting or entering credentials is then the\n"
        "   user's own step."
    )


def _emit(decision: str, reason: str) -> None:
    if decision == "allow":
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }}))


def _selftest() -> int:
    C = "mcp__claude-in-chrome__computer"
    cases = [
        (C, {"action": "left_click", "ref": "ref_3", "action_summary": "Opens the Filters menu"}, "allow"),
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Clicks Jetzt kostenpflichtig anmelden"}, "deny"),
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Places the order for the laptop stand"}, "deny"),
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Confirms Delete my account"}, "deny"),
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Clicks Abonnieren on the channel"}, "deny"),
        (C, {"action": "left_click", "coordinate": [1, 2]}, "deny"),
        (C, {"action": "screenshot"}, "allow"),
        (C, {"action": "scroll", "coordinate": [1, 2], "scroll_direction": "down"}, "allow"),
        (C, {"action": "type", "text": "4111 1111 1111 1111", "action_summary": "Types into the field"}, "deny"),
        (C, {"action": "type", "text": "invoice 2026-10-25 #12345", "action_summary": "Types the search"}, "allow"),
        # words that look close but are not money
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Shows the display settings payload"}, "allow"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://www.amazon.de/gp/buy/spc/handlers/display.html"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://www.amazon.de/gp/video/settings"}, "allow"),
        ("mcp__claude-in-chrome__find", {"query": "buy now button"}, "allow"),
        ("mcp__claude-in-chrome__form_input", {"ref": "r1", "value": "18", "action_summary": "Sets the age limit to 18"}, "allow"),
        ("mcp__claude-in-chrome__javascript_tool", {"text": "document.querySelector('#buy-now').click()"}, "deny"),
        # a JS regex literal is not a URL path (switch firmware page, 2026-10-25)
        ("mcp__claude-in-chrome__javascript_tool", {"text": "[...document.querySelectorAll('input')].find(x => /upgrade/i.test(x.value))"}, "allow"),
        ("mcp__claude-in-chrome__javascript_tool", {"text": "fetch('/checkout', {method: 'POST'})"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://example.com/upgrade?plan=pro"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://dev.example.com/send/checkout?carrier=demo"}, "allow"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://myapp-dev.home.arpa/send/checkout"}, "allow"),
        ("mcp__claude-in-chrome__navigate", {"url": "http://localhost:5173/checkout"}, "allow"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://dev.example.com.evil.com/checkout"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://shop.example/home.arpa/checkout"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://example.com/send/checkout"}, "deny"),
        (C, {"action": "left_click", "coordinate": [1, 2], "action_summary": "Clicks Pay on dev.example.com"}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://portal.azure.com/#create/Microsoft.CognitiveServicesSpeechServices"}, "deny"),
        ("mcp__claude-in-chrome__tabs_create_mcp", {"url": "https://dash.cloudflare.com/abc/dns"}, "deny"),
        ("mcp__claude-in-chrome__tabs_create_mcp", {}, "allow"),
        ("mcp__claude-in-chrome__resize_window", {"width": 1024, "height": 768, "tabId": 1}, "deny"),
        ("mcp__claude-in-chrome__navigate", {"url": "https://learn.microsoft.com/azure/ai-services/speech-service/"}, "allow"),
    ]
    ok = True
    for tool, inp, want in cases:
        got, _ = decide(tool, inp)
        good = got == want
        ok = ok and good
        print(f"  [{'OK ' if good else 'FAIL'}] want={want:5} got={got:5} {tool.split('__')[-1]} {json.dumps(inp)[:70]}")
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()
    data = hook_payload()
    if not data:
        return 0
    _emit(*decide(str(data.get("tool_name", "")), data.get("tool_input") or {}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
