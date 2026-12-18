#!/usr/bin/env python3
"""ux_baseline — the top-tier UX floor for EVERY kind of app, mechanically.

Rule cards (the why + the judgment half):
  web/mobile-first  ~/.claude/lessons/ui-design-baseline.md  [rule:ux-baseline] [rule:mobile-first]
  forms             ~/.claude/lessons/forms-ux-baseline.md   [rule:input-widgets]
  CLI / TUI         ~/.claude/lessons/cli-ux-baseline.md     [rule:cli-ux]
  desktop           ~/.claude/lessons/desktop-ux-baseline.md [rule:desktop-ux]

ONE source, its enforcers:
  * ~/.claude/hooks/ux-guard.py — PostToolUse: the edited file
  * this file as a commit check  — copied into a repo by /install-lint-rails

MEDIUMS (detected, several can apply to one repo):
  web      any stack — React/Vue/Svelte/Solid/Angular/Astro/htmx/plain HTML/Go
           templates. File rules: right widget per field, mobile-first (unprefixed
           = phone, dvh, no overflow widths, no hover-only, 44px targets, 16px
           inputs), no confirm()/"Submit"/"Loading…", boxed lazy images, focus
           rings, URL state, Intl money. App rules: toasts, skeletons, retry,
           offline, reduced motion, titles, colour modes, Cmd+K, and on phones-
           capable apps viewport/theme-color/touch icon/manifest/safe-area.
  cli      Python/Go/Rust/shell. Errors on stderr, colour only on a TTY with
           NO_COLOR honoured, prompts never hang a pipe, --help with examples,
           --version.
  tui      Bubble Tea/Textual/Ratatui/curses/Ink: a ? help screen, q/Esc quit.
  desktop  Electron/Tauri (web rules + window state, app menu, single instance);
           SwiftUI/AppKit (menu commands + shortcuts).

Exempt: components/ui (shadcn) and components/fields (widget wrappers),
vendored/build dirs, tests, stories. No escape comment — fix the code, or fix
THIS file (with a selftest case) when a rule is wrong.

Usage: python3 ux_baseline.py [DIR]   exit 0 clean / 1 hits   (--selftest)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

# A pre-commit hook runs with Git's GIT_DIR and GIT_INDEX_FILE set; with them, `git rev-parse
# --show-toplevel` answers the current folder and `git ls-files` lists the wrong tree. Every git
# call here finds its repo from its own cwd.
for _var in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
    os.environ.pop(_var, None)

MARKUP_EXT = (".tsx", ".jsx", ".vue", ".svelte", ".astro", ".html", ".templ",
              ".gohtml", ".tmpl", ".hbs", ".erb", ".ejs")
STYLE_EXT = (".css", ".scss")
CLI_EXT = (".py", ".go", ".rs", ".sh", ".bash", ".zsh")
UI_EXT = MARKUP_EXT  # kept for callers
EXEMPT = re.compile(
    r"(^|/)(node_modules|dist|build|target|vendor|\.venv|venv|\.archive[\w.-]*|\.git|design/explore)/"
    r"|(^|/)components/(ui|fields)/"
    r"|(^|/)ux_baseline\.py$"  # this file's selftest fixtures are deliberate violations
    r"|\.(test|spec|stories)\.[jt]sx?$|_test\.go$|(^|/)test_[^/]*\.py$|(^|/)(__tests__|e2e|tests?|fixtures?)/"
)
# Claude's per-session scratchpad (throwaway probes, mockups, fixtures) — never an app.
# Matched on the ABSOLUTE path: find_root() makes the scratchpad itself the root.
SCRATCH = re.compile(r"/claude-\d+/[^/]+/[^/]+/scratchpad/")
ROOT_MARKERS = ("package.json", "go.mod", "pyproject.toml", "Cargo.toml", "Package.swift", "setup.py")
WEB_DEPS = re.compile(
    r'"(react|preact|vue|svelte|solid-js|@angular/core|astro|lit|htmx\.org|alpinejs|next|nuxt'
    r'|@sveltejs/kit|electron|@tauri-apps/api|vite)"\s*:'
)
TEST_FILE = re.compile(r"\.(test|spec)\.[jt]sx?$|(^|/)(e2e|__tests__)/")

# ---------- text helpers ----------

# A word char before "/*" means a string like accept="image/*", not a comment opener.
_BLOCK_COMMENT = re.compile(r"(?<![\w])/\*.*?\*/|<!--.*?-->", re.DOTALL)
_LINE_COMMENT = re.compile(r"(?<![:\w\"'])//[^\n]*")


def blank_comments(text: str) -> str:
    """Comments are commentary, not shipped UI. Line count is preserved."""
    text = _BLOCK_COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)
    return _LINE_COMMENT.sub("", text)


def elements(text: str, tag: str):
    """Yield (offset, source) of each <tag ...> element — multi-line safe."""
    for m in re.finditer(rf"<{tag}(?=[\s/>])", text):
        i, depth, quote = m.end(), 0, None
        while i < len(text):
            c = text[i]
            if quote:
                if c == quote:
                    quote = None
            elif c in "\"'`":
                quote = c
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == ">" and depth == 0:
                break
            i += 1
        yield m.start(), text[m.start(): i + 1]


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def tokens(name: str) -> list[str]:
    """camelCase / snake_case / kebab → lowercase words: pickupDate → [pickup, date]."""
    return [t.lower() for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]


def field_name(el: str) -> str:
    names = re.findall(
        r"register\(\s*['\"`]([^'\"`]+)|\b(?:name|id)=\{?\s*['\"`]([^'\"`]+)", el
    )
    return " ".join(a or b for a, b in names)


def classes(el: str) -> str:
    return " ".join(m.group(2) for m in re.finditer(r"\b(className|class)=\{?\s*[\"'`]([^\"'`]*)", el))


def _read(p: Path) -> str:
    try:
        return p.read_text("utf-8", "ignore") if p.stat().st_size < 800_000 else ""
    except OSError:
        return ""


# ---------- WEB: field → widget ----------

DATE = {"date", "time", "datetime", "when", "dob", "birthday", "birthdate",
        "deadline", "depart", "departure", "departs", "arrival", "arrive", "arrives"}
PHONE = {"phone", "tel", "telephone", "mobile", "whatsapp", "cell"}
MONEY = {"price", "amount", "cost", "fee", "fees", "budget", "reward", "salary",
         "payment", "tip", "deposit", "total"}
ADDRESS = {"address", "street", "postcode", "postal", "zip", "zipcode"}
AREA = {"area", "location", "neighborhood", "neighbourhood", "district", "region", "city", "town", "suburb",
        "locality", "place", "venue", "destination", "dropoff", "pickup"}
OTP = {"otp", "verification", "pin", "passcode"}
BIRTH = {"dob", "birthday", "birthdate", "birth"}
# birthPlace, birthName, countryOfBirth: about a birth, but not a date
BIRTH_NOT_DATE = {"place", "city", "town", "country", "name", "surname"}
CONFIRM = {"confirm", "confirmation", "repeat", "again", "retype", "verify"}
CARD = {"cvc", "cvv", "cvv2", "ccnumber", "cardnumber", "ccexp"}
IDENTITY = {"name", "username", "email", "phone", "tel", "address", "street",
            "postcode", "postal", "zip", "city", "country", "company", "organization",
            "password", "given", "family", "first", "last"}


def widget_for(name: str, el: str) -> str | None:
    toks = tokens(name)
    words = set(toks)
    if "mail" in words:  # mail-address, mailAddr: an e-mail address, not a postal one
        words.add("email")
    if words & BIRTH and words & BIRTH_NOT_DATE:
        return None  # typed exactly as in the passport; a places lookup would rewrite it
    if words & BIRTH:
        return "MemorableDate (day / month / year boxes, birthday autofill — never a calendar for a date people know)"
    if words & {"email", "password"} and words & CONFIRM:
        return ("nothing — drop the repeat box: EmailField catches typos + a code confirms the address"
                if "email" in words else "nothing — drop the repeat box: PasswordField's Show button replaces it")
    if words & CARD or ("card" in words and words & {"number", "expiry", "exp", "expiration", "security"}):
        return "Stripe Payment Element (card data never touches your page or server; wallets + SEPA included)"
    if "iban" in words:
        return "IbanField (groups of four, checksum, bank name; ~/.claude/playbook/ui-kit)"
    if words & DATE or (len(toks) > 1 and toks[-1] == "at"):
        return "DateField / TimeField (calendar + time slots), not a text box"
    if words & PHONE:
        return "PhoneField (country picker + formatting; ~/.claude/playbook/ui-kit) + zPhone() validation"
    if words & MONEY:
        return "MoneyField (Intl currency format, inputMode=decimal)"
    if words & ADDRESS and "email" not in words:
        return "AddressField (autocomplete; ~/.claude/playbook/ui-kit)"
    if words & AREA and "email" not in words:
        return 'AddressField kind="area" (neighbourhood/city autocomplete; ~/.claude/playbook/ui-kit)'
    if words & OTP or ("code" in words and words & {"verify", "sms", "login", "auth"}):
        return "a one-time-code input (shadcn InputOTP; autocomplete=one-time-code)"
    if "password" in words:
        return "PasswordField (show/hide, Caps Lock warning, strength meter; ~/.claude/playbook/ui-kit)"
    if "country" in words and "code" not in words:
        return "CountryField (searchable, pinned countries; ~/.claude/playbook/ui-kit)"
    if "email" in words and not re.search(r"type=[\"']email", el):
        return 'type="email" autocomplete="email"'
    return None


NATIVE_TYPE = re.compile(r"type=\{?\s*[\"'](date|time|datetime-local|month|week|number)[\"']")
FORMAT_PH = re.compile(
    r"placeholder=\{?\s*[\"'`][^\"'`]*(YYYY|yyyy|DD[./-]MM|MM[./-]DD|TT\.MM|JJJJ|HH:MM|HH:mm|hh:mm"
    r"|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d)"
)
# a Field/FormField wrapper with a label= prop renders a visible <Label> for its box
LABEL_NEAR = re.compile(r"<(Label|FormLabel|label)[\s>]|aria-label|<(Field|FormField)\b[^>]*\blabel=")
AUTOCOMPLETE = re.compile(r"auto[Cc]omplete=")

URL_STATE = re.compile(
    r"const\s*\[\s*(filters?|tab|activeTab|selectedTab|sort|sortBy|sortOrder|page|pageIndex|query|search|searchTerm|q)"
    r"\s*,\s*set\w+\s*\]\s*=\s*(React\.)?useState"
)
UNPREFIXED = r"(?<![\w:\-\[])"
WEB_LINE_RULES = [
    (re.compile(r"window\.(confirm|alert|prompt)\(|(?<![\w.])(confirm|alert|prompt)\(\s*($|[\"'`])"),
     "browser confirm/alert/prompt → do it + Undo toast (reversible) or an AlertDialog (irreversible)"),
    (re.compile(r">\s*(Submit|OK|Ok|Okay|Click here)\s*</"),
     "generic button label → say what it does (\"Post request\", \"Save changes\")"),
    (re.compile(r"<SelectItem[^>]*value=[\"'](yes|no|true|false)[\"']|<option[^>]*value=[\"'](yes|no)[\"']", re.IGNORECASE),
     "yes/no as a dropdown → Switch (instant) or Checkbox (in a form)"),
    (re.compile(r"disabled=\{\s*!\s*(\w+\.)*isValid\b|disabled=\{[^}]*!\s*(\w+\.)*isValid\b"),
     "submit disabled until the form is valid → people can't find out what's wrong: keep it enabled, show the "
     "error summary on submit (AppForm), disable only while sending"),
    (URL_STATE,
     "list/view state in useState → the URL (useSearchParams): shareable, refresh-safe, Back works"),
    (re.compile(r">\s*Loading(\.\.\.|…)?\s*<"),
     "\"Loading…\" text → a skeleton shaped like the content"),
    (re.compile(r"(?i)(?=.*(\$|€|£|price|cost|amount|usd|eur|total|fee)).*\.toFixed\(2\)|[\"'`][€$£][\"'`]\s*\+|\+\s*[\"'`]\s?[€$£][\"'`]|[€£]\s*\$\{|\}\s*[€£]"),
     "hand-formatted money → Intl.NumberFormat(locale, {style: 'currency'})"),
    # mobile-first
    (MAX_PREFIX := re.compile(UNPREFIXED + r"max-(sm|md|lg|xl|2xl):"),
     "desktop-first override (max-*:) → mobile-first: unprefixed classes ARE the phone; add sm:/md:/lg: upward"),
    (SCREEN_VH := re.compile(UNPREFIXED + r"(min-h|max-h|h)-screen\b|100vh"),
     "100vh hides under the phone's address bar → h-dvh / min-h-dvh / 100dvh"),
]
STYLE_RULES = [
    (re.compile(r"@media[^{]*\bmax-width"),
     "desktop-first media query → mobile-first: base styles for the phone, @media (min-width: …) upward"),
    (re.compile(r"100vh"), "100vh hides under the phone's address bar → 100dvh"),
]
WIDE = re.compile(UNPREFIXED + r"(min-w|w)-\[(\d+)px\]")
HOVER_ONLY = re.compile(r"(group-)?hover:opacity-100")
TOUCH_ALT = re.compile(r"focus|pointer-coarse|pointer:coarse|\[@media\(hover:none\)\]|max-md:opacity|md:opacity-0")
SMALL_TARGET = re.compile(UNPREFIXED + r"(h|size)-(4|5|6|7|8|9|10)(?![\w.\-\[])|" + UNPREFIXED + r"h-\[(\d+)px\]")
SMALL_TEXT = re.compile(UNPREFIXED + r"text-(xs|sm)\b")


def hand_built_password(text: str, el: str) -> bool:
    """A no-build (vanilla HTML) password box that already does PasswordField's job:
    a show/hide button aimed at it (aria-controls) and a Caps Lock warning; a NEW
    password also needs a strength hint. 2026-10-22: Urteil's admin login had both
    and was still told to use the React component, which a plain page can't import."""
    m = re.search(r"\bid=[\"']([\w-]+)[\"']", el)
    if not m or not re.search(rf"aria-controls=[\"']{re.escape(m.group(1))}[\"']", text):
        return False
    if "CapsLock" not in text:
        return False
    return "new-password" not in el or bool(re.search(r"(?i)strength|stärke|zxcvbn", text))


def web_file_hits(text: str, mobile: bool = True) -> list[tuple[int, str]]:
    """mobile=False for desktop-only UIs (Electron/Tauri): no phone, no URL bar."""
    text = blank_comments(text)
    hits: list[tuple[int, str]] = []

    def add(off: int, msg: str):
        hits.append((line_of(text, off), msg))

    formfields = [(o, field_name(e)) for o, e in elements(text, "FormField")]
    for tag in ("Input", "input"):
        for off, el in elements(text, tag):
            if tag == "input" and re.search(r"type=[\"']file", el):
                if re.search(r"\b(hidden|sr-only)\b", el):
                    continue  # behind an attach button — the button is the widget
                add(off, "raw file input → FileDrop (drag-drop, paste, preview, progress)")
                continue
            if tag == "input" and re.search(r"type=[\"'](checkbox|radio|hidden|submit|range|color)", el):
                continue
            if mobile and SMALL_TEXT.search(classes(el)) and "text-base" not in classes(el):
                add(off, "input text under 16px → iPhone zooms the page on focus: text-base md:text-sm")
            if m := NATIVE_TYPE.search(el):
                add(off, f"native type=\"{m.group(1)}\" → "
                         + ("type=\"text\" inputMode=\"numeric\" (free numbers) or a NumberStepper (small ranges)"
                            if m.group(1) == "number" else "DateField / TimeField"))
                continue
            if FORMAT_PH.search(el):
                add(off, "user types a date/time format → DateField / TimeField")
                continue
            name = field_name(el)
            if not name:
                prior = [n for o, n in formfields if o < off and off - o < 1200]
                name = prior[-1] if prior else ""
            if "password" in tokens(name) and hand_built_password(text, el):
                continue
            if w := widget_for(name, el):
                add(off, f"field '{name}' as a text box → {w}")
                continue
            if set(tokens(name)) & IDENTITY and not AUTOCOMPLETE.search(el):
                add(off, f"field '{name}' lacks autocomplete → browser/password-manager autofill")
            if "placeholder" in el and not LABEL_NEAR.search(text[max(0, off - 400): off] + el):
                add(off, "placeholder used as the label → a visible <Label> (or aria-label for search)")

    for tag in ("DateField", "DatePicker", "Calendar"):
        for off, el in elements(text, tag):
            if set(tokens(field_name(el) + " " + el)) & BIRTH:
                add(off, "date of birth in a calendar → MemorableDate (day / month / year boxes; people know it, "
                         "nobody pages back 40 years)")

    for tag in ("textarea", "Textarea", "SelectTrigger", "select") if mobile else ():
        for off, el in elements(text, tag):
            if SMALL_TEXT.search(classes(el)) and "text-base" not in classes(el):
                add(off, "input text under 16px → iPhone zooms the page on focus: text-base md:text-sm")

    for tag in ("button", "Button", "a", "Link", "IconButton") if mobile else ():
        for off, el in elements(text, tag):
            cls = classes(el)
            m = SMALL_TARGET.search(cls)
            # tap-area: a project utility whose ::after grows the hit area to 44px
            if m and not (m.group(3) and int(m.group(3)) >= 44) and "tap-area" not in cls.split():
                add(off, "tap target under 44px on a phone → h-11 (or a larger hit area), shrink only at md:")

    for off, el in elements(text, "img"):
        boxed = re.search(r"\b(width|height)=", el) or re.search(r"\b(aspect-|size-\d|h-\d+.*w-\d+|w-\d+.*h-\d+)", el)
        if not boxed:
            add(off, "image without a fixed box → aspect-* / width+height (no layout jump)")
        elif "loading=" not in el:
            add(off, "image without loading= → loading=\"lazy\" (eager only for the hero)")

    widget_file = bool(re.search(r"<Command\b|role=[\"']combobox|Combobox|<CommandInput", text))
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        near = "\n".join(lines[max(0, i - 8): i - 1])
        # a wrapper's focus-within ring marks the box the input sits in
        if "outline-none" in line and "focus-visible:" not in line and "focus-within:" not in near:
            hits.append((i, "outline-none with no focus-visible ring → keyboard users lose their place"))
        if mobile and HOVER_ONLY.search(line) and "opacity-0" in line and not TOUCH_ALT.search(line):
            hits.append((i, "revealed only on hover → phones can't hover: pointer-coarse:opacity-100 (or always visible)"))
        for m in WIDE.finditer(line) if mobile else ():
            if int(m.group(2)) > 375 and "max-w-" not in line:
                hits.append((i, f"{m.group(0)} overflows a 375px phone → w-full max-w-[{m.group(2)}px] or md:{m.group(0)}"))
        for pat, msg in WEB_LINE_RULES:
            if pat is URL_STATE and (widget_file or not mobile):
                continue
            # a search typed inside a picker sheet lives and dies with the sheet
            if pat is URL_STATE and re.search(r"\[\s*open\s*,\s*setOpen\s*\]\s*=\s*(React\.)?useState", near):
                continue
            if pat in (MAX_PREFIX, SCREEN_VH) and not mobile:
                continue  # a combobox's own typed filter is widget state, not page state
            if pat.search(line):
                hits.append((i, msg))
    return sorted(set(hits))


def style_file_hits(text: str, mobile: bool = True) -> list[tuple[int, str]]:
    if not mobile:
        return []
    text = blank_comments(text)
    return sorted({(i, msg) for i, line in enumerate(text.splitlines(), 1)
                   for pat, msg in STYLE_RULES if pat.search(line)})


# ---------- CLI ----------

ERR_WORDS = r"(?i:error\b|err:|failed|fatal|cannot|can't|could not|unable to)"
ANSI = re.compile(r"\\033\[|\\x1b\[|\\x1B\[|\\e\[|\\u001b\[|tput setaf")
CLI_RULES = {
    ".py": [
        (re.compile(rf"(?<![\w.'\"])print\(\s*f?[\"']{ERR_WORDS}"), lambda line: "sys.stderr" not in line,
         "error printed to stdout → print(..., file=sys.stderr) and exit non-zero"),
        (re.compile(r"(?<![\w.'\"])input\("), None,
         "interactive prompt → check sys.stdin.isatty() and offer a flag (--yes/--name) so pipes/CI never hang"),
    ],
    ".go": [
        (re.compile(rf"(?<![`'\"])fmt\.Print(ln|f)?\(\s*\"{ERR_WORDS}"), None,
         "error printed to stdout → fmt.Fprintln(os.Stderr, …) and os.Exit(1)"),
        (re.compile(r"fmt\.Scan(ln|f)?\("), None,
         "interactive prompt → check term.IsTerminal(stdin) and offer a flag so pipes/CI never hang"),
    ],
    ".rs": [
        (re.compile(rf"(?<![`'\"])println!\(\s*\"{ERR_WORDS}"), None,
         "error printed to stdout → eprintln! and a non-zero exit code"),
    ],
    ".sh": [
        (re.compile(rf"^\s*(echo|printf)\s+[\"']?{ERR_WORDS}"), lambda line: ">&2" not in line,
         "error printed to stdout → echo … >&2 and exit 1"),
        (re.compile(r"\bread\s+(-r\s+)?-p\b"), lambda line: "/dev/tty" not in line,
         "interactive prompt → guard with [ -t 0 ] and offer a flag so pipes/CI never hang"),
    ],
}
TTY_GUARD = re.compile(r"NO_COLOR|isatty|IsTerminal|is_terminal|\[ -t 1 \]|\btest -t 1\b|rich|colorama|click\.style"
                       r"|typer|lipgloss|termenv|fatih/color|owo_colors|colored|anstream|anstyle|console::")
PROMPT_GUARD = re.compile(r"isatty|IsTerminal|is_terminal|\[ -t 0 \]|\btest -t 0\b")


def cli_lang(path: Path, text: str) -> str | None:
    if path.suffix in (".sh", ".bash", ".zsh"):
        return ".sh"
    if path.suffix in (".py", ".go", ".rs"):
        return path.suffix
    if not path.suffix and text.startswith("#!"):
        first = text.split("\n", 1)[0]
        if re.search(r"\b(ba|z)?sh\b", first):
            return ".sh"
        if "python" in first:
            return ".py"
    return None


def cli_file_hits(lang: str, text: str) -> list[tuple[int, str]]:
    if lang != ".sh":
        text = blank_comments(text) if lang != ".py" else re.sub(r"(?m)^[ \t]*#.*$", "", text)
    else:
        text = re.sub(r"(?m)^[ \t]*#(?!!).*$", "", text)
    hits = []
    prompt_ok = bool(PROMPT_GUARD.search(text))
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        stmt = "\n".join(lines[i - 1:i + 3])  # a call wrapped over lines keeps its file=/>&2 tail
        for pat, extra, msg in CLI_RULES.get(lang, []):
            if pat.search(line) and (extra is None or extra(stmt)):
                if "prompt" in msg and prompt_ok:
                    continue
                hits.append((i, msg))
    if (m := ANSI.search(text)) and not TTY_GUARD.search(text):
        hits.append((line_of(text, m.start()),
                     "hard-coded colours → only when stdout is a TTY, and never when NO_COLOR is set"))
    return sorted(set(hits))


# ---------- dispatch: one file ----------

GENERIC_TEMPLATE = (".tmpl", ".hbs", ".erb", ".ejs")
STATIC_MARKUP = (".html",) + GENERIC_TEMPLATE
PAGE = re.compile(r"(?i)<!doctype html|<html[\s>]|<body[\s>]|<title>|<meta\s+name=\"viewport\"")
HTMLISH = re.compile(r"(?i)<(!doctype|html|head|body|div|span|form|input|button|main|section|template|ul|p)\b")


def is_markup(path: Path, text: str | None = None) -> bool:
    """Web markup — except a generic template (.tmpl/.hbs/…) that holds no HTML:
    chezmoi's foo.toml.tmpl / bar.sh.tmpl are config and shell, not web pages."""
    if path.suffix not in MARKUP_EXT:
        return False
    if path.suffix not in GENERIC_TEMPLATE:
        return True
    return bool(HTMLISH.search(_read(path) if text is None else text))


def file_hits(text: str, path: Path | str = "x.tsx", mobile: bool = True) -> list[tuple[int, str]]:
    path = Path(path)
    if path.suffix in GENERIC_TEMPLATE and not is_markup(path, text):
        path = Path(path.stem)  # judge foo.sh.tmpl as the shell script it renders to
    if is_markup(path, text):
        return web_file_hits(text, mobile)
    if path.suffix in STYLE_EXT:
        return style_file_hits(text, mobile)
    if lang := cli_lang(path, text):
        return cli_file_hits(lang, text)
    if path.suffix == ".swift":
        return []
    return []


# Pages no person opens in a browser, so there is no app to install, theme or
# viewport-tag: a design-canvas artboard (*.dc.html) only renders inside the canvas
# (2026-10-14: an app mockup was audited as an app); a render template
# (*.render.html) is screenshotted headless into images or video frames
# (2026-10-20: an Upwork intro video's scene sheet was asked for a PWA manifest,
# a colour toggle and reduced-motion, which would freeze the rendered animation).
OFFSCREEN_PAGE = (".dc.html", ".render.html")


def is_ux_file(path: Path) -> bool:
    if path.name.endswith(OFFSCREEN_PAGE):
        return False
    if path.suffix in MARKUP_EXT + STYLE_EXT + CLI_EXT + (".swift",):
        return True
    return not path.suffix and path.parent.name == "bin"


# ---------- app-level ----------

def repo_files(root: Path) -> list[Path]:
    """Every tracked file of the git repo around root: the gate audits web/
    alone when a file in it changed, but its browser tests may sit in tests/e2e/."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root,
                             capture_output=True, text=True, timeout=20, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        top = ""
    return tracked(Path(top)) if top and Path(top).resolve() != root.resolve() else []


def tracked(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=root,
                             capture_output=True, text=True, timeout=20, check=False).stdout.split()
    except (OSError, subprocess.SubprocessError):
        out = []
    if not out:
        out = [str(p.relative_to(root)) for p in root.rglob("*")
               if p.is_file() and not EXEMPT.search(str(p.relative_to(root)) + "/x")][:5000]
    return [root / f for f in out if "node_modules" not in f]


BIND_LINE = re.compile(r"(?i)\b(host|addr|listen\w*|bind)\b[^\n]{0,80}")
LOCAL_BIND = re.compile(r"[\"'](127\.0\.0\.1|localhost|::1)(:\d+)?[\"']")
ALL_BIND = re.compile(r"[\"'](0\.0\.0\.0|\[?::\]?)(:\d+)?[\"']|[\"']:\d{2,5}[\"']")


def localhost_only(files: list[Path]) -> bool:
    """A server that binds ONLY to 127.0.0.1/localhost can't be opened from a
    phone — its web UI is a desktop surface (like Electron). Reads backend
    sources only: a dev server's `host: 'localhost'` (vite.config) says nothing."""
    local = False
    for p in files:
        if p.suffix not in (".go", ".py", ".rs") or EXEMPT.search(str(p)):
            continue
        for m in BIND_LINE.finditer(_read(p)):
            if ALL_BIND.search(m.group(0)):
                return False
            local = local or bool(LOCAL_BIND.search(m.group(0)))
    return local


def git_top(p: Path) -> Path:
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=p, capture_output=True,
                             text=True, check=False, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        top = ""
    return Path(top) if top else p


def is_extension(root: Path) -> bool:
    """A browser extension (manifest.json with manifest_version): its popup and
    options pages live inside the browser — no phone, no URL bar, no app shell."""
    return '"manifest_version"' in _read(root / "manifest.json")


def is_print_doc(p: Path) -> bool:
    """A page made to be printed (a CV, an invoice): an @page rule and no phone viewport."""
    text = _read(p)
    return "@page" in text and not re.search(r"<meta\s+name=[\"']viewport", text)


def is_page(p: Path) -> bool:
    """A whole page, judged from its head — a built single-file site can exceed
    _read's size cap (one book page is 1.1 MB) and still be a page."""
    try:
        with p.open(encoding="utf-8", errors="replace") as fh:
            return bool(PAGE.search(fh.read(65536)))
    except OSError:
        return False


def web_roots(base: Path, files: list[Path]) -> list[tuple[Path, bool]]:
    """(root, is_desktop) for every web UI under base. Desktop = Electron/Tauri,
    or a localhost-only server (no phone can reach it)."""
    roots = []
    # The server usually lives ABOVE the web root (Go repo + web/), so judge
    # localhost-only from the whole git checkout, not just base's files.
    local = localhost_only(files) or localhost_only(tracked(git_top(base)))
    for pj in files:
        if pj.name == "package.json" and not EXEMPT.search(str(pj)):
            src = _read(pj)
            if WEB_DEPS.search(src):
                roots.append((pj.parent, local or bool(re.search(r'"(electron|@tauri-apps/api)"\s*:', src))))
    if roots:
        return roots
    # Design-canvas artboards (*.dc.html) are whole pages but only render inside the
    # canvas: 2026-10-18 a repo's design/mockups copy was audited as a site and asked
    # for a manifest, theme-color and touch icon. is_ux_file skips them per file; this
    # keeps them from founding an app root too.
    loose = [p for p in files if is_markup(p) and not p.name.endswith(OFFSCREEN_PAGE)
             and not EXEMPT.search(str(p.relative_to(base)))]
    # Component/server markup (.tsx/.vue/.templ/.gohtml …) with no package.json is
    # one app spread over the repo, so the repo is its root. A plain .html file or
    # generic template is only an app when it is a whole PAGE, and then its own
    # folder is the site: 2026-10-18 an IaC repo was audited as ONE web app
    # because of one built book page plus a Telegram alert template (<b> tags), and
    # its Playwright drivers' fetch() calls demanded skeletons/Retry/offline banners.
    if any(p.suffix not in STATIC_MARKUP for p in loose):
        roots.append((base, local))
    else:
        roots += [(d, local) for d in sorted({p.parent for p in loose if is_page(p) and not is_print_doc(p)})]
    return roots


PHONE_WIDGET = re.compile(r"PhoneField|react-phone-number-input|PhoneInput\b")
PHONE_CHECK_CLIENT = re.compile(r"isValidPhoneNumber|isPossiblePhoneNumber|zPhone\(|parsePhoneNumber\(")
PHONE_CHECK_SERVER = re.compile(r"nyaruka/phonenumbers|validate\.Phone\(|import phonenumbers|libphonenumber-js|phonenumbers\.is_valid_number")
GEOCODER = re.compile(r"(?i)photon|nominatim|places|geocod|mapbox|geoapify|opencage|here\.com|locationiq")


def form_validation_hits(root: Path, mine: list[Path]) -> list[str]:
    """Widgets aren't enough: a phone must be VALIDATED (browser AND server) and an
    address field must actually autocomplete."""
    code = {p: _read(p) for p in mine if p.suffix in (".tsx", ".jsx", ".ts", ".js", ".vue", ".svelte")
            and "node_modules" not in p.parts}
    every = "\n".join(code.values())
    out = []
    # 2026-10-19: a comment naming a phone library ("instead of react-phone-number-input")
    # in a country picker flagged an app with no phone field at all. Code only.
    if PHONE_WIDGET.search(blank_comments(every)):
        if not PHONE_CHECK_CLIENT.search(every):
            out.append("phone numbers accepted unchecked in the browser → zPhone() (or isValidPhoneNumber) in the form schema")
        top = git_top(root)
        # functions/ is Cloudflare Pages' and Firebase's server folder
        server = [p for p in tracked(top) if p.suffix in (".go", ".py") or (p.suffix in (".ts", ".js") and ("server" in str(p) or "functions" in p.parts))]
        server_text = "\n".join(_read(p) for p in server if not EXEMPT.search(str(p)) and "node_modules" not in p.parts)
        if server_text and not PHONE_CHECK_SERVER.search(server_text + _read(top / "go.mod")):
            out.append("the server accepts any phone string → validate.Phone() with libphonenumber "
                       "(~/.claude/playbook/ui-kit/go/validate/), reject with 400")
    for p, text in code.items():
        if re.search(r"function (AddressField|PlaceField|LocationField)\b", text) and not GEOCODER.search(text):
            out.append(f"{p.name}: an AddressField with no geocoder → Google Places through your server "
                       "(~/.claude/playbook/ui-kit/fields/AddressField.tsx + go/places)")
    return out


def web_app_hits(root: Path, files: list[Path], desktop: bool) -> list[str]:
    def rel(p):
        return str(p.relative_to(root))
    mine = [p for p in files if root in p.parents or p.parent == root]
    code = [p for p in mine if (is_markup(p) or p.suffix in (".ts", ".js", ".mjs")) and not EXEMPT.search(rel(p))]
    app = "\n".join(_read(p) for p in code)
    html = "\n".join(_read(p) for p in mine if p.suffix in (".html", ".templ", ".gohtml", ".tmpl", ".astro"))
    every = app + "\n".join(_read(p) for p in mine if p.suffix in STYLE_EXT or "components/ui/" in rel(p))
    names = " ".join(rel(p) for p in mine)
    fetches = re.search(r"\buse(Suspense)?Query\(|\bcreateQuery\(|\buseQueries\(|\bfetch\(|\baxios\b|\bhx-get=|\buseFetch\(", app)
    mutates = re.search(r"useMutation\(|createMutation\(|\bhx-(post|put|patch|delete)=|method:\s*['\"](POST|PUT|PATCH|DELETE)", app)
    # Pages, counted once: route declarations OR page files, whichever is larger —
    # never both (the same page appears in each), never redirects or tests.
    # 2026-10-18: one app's 4 pages counted as 11 (6 <Route>s incl. 2 redirects +
    # 5 files in pages/ incl. a .test.tsx) and demanded a Cmd+K palette.
    # Build scripts are no pages: a bundler plugin's `path: "react"` is not a route.
    app_src = "\n".join(_read(p) for p in code
                        if not TEST_FILE.search(p.name) and not re.search(r"(^|/)scripts/", rel(p)))
    # A dev-only page (/dev/components, the parts gallery) is no page a user navigates.
    declared = len(re.findall(r"<Route\b(?![^\n>]*Navigate)|\bpath:\s*['\"]", app_src))
    declared -= len(re.findall(r"\bpath[=:]\s*\{?['\"`]/dev/", app_src))
    page_files = len([n for n in names.split() if re.search(r"(^|/)(routes|pages)/[^ ]*\.(svelte|vue|tsx|jsx|astro)$", n)
                      and not TEST_FILE.search(n)])
    routes = max(declared, page_files)
    out = []
    # A component library (no page, no mount point) has no app shell to hold
    # toasts, banners or a manifest — its files get the per-file rules only.
    if not html and not re.search(r"createRoot\(|hydrateRoot\(|ReactDOM\.render|createApp\(|new Vue\(|\bmount\(", app):
        return out
    out += form_validation_hits(root, mine)
    ext = is_extension(root)
    if ext:  # popup/options pages: no app shell — only motion + colour rules apply
        desktop = True
        fetches = mutates = None
        routes = 0
    # A no-build page has no component tree to mount a toaster in; a live region
    # (role="status" / aria-live) that shows each save's result is its feedback.
    # 2026-10-22: Urteil (plain HTML) reports every save in a role="status" line.
    vanilla = not re.search(r"createRoot\(|hydrateRoot\(|ReactDOM\.render|createApp\(|new Vue\(|\bmount\(", app)
    feedback = r"<Toaster|\btoast[.(]|sonner|notyf|toastify|useToast" + (
        r"|role=[\"']status[\"']|aria-live=" if vanilla else "")
    if mutates and not re.search(feedback, app):
        out.append("actions give no feedback → toasts (sonner) at the root; toast every mutation's result")
    if fetches and not re.search(r"Skeleton|skeleton|animate-pulse", every):
        out.append("data is fetched but nothing renders a skeleton → loading states shaped like the content")
    if fetches and not re.search(r"refetch|\bRetry\b|\bretry\b|resetErrorBoundary", app):
        out.append("fetch errors have no Retry → every error state offers a retry")
    if (fetches or mutates) and not re.search(
            r"navigator\.onLine|['\"](online|offline)['\"]|onlineManager|useNetworkState|useOnline|<OfflineBanner\b", app):
        out.append("no offline handling → a 'You're offline' banner (online/offline events or TanStack onlineManager)")
    if re.search(r"\banimate-|\btransition(-|\b)|framer-motion|\bmotion\.|@keyframes", every) and \
            not re.search(r"motion-reduce|motion-safe|prefers-reduced-motion|useReducedMotion|MotionConfig", every):
        out.append("animations ignore reduced-motion → @media (prefers-reduced-motion: reduce) in the token sheet")
    if routes > 1 and not re.search(
            r"document\.title|useTitle|useDocumentTitle|<title>|<Helmet|useHead|svelte:head|\{% block title", app + html):
        out.append("pages share one tab title → a title per route")
    if not re.search(r"prefers-color-scheme|['\"]system['\"]|color-scheme:\s*(light\s+dark|dark\s+light)|light-dark\(", every):
        out.append("no auto colour mode → auto (system) / light / dark, toggle persisted")
    # a palette library, or a hand-written ⌘K/Ctrl+K handler (the docs field manual's
    # search opens on (e.metaKey || e.ctrlKey) && e.key === "k"; it was told it had none)
    if routes > 5 and not re.search(
            r"CommandDialog|cmdk|kbar|ninja-keys|Command\.Dialog|(metaKey|ctrlKey)[^\n]{0,120}['\"]k['\"]", app):
        out.append(f"{routes} routes, no Cmd+K → a command palette (cmdk) for jump-to-anything")
    btn = next((p for p in mine if rel(p).endswith("components/ui/button.tsx")), None)
    if btn and not desktop and not re.search(r"\bh-1[1-9]\b|min-h-11|pointer-coarse", _read(btn)):
        out.append("shadcn Button is 36px on phones → components/ui/button.tsx: h-11 md:h-9 (44px touch target)")
    if desktop or ext:
        return out
    # A font that swaps in after text shows makes every reload jump (one line,
    # then two). Card: ui-design-baseline.md [rule:steady-reload].
    fonts = every + html
    if re.search(r"font-display\s*:\s*(swap|fallback|block|auto)\b|(?:@import\s+(?:url\()?|import\s+|from\s+)[\"']@fontsource"
                 r"|fonts\.googleapis\.com/[^\s\"'>]*display=(swap|fallback|block|auto)", fonts, re.I):
        out.append("a web font swaps in after text shows, so a reload jumps → @font-face in index.html with "
                   "font-display: optional + <link rel=\"preload\" as=\"font\" crossorigin>; drop the @fontsource CSS import")
    # the whole repo's tests: a web app in web/ often keeps its browser tests in tests/e2e/ at the top
    tests = [p for p in files + repo_files(root) if TEST_FILE.search(p.name) or "/e2e/" in p.as_posix()]
    if html and not re.search(r"expectSteadyReload", "\n".join(_read(p) for p in tests)):
        out.append("no reload test → copy ~/.claude/playbook/ui-kit/e2e/steady.ts and call expectSteadyReload(browser, path) "
                   "for the front page, sign-in steps and home")
    # every main screen at one size per layout, axe at each, and no sideways scroll
    # at the narrowest width of each layout. Card: ui-design-baseline.md [rule:mobile-first].
    specs = "\n".join(blank_comments(_read(p)) for p in tests if TEST_FILE.search(p.name))
    if html and not re.search(r"expectResponsive\(", specs):
        out.append("no screen-size test → copy ~/.claude/playbook/ui-kit/e2e/responsive.ts into e2e/ and call "
                   "expectResponsive(page, name) for every main screen in the screen sweep, e2e/screens.spec.ts")
    if html and not re.search(r"name=[\"']viewport[\"'][^>]*width=device-width", html):
        out.append("no mobile viewport → <meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">")
    if html and "theme-color" not in html:
        out.append("no theme-color → <meta name=\"theme-color\"> so the phone's browser chrome matches the app")
    if html and "apple-touch-icon" not in html + names:
        out.append("no apple-touch-icon → iPhone home-screen icon")
    if not re.search(r"\.webmanifest|manifest\.json|vite-plugin-pwa", names + html + every):
        out.append("not installable → web app manifest + icons (vite-plugin-pwa)")
    if re.search(r"\b(fixed|sticky) bottom-0|position:\s*fixed[^}]*bottom:\s*0", every) and \
            not re.search(r"safe-area-inset|pb-safe|env\(safe-area", every):
        out.append("bottom bar ignores the iPhone home indicator → padding-bottom: env(safe-area-inset-bottom)")
    return out + responsive_hits(root, app, every, mine)


TW_DEFAULT_SCREENS = {"sm", "md", "lg", "xl", "2xl", "*"}


# Plain CSS reaches the same layouts as Tailwind classes: a min-width media query at
# md (768px) or lg (1024px), and a max-width rule that caps a column.
MEDIA_MIN = re.compile(r"@media[^{]*?min-width:\s*([\d.]+)(px|em|rem)")
WIDTH_CAP = re.compile(r"(?<![\w(-])max-width:\s*(?:min\([^;}]*?)?([\d.]+)(px|rem|em|ch)")


def css_breakpoints(text: str) -> list[float]:
    """Every min-width media query in px (1em = 16px)."""
    return [float(n) * (1 if unit == "px" else 16) for n, unit in MEDIA_MIN.findall(text)]


def css_width_cap(text: str) -> bool:
    """A max-width wide enough to be a page column, not a small part."""
    for n, unit in WIDTH_CAP.findall(text):
        v = float(n)
        if (unit == "px" and 600 <= v <= 2400) or (unit in ("rem", "em") and 38 <= v <= 150) or (unit == "ch" and 40 <= v <= 120):
            return True
    return False


def responsive_hits(root: Path, app: str, every: str, mine: list[Path]) -> list[str]:
    """Phone, tablet and desktop each get their own layout. Card: ui-design-baseline.md [rule:mobile-first]."""
    out = []
    widths = css_breakpoints(every)
    if not re.search(r"(?<![\w-])md:", app) and not any(768 <= w < 1024 for w in widths):
        out.append("no md: class anywhere, so a tablet gets the phone layout → change the layout at md: (more room, two columns)")
    if not re.search(r"(?<![\w-])lg:", app) and not any(w >= 1024 for w in widths):
        out.append("no lg: class anywhere, so desktop is a stretched phone → change the layout at lg: (sidebar, more columns, tables)")
    if not re.search(r"(?<![\w-])max-w-(screen-\w+|[3-7]xl|\[[\d.]+(px|rem|ch)\]|prose)", app) and not css_width_cap(every):
        out.append("nothing caps the content width, so wide screens run edge to edge → max-w-7xl mx-auto on the main column")
    pkg = _read(root / "package.json")
    tw3 = re.search(r'"tailwindcss"\s*:\s*"[~^]?3\.', pkg)
    if tw3 and re.search(r"(?<![\w-])pointer-(coarse|fine):", app):
        out.append("pointer-coarse:/pointer-fine: don't exist in Tailwind v3, so the class does nothing → "
                   "[@media(pointer:coarse)]: / [@media(pointer:fine)]:")
    if tw3 and re.search(r"(?<![\w-])@(container\b|(xs|sm|md|lg|xl|[2-7]xl):)", app) and \
            "@tailwindcss/container-queries" not in pkg:
        out.append("container queries on Tailwind v3 need the plugin → bun add -d @tailwindcss/container-queries "
                   "and add it to plugins in tailwind.config")
    cfg = "\n".join(_read(p) for p in mine if p.name.startswith("tailwind.config."))
    names = set(re.findall(r"--breakpoint-([\w-]+)\s*:", every))
    for block in re.findall(r"screens\s*:\s*\{([^}]*)\}", cfg):
        names |= set(re.findall(r"['\"]?([\w-]+)['\"]?\s*:", block))
    design = "\n".join(_read(d / n) for d in (root, root.parent) for n in ("DESIGN.md", "docs/DESIGN.md")).lower()
    for name in sorted(names - TW_DEFAULT_SCREENS):
        if "breakpoint" not in design or name.lower() not in design:
            out.append(f"custom breakpoint '{name}' → use Tailwind's sm/md/lg/xl/2xl, or name '{name}' and why it is "
                       "needed under a breakpoint heading in DESIGN.md")
    return out


def cli_app_hits(files: list[Path]) -> list[str]:
    src = {p: _read(p) for p in files if p.suffix in (".py", ".go", ".rs") and not EXEMPT.search(str(p))}
    py = "\n".join(t for p, t in src.items() if p.suffix == ".py")
    go = "\n".join(t for p, t in src.items() if p.suffix == ".go" and re.search(r"(?m)^package main\b", t))
    rs = "\n".join(t for p, t in src.items() if p.suffix == ".rs")
    out = []
    if re.search(r"(?m)^\s*(import argparse|from argparse|import click|import typer|from typer|from click)", py):
        # A module docstring shown as --help (description=__doc__) whose
        # "Usage:" block lists real invocations IS the examples section.
        if not re.search(r"(?m)epilog|[Ee]xamples?:|^Usage:[ \t]*\n[ \t]+(uv run|python3? |\./)", py):
            out.append("Python CLI --help has no examples → epilog with 2–3 real invocations")
        if not re.search(r"--version|version=|version_option|__version__", py):
            out.append("Python CLI has no --version")
    if re.search(r"\bflag\.(Parse|String|Bool|Int)|cobra\.Command|urfave/cli|kong\.", go):
        if not re.search(r"Example:|[Ee]xamples?:", go):
            out.append("Go CLI --help has no examples → Example: lines (cobra) or a usage func with examples")
        if not re.search(r"\"version\"|--version|Version:", go):
            out.append("Go CLI has no --version")
    if re.search(r"\bclap::", rs):
        if not re.search(r"after_help|after_long_help|[Ee]xamples?:", rs):
            out.append("Rust CLI --help has no examples → after_help with real invocations")
        if not re.search(r"\bversion\b", rs):
            out.append("Rust CLI has no --version (#[command(version)])")
    return out


TUI_IMPORT = re.compile(
    r"(?m)^\s*(\"github\.com/charmbracelet/bubbletea\"|import\s+tea\s+\"github\.com/charmbracelet/bubbletea\""
    r"|from textual[ .]|import textual\b|import curses\b|import urwid\b|use ratatui\b"
    r"|import .* from ['\"](ink|blessed)['\"])"
)


def tui_app_hits(files: list[Path]) -> list[str]:
    text = "\n".join(_read(p) for p in files if p.suffix in (".py", ".go", ".rs", ".ts", ".tsx", ".js")
                     and not EXEMPT.search(str(p)))
    if not TUI_IMPORT.search(text):
        return []
    out = []
    if not re.search(r"[\"']\?[\"']", text):
        out.append("TUI has no ? help → a key that lists every binding")
    if not re.search(r"[\"'](q|ctrl\+c|esc|escape)[\"']", text, re.IGNORECASE):
        out.append("TUI has no q/Esc quit → quit cleanly and restore the terminal")
    return out


def mac_target(files: list[Path]) -> bool:
    """Does the Swift app build for macOS? Read from Xcode's SDKROOT or SwiftPM's
    platforms; with neither, assume it does. Menus and shortcuts are a Mac rule."""
    pbx = "\n".join(_read(p) for p in files if p.name == "project.pbxproj")
    pkg = "\n".join(_read(p) for p in files if p.name == "Package.swift")
    if re.search(r"SDKROOT\s*=", pbx):
        return bool(re.search(r"SDKROOT\s*=\s*macosx|SUPPORTS_MACCATALYST\s*=\s*YES", pbx))
    if re.search(r"platforms\s*:", pkg):
        return ".macOS(" in pkg
    return True


def desktop_app_hits(root: Path, files: list[Path]) -> list[str]:
    text = "\n".join(_read(p) for p in files if p.suffix in (".ts", ".js", ".mjs", ".rs", ".json", ".toml", ".swift")
                     and not EXEMPT.search(str(p)))
    out = []
    if re.search(r'"electron"\s*:', text):
        if not re.search(r"electron-window-state|windowState|getBounds\(", text):
            out.append("Electron app forgets window size/position → electron-window-state")
        if not re.search(r"Menu\.setApplicationMenu|accelerator", text):
            out.append("Electron app has no app menu/shortcuts → Menu.setApplicationMenu with standard accelerators")
        if "requestSingleInstanceLock" not in text:
            out.append("Electron app opens duplicate windows → app.requestSingleInstanceLock()")
    if re.search(r"tauri", text) and re.search(r'"@tauri-apps/api"|tauri\s*=', text):
        if not re.search(r"window-state|window_state|windowState", text):
            out.append("Tauri app forgets window size/position → tauri-plugin-window-state")
        if not re.search(r"\bMenu(Builder|::)|\.menu\(|accelerator", text):
            out.append("Tauri app has no app menu/shortcuts → a Menu with standard accelerators")
        if "single-instance" not in text and "single_instance" not in text:
            out.append("Tauri app opens duplicate windows → tauri-plugin-single-instance")
    if re.search(r"import SwiftUI", text) and re.search(r"@main", text) and mac_target(files) and \
            not re.search(r"\.commands\s*\{|keyboardShortcut", text):
            out.append("macOS app has no menu commands/shortcuts → .commands { } + .keyboardShortcut")
    return out


# ---------- driver ----------

def audit(root: Path, touched: list[Path] | None = None) -> list[str]:
    """Every floor hit for the app at root. With touched (the files a change
    edited), a web app nested in its own folder under root is a separate app
    and is audited only when one of those files sits inside it."""
    files = tracked(root)
    out = []
    webs = web_roots(root, files)
    if touched is not None:
        edited = [t.resolve() for t in touched]
        apart = [wr.resolve() for wr, _ in webs
                 if wr != root and not any(wr.resolve() in t.parents for t in edited)]
        webs = [(wr, d) for wr, d in webs if wr.resolve() not in apart]
        files = [p for p in files if not any(a in p.resolve().parents for a in apart)]
    for wr, desktop in webs:
        tag = "" if wr == root else f"{wr.relative_to(root)}: "
        out += [f"(app) {tag}{m}" for m in web_app_hits(wr, files, desktop)]
    out += [f"(cli) {m}" for m in cli_app_hits(files)]
    out += [f"(tui) {m}" for m in tui_app_hits(files)]
    out += [f"(desktop) {m}" for m in desktop_app_hits(root, files)]
    for p in files:
        r = str(p.relative_to(root))
        if EXEMPT.search(r) or not is_ux_file(p):
            continue
        mobile = not any(d and (wr in p.parents) for wr, d in webs)
        out += [f"{r}:{n}: {m}" for n, m in file_hits(_read(p), p, mobile)]
    return out


def is_desktop_ui(path: Path) -> bool:
    """True when the file's UI is desktop-only: the nearest package.json is an
    Electron/Tauri app, or the repo's server binds only to localhost."""
    for d in [path.parent, *path.parent.parents]:
        if is_extension(d):
            return True
        pj = d / "package.json"
        if pj.is_file():
            if re.search(r'"(electron|@tauri-apps/api)"\s*:', _read(pj)):
                return True
            break
        if d == d.parent:
            break
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path.parent,
                             capture_output=True, text=True, check=False, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        top = ""
    return bool(top) and localhost_only(tracked(Path(top)))


def find_root(path: Path) -> Path:
    """Nearest project root above a file: a manifest, else the git top, else its dir."""
    for d in [path.parent, *path.parent.parents]:
        if any((d / m).exists() for m in ROOT_MARKERS) or (d / ".git").exists():
            return d
        if d == Path.home() or d == d.parent:
            break
    return path.parent


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    base = Path(argv[1] if len(argv) > 1 else ".").resolve()
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=base,
                             capture_output=True, text=True, check=False).stdout.strip()
        base = Path(top) if top and len(argv) <= 1 else base
    except OSError:
        pass  # not a git checkout — audit the dir as given
    hits = audit(base)
    if hits:
        print("UX baseline — below the top-tier floor (rules: ~/.claude/lessons/*ux-baseline.md, forms-ux-baseline.md):")
        print("\n".join(f"  {h}" for h in hits[:80]))
        if len(hits) > 80:
            print(f"  … {len(hits) - 80} more")
        print(f"↳ {len(hits)} to fix. NO escape — fix the code; a wrong rule gets fixed in ux_baseline.py itself.")
        return 1
    return 0


# ---------- selftest ----------

def selftest() -> int:
    import tempfile

    bad = {
        "date via FormField": ('<FormField name="pickupDate" render={() => (<FormItem><FormLabel>x</FormLabel>\n<Input {...field} />', "DateField"),
        "when register": ("<Label>When</Label><Input id=\"when\" {...register('when_text')} />", "DateField"),
        "starts_at": ("<Label/><Input {...register('starts_at')} />", "DateField"),
        "native number": ('<Label/><Input type="number" />', "inputMode"),
        "native date": ('<input type="date" />', "DateField"),
        "file": ('<input type="file" />', "FileDrop"),
        "format ph": ('<Label/><Input placeholder="DD.MM.YYYY" />', "format"),
        "phone": ("<Label/><Input {...register('phone')} autoComplete=\"tel\" />", "PhoneField"),
        "money": ('<Label/><Input id="price" />', "MoneyField"),
        "address": ("<Label/><Input {...register('streetAddress')} />", "AddressField"),
        "otp": ("<Label/><Input {...register('pin')} />", "one-time-code"),
        "area": ("<Label>Area</Label><Input id=\"area\" {...register('area')} />", 'kind="area"'),
        "pickup location": ("<Label/><Input {...register('pickup_location')} />", 'kind="area"'),
        "password": ("<Label/><Input type=\"password\" {...register('password')} />", "PasswordField"),
        "email type": ("<Label/><Input {...register('email')} />", "email"),
        "autocomplete": ("<Label/><Input {...register('fullName')} />", "autocomplete"),
        "ph as label": ('<div><Input placeholder="Your message" /></div>', "placeholder used"),
        "confirm": ("if (window.confirm('sure?')) del()", "Undo"),
        "submit": ("<Button>Submit</Button>", "say what it does"),
        "yes/no": ('<SelectItem value="yes">Yes</SelectItem>', "Switch"),
        "url state": ("const [tab, setTab] = useState('a')", "URL"),
        "loading": ("<p>Loading…</p>", "skeleton"),
        "money fmt": ("{price.toFixed(2)}", "Intl"),
        "money fmt usd": ("<b>${(cents / 100).toFixed(2)}</b>", "Intl"),
        "img box": ('<img src={u} alt="" />', "fixed box"),
        "img lazy": ('<img src={u} alt="" className="aspect-video" />', "lazy"),
        "outline": ('<div className="outline-none" />', "focus-visible"),
        "multiline input": ("<Label/>\n<Input\n  id=\"x\"\n  {...register('deliveryDate')}\n/>", "DateField"),
        # mobile-first
        "max- prefix": ('<div className="flex max-md:flex-col" />', "desktop-first"),
        "100vh": ('<main className="h-screen" />', "dvh"),
        "wide": ('<aside className="w-[480px]" />', "overflows"),
        "hover only": ('<span className="opacity-0 group-hover:opacity-100" />', "hover"),
        "small target": ('<Button size="icon" className="size-8"><X/></Button>', "44px"),
        "small input text": ('<Label/><Input className="text-sm" id="title" />', "16px"),
        # other stacks
        "svelte date": ('<label>Pickup</label><input name="pickup_date" type="text">', "DateField"),
        "vue confirm": ('<button @click="confirm(\'Delete?\')">x</button>', "Undo"),
        "bare alert": ("alert('No filter to save.')", "Undo"),
        "multiline prompt": ("const n = prompt(\n  'Save as'\n)", "Undo"),
        "html submit": ('<button type="submit">Submit</button>', "say what it does"),
        # forms plan
        "dob text": ("<Label/><Input {...register('dateOfBirth')} />", "MemorableDate"),
        "dob calendar": ('<DateField name="dob" value={v} onChange={set} />', "MemorableDate"),
        "birthday picker": ("<DatePicker id=\"birthday\" />", "MemorableDate"),
        "disabled submit": ("<Button disabled={!form.formState.isValid}>Create account</Button>", "error summary"),
        "disabled submit or": ("<button disabled={busy || !isValid}>Send</button>", "error summary"),
        "confirm email": ("<Label/><Input type=\"email\" {...register('confirmEmail')} />", "drop the repeat"),
        "repeat password": ("<Label/><Input {...register('password_repeat')} />", "drop the repeat"),
        "card number": ("<Label/><Input {...register('cardNumber')} />", "Stripe"),
        "cvc": ('<Label/><Input id="cvc" />', "Stripe"),
        "iban": ("<Label/><Input {...register('iban')} />", "IbanField"),
        "country text": ("<Label/><Input {...register('country')} />", "CountryField"),
    }
    good = {
        "file behind button, image/* accept": '<input\n  type="file"\n  accept="image/*,.pdf"\n  className="sr-only"\n  onChange={(e) => go(e)}\n/>\n{/* a later real comment */}',
        "free text": "<Label>Title</Label><Input {...register('title')} />",
        "airport code": "<Label/><Input id=\"airport_code\" />",
        "update not date": "<Label/><Input {...register('updateNote')} />",
        "timeline": "<Label/><Input {...register('timeline')} />",
        "birth place not a date": "<Label/><Input autoComplete=\"off\" {...register(`people.${i}.birthPlace`)} />",
        "email ok": '<Label/><Input type="email" autoComplete="email" {...register(\'email\')} />',
        "mail address is email": '<Label/><Input id="mail-address" type="email" autoComplete="email" />',
        "name ok": "<Label/><Input autoComplete=\"name\" {...register('fullName')} />",
        "html autocomplete": '<label>Name</label><input name="full_name" autocomplete="name">',
        "search aria": '<Input aria-label="Search" placeholder="Search posts" />',
        "field wrapper label": '<Field id="q" label={t("x")}>\n  <Input placeholder="e.g. 3" />\n</Field>',
        "img ok": '<img src={u} alt="" className="aspect-video" loading="lazy" />',
        "focus ok": '<div className="outline-none focus-visible:ring-2" />',
        "focus within wrapper": '<div className="flex focus-within:ring-2">\n  <input\n    aria-label="Search"\n    className="outline-none"\n  />\n</div>',
        "picker sheet search": "const [open, setOpen] = useState(false);\nconst [search, setSearch] = useState(\"\");",
        "tap-area target": '<Link to="/n" aria-label="Notifications" className="tap-area size-9" />',
        "comment": "// window.confirm('x') used to live here\n<Label/><Input id=\"title\" />",
        "checkbox": '<input type="checkbox" />',
        "send label": "<Button>Post request</Button>",
        "gb not money": "<b>{(bytes / 1e9).toFixed(2)} GB</b> reclaimable",
        "numeric text": '<Label/><Input type="text" inputMode="numeric" id="throttle" />',
        "custom confirm dialog": "const { ok } = await confirm({ title: 'Delete?' })",
        "url": 'const u = "https://x.dev/a"; // ok',
        "hidden file": '<input ref={f} type="file" className="hidden" />',
        "combobox query": '<Command>\nconst [query, setQuery] = useState("")',
        "mobile-first ok": '<div className="flex flex-col md:flex-row h-dvh" />',
        "wide on desktop": '<aside className="w-full md:w-[480px]" />',
        "wide capped": '<div className="w-[480px] max-w-full" />',
        "hover w/ touch": '<span className="opacity-0 group-hover:opacity-100 pointer-coarse:opacity-100" />',
        "big target": '<Button className="h-11 md:h-8">Save draft</Button>',
        "icon in button": '<Button className="h-11"><X className="size-4" /></Button>',
        "input text ok": '<Label/><Input className="text-base md:text-sm" id="title" />',
        "submit disabled while sending": "<Button disabled={form.formState.isSubmitting}>Create account</Button>",
        "event date calendar ok": '<DateField name="eventDate" value={v} onChange={set} />',
        "country code ok": "<Label/><Input autoComplete=\"off\" {...register('countryCode')} />",
        "split name w/ autofill ok": "<Label/><Input autoComplete=\"given-name\" {...register('firstName')} />",
    }
    cli_bad = {
        ("x.py", 'print("Error: no file")'): "stderr",
        ("x.py", 'name = input("Name? ")'): "isatty",
        ("x.py", 'RED = "\\033[31m"'): "NO_COLOR",
        ("x.go", 'fmt.Println("failed to open")'): "Stderr",
        ("x.rs", 'println!("error: bad")'): "eprintln",
        ("x.sh", 'echo "Error: missing arg"'): ">&2",
        ("x.sh", 'read -p "Continue? " ans'): "[ -t 0 ]",
        ("tool", '#!/usr/bin/env bash\necho "failed"'): ">&2",
    }
    cli_good = {
        ("x.py", 'print("Error: no file", file=sys.stderr)'),
        ("x.py", 'if sys.stdin.isatty():\n    name = input("Name? ")'),
        ("x.py", 'RED = "\\033[31m" if sys.stdout.isatty() and not os.environ.get("NO_COLOR") else ""'),
        ("x.py", '# print("error: old")'),
        ("x.py", "fixture = 'print(\"Error: no config\")'"),
        ("x.go", 'fmt.Fprintln(os.Stderr, "failed to open")'),
        ("x.sh", 'echo "Error: missing arg" >&2'),
        ("x.sh", 'echo "Done — next: make test"'),
        ("x.sh", 'echo "errors page: $url"'),  # the word "errors" naming a page is not an error
        ("x.sh", 'read -r -p "Halt? [y/N] " ans </dev/tty || ans=""'),
        ("x.py", 'print(f"ERROR: no key — run `make key` first.",\n      file=sys.stderr)'),
        ("x.sh", "printf 'Could not reach — run: ssh x' \\\n  >&2"),
    }
    fails = 0
    if file_hits('#!/bin/bash\n\n# c\nif x; then\n  echo "Error: x"\nfi', "t.sh") != \
            [(5, "error printed to stdout → echo … >&2 and exit 1")]:
        fails += 1
        print("FAIL line numbers drift after comment stripping")
    if not SCRATCH.search("/private/tmp/claude-501/-Users-x-code-app/0f1e/scratchpad/check.sh") or \
            SCRATCH.search("/Users/x/code/scratchpad/app/index.html"):
        fails += 1
        print("FAIL SCRATCH must match only Claude's session scratchpad")
    css_bad = {"@media (max-width: 768px) { .a{} }": "desktop-first", ".a{height:100vh}": "100dvh"}

    def check(name, got, want=None):
        nonlocal fails
        joined = " | ".join(m for _, m in got)
        if (want is None and got) or (want is not None and want not in joined):
            fails += 1
            print(f"FAIL {name}: wanted {want!r}, got {joined!r}")

    for name, (src, want) in bad.items():
        ext = ".svelte" if name.startswith("svelte") else ".vue" if name.startswith("vue") else \
            ".html" if name.startswith("html") else ".tsx"
        check(f"web-bad/{name}", file_hits(src, "a" + ext), want)
    for name, src in good.items():
        check(f"web-good/{name}", file_hits(src, "a.tsx"))
    for (fn, src), want in cli_bad.items():
        check(f"cli-bad/{fn}:{src[:24]}", file_hits(src, fn), want)
    for fn, src in cli_good:
        check(f"cli-good/{fn}:{src[:24]}", file_hits(src, fn))
    for src, want in css_bad.items():
        check(f"css-bad/{src[:20]}", file_hits(src, "a.css"), want)
    check("desktop skips mobile", file_hits('<div className="w-[1000px] h-screen max-md:hidden" />'
                                            "\nconst [page, setPage] = useState('a')", "a.tsx", mobile=False))
    check("desktop keeps widgets", file_hits("<Label/><Input {...register('dueDate')} />", "a.tsx", mobile=False),
          "DateField")
    check("css-good", file_hits("@media (min-width: 768px) { .a{height:100dvh} }", "a.css"))

    routes = "".join(f'<Route path="/r{i}" />' for i in range(7))
    bare = f"useQuery(q); useMutation(m); <div className='animate-in fixed bottom-0' />{routes}"
    full = (bare + "<Toaster/><Skeleton/> refetch navigator.onLine document.title"
            " motion-reduce: 'system' <CommandDialog/> safe-area-inset md:flex lg:grid max-w-7xl")
    page = '<html><head><meta name="viewport" content="width=device-width"><meta name="theme-color">' \
           '<link rel="apple-touch-icon"></head></html>'
    swap = "import '@fontsource/figtree/latin-400.css';"
    app_cases = (("bare web app", bare + swap, None, 19), ("complete web app", full, page, 0))
    pw = '<label>Passwort <input id="password" type="password" autocomplete="current-password"></label>'
    toggle = '<button aria-controls="password">Zeigen</button><script>e.getModifierState("CapsLock")</script>'
    check("vanilla password with show/hide + Caps Lock", file_hits(pw + toggle, "a.html"))
    check("vanilla password, no toggle", file_hits(pw, "a.html"), "PasswordField")
    check("vanilla new password needs strength", file_hits(pw.replace("current", "new") + toggle, "a.html"),
          "PasswordField")
    for label, src, want in (("vanilla page, status line", 'fetch(u, {method: "POST"}); <p role="status">', 0),
                             ("react app, status line only", 'createRoot(r); useMutation(m); <p role="status">', 1)):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_text("<html><title>x</title><script>" + src + "</script></html>")
            got = [h for h in web_app_hits(root, list(root.iterdir()), desktop=True) if "toast" in h]
            if len(got) != want:
                fails += 1
                print(f"FAIL app/{label}: wanted {want} toast finding(s), got {got}")
    for label, src, want in (("offline via the shared OfflineBanner", "<OfflineBanner />", 0),
                             ("no offline handling", "<main />", 1)):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "package.json").write_text(json.dumps({"dependencies": {"react": "19"}}))
            (root / "App.tsx").write_text("createRoot(r); useQuery(q); " + src)
            got = [h for h in web_app_hits(root, list(root.iterdir()), desktop=False) if "offline" in h]
            if len(got) != want:
                fails += 1
                print(f"FAIL app/{label}: wanted {want} offline finding(s), got {got}")
    for label, src, html, want in app_cases:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "package.json").write_text(json.dumps({"dependencies": {"react": "19"}}))
            (root / "App.tsx").write_text(src)
            (root / "index.html").write_text(html or "<html></html>")
            if html:
                (root / "site.webmanifest").write_text("{}")
                (root / "home.spec.ts").write_text('await expectSteadyReload(browser, "/");\n'
                                                   'await expectResponsive(page, "home");')
            got = web_app_hits(root, list(root.iterdir()), desktop=False)
            if len(got) != want:
                fails += 1
                print(f"FAIL app/{label}: wanted {want}, got {len(got)}: {got}")
    for label, spec in (("reload test at the repo top", 'await expectSteadyReload(browser, "/");'),
                        ("no reload test anywhere", 'await page.goto("/");')):
        with tempfile.TemporaryDirectory() as d:  # web app in web/, browser tests in tests/e2e/
            top = Path(d)
            (top / "web").mkdir()
            (top / "web" / "index.html").write_text("<html><title>x</title></html>")
            (top / "tests" / "e2e").mkdir(parents=True)
            (top / "tests" / "e2e" / "steady.spec.ts").write_text(spec)
            files = [p for p in top.rglob("*") if p.is_file()]
            got = [h for h in web_app_hits(top / "web", files, desktop=False) if "reload test" in h]
            if bool(got) != (label == "no reload test anywhere"):
                fails += 1
                print(f"FAIL app/{label}: got {got}")
    for label, spec in (("screen-size test", 'await expectResponsive(page, "feed");'),
                        ("screen-size call only in a comment", '// await expectResponsive(page, "feed");'),
                        ("no screen-size test", 'await page.goto("/");')):
        with tempfile.TemporaryDirectory() as d:
            top = Path(d)
            (top / "web" / "e2e").mkdir(parents=True)
            (top / "web" / "index.html").write_text("<html><title>x</title></html>")
            (top / "web" / "e2e" / "responsive.spec.ts").write_text(spec)
            files = [p for p in top.rglob("*") if p.is_file()]
            got = [h for h in web_app_hits(top / "web", files, desktop=False) if "screen-size test" in h]
            if bool(got) != (label != "screen-size test"):
                fails += 1
                print(f"FAIL app/{label}: got {got}")
    with tempfile.TemporaryDirectory() as d:  # the gate audits web/ alone; the test is in the repo's tests/e2e/
        top = Path(d)
        (top / "web").mkdir()
        (top / "web" / "index.html").write_text("<html><title>x</title></html>")
        (top / "tests" / "e2e").mkdir(parents=True)
        (top / "tests" / "e2e" / "steady.spec.ts").write_text('await expectSteadyReload(browser, "/");')
        subprocess.run(["git", "init", "-q"], cwd=top, check=True)
        subprocess.run(["git", "add", "-A"], cwd=top, check=True)
        got = [h for h in audit(top / "web") if "reload test" in h]
        if got:
            fails += 1
            print(f"FAIL app/reload test found from the web/ folder alone: got {got}")
    with tempfile.TemporaryDirectory() as d:  # IaC repo: one built page + a message template
        root = Path(d)
        (root / "pyproject.toml").write_text("[project]\n")
        for sub, name, body in (("site", "index.html", '<meta charset="utf-8"><title>book</title>'),
                                ("config", "card.tmpl", "{{ define \"x\" }}<b>alert</b>{{ end }}"),
                                ("driver", "drive.js", "await fetch('/api')")):
            (root / sub).mkdir()
            (root / sub / name).write_text(body)
        got = web_roots(root, [p for p in root.rglob("*") if p.is_file()])
        if [r for r, _ in got] != [root / "site"]:
            fails += 1
            print(f"FAIL app/loose-page roots: wanted only site/, got {got}")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "cli.py").write_text("import argparse\np = argparse.ArgumentParser()\n")
        (root / "main.go").write_text("package main\nfunc main(){ flag.Parse() }\n")
        (root / "tui.py").write_text("from textual.app import App\n")
        (root / "package.json").write_text('{"dependencies":{"electron":"30","react":"19"}}')
        files = list(root.iterdir())
        for label, got, want in (("cli", cli_app_hits(files), 4), ("tui", tui_app_hits(files), 2),
                                 ("desktop", desktop_app_hits(root, files), 3)):
            if len(got) != want:
                fails += 1
                print(f"FAIL app/{label}: wanted {want}, got {len(got)}: {got}")
    # The menu rule is for Mac apps; an iPhone app has no menu bar (2026-11-01:
    # an iPhone test helper built for iphoneos, was flagged as a Mac app).
    swift_app = "import SwiftUI\n@main\nstruct A: App { var body: some Scene { WindowGroup { Text(\"x\") } } }\n"
    for label, build, want in (
        ("xcode iphoneos", ("x.xcodeproj/project.pbxproj", "SDKROOT = iphoneos;\n"), 0),
        ("xcode macosx", ("x.xcodeproj/project.pbxproj", "SDKROOT = macosx;\n"), 1),
        ("swiftpm iOS only", ("Package.swift", "platforms: [.iOS(.v17)],\n"), 0),
        ("swiftpm macOS", ("Package.swift", "platforms: [.macOS(.v14), .iOS(.v17)],\n"), 1),
        ("no build file", None, 1),
    ):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "App.swift").write_text(swift_app)
            if build:
                (root / build[0]).parent.mkdir(parents=True, exist_ok=True)
                (root / build[0]).write_text(build[1])
            got = desktop_app_hits(root, [p for p in root.rglob("*") if p.is_file()])
            if len(got) != want:
                fails += 1
                print(f"FAIL app/swift {label}: wanted {want}, got {got}")
    with tempfile.TemporaryDirectory() as d:  # docstring Usage: block with real runs = examples
        root = Path(d)
        (root / "cli.py").write_text('"""\nUsage:\n    uv run cli.py --source X\n"""\nimport argparse\n')
        got = cli_app_hits(list(root.iterdir()))
        if got != ["Python CLI has no --version"]:
            fails += 1
            print(f"FAIL app/cli docstring usage: wanted only --version, got {got}")
    for label, src, want in (
        ("go 127.0.0.1", 'const host = "127.0.0.1"\nsrv.ListenAndServe()', True),
        ("go all interfaces", 'http.ListenAndServe(":8080", mux)', False),
        ("py 0.0.0.0", 'app.run(host="0.0.0.0")', False),
        ("py localhost", 'uvicorn.run(app, host="127.0.0.1", port=8765)', True),
    ):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / ("main.go" if "go" in label else "app.py")
            f.write_text(src)
            if localhost_only([f]) != want:
                fails += 1
                print(f"FAIL localhost_only/{label}: wanted {want}")
    with tempfile.TemporaryDirectory() as d:
        ext = Path(d)
        (ext / "manifest.json").write_text('{"manifest_version": 3}')
        (ext / "package.json").write_text('{"devDependencies":{"vite":"7"}}')
        (ext / "popup.html").write_text('<style>:root{color-scheme: light dark} .a{transition: opacity .2s}</style>'
                                        "<script>fetch('/x', {method: 'POST'})</script>")
        got = web_app_hits(ext, list(ext.iterdir()), desktop=False)
        if got != ["animations ignore reduced-motion → @media (prefers-reduced-motion: reduce) in the token sheet"]:
            fails += 1
            print(f"FAIL app/extension: wanted only the motion rule, got {got}")
    with tempfile.TemporaryDirectory() as d:
        dot = Path(d)
        (dot / ".chezmoi.toml.tmpl").write_text('[data]\nemail = "{{ .email }}"\n')
        (dot / "run.sh.tmpl").write_text('#!/bin/bash\necho "Error: no brew" \n')
        if web_roots(dot, list(dot.iterdir())):
            fails += 1
            print("FAIL chezmoi templates were treated as a web app")
        if ">&2" not in " ".join(m for _, m in file_hits(_read(dot / "run.sh.tmpl"), dot / "run.sh.tmpl")):
            fails += 1
            print("FAIL foo.sh.tmpl should get the shell rules")
    with tempfile.TemporaryDirectory() as d:
        app = Path(d)
        (app / "CountryField.tsx").write_text("// adapted: i18n-iso-countries instead of react-phone-number-input\nexport function CountryField(){ return null }")
        if any("phone" in h for h in form_validation_hits(app, list(app.iterdir()))):
            fails += 1
            print("FAIL a comment naming a phone library counted as a phone field")
        (app / "Contact.tsx").write_text("import { PhoneField } from './PhoneField'\nexport const C = () => <PhoneField />")
        if not any("unchecked in the browser" in h for h in form_validation_hits(app, list(app.iterdir()))):
            fails += 1
            print("FAIL a real PhoneField without zPhone was not flagged")
    with tempfile.TemporaryDirectory() as d:
        lib = Path(d)
        (lib / "package.json").write_text('{"dependencies":{"react":"19"}}')
        (lib / "Field.tsx").write_text("export function Field(){ fetch('/x', {method: 'POST'}); return null }")
        if web_app_hits(lib, list(lib.iterdir()), desktop=False):
            fails += 1
            print("FAIL a component library got app-shell rules")
    with tempfile.TemporaryDirectory() as d:
        app = Path(d)
        subprocess.run(["git", "init", "-q"], cwd=app, check=False)
        (app / "web").mkdir()
        (app / "web" / "index.html").write_text("<html></html>")
        (app / "web" / "Contact.tsx").write_text("import { PhoneField } from './fields/PhoneField'\ncreateRoot(x)")
        (app / "handlers.go").write_text('func ok(s string) bool { return len(s) > 6 }')
        (app / "web" / "AddressField.tsx").write_text("export function AddressField(){ return null }")
        mine = [p for p in app.rglob("*") if p.is_file() and ".git" not in p.parts]
        got = " | ".join(form_validation_hits(app / "web", mine))
        for want in ("unchecked in the browser", "server accepts any phone", "AddressField with no geocoder"):
            if want not in got:
                fails += 1
                print(f"FAIL form validation: wanted {want!r} in {got!r}")
        (app / "web" / "Contact.tsx").write_text("import { isValidPhoneNumber } from 'react-phone-number-input'\n<PhoneField/>")
        (app / "handlers.go").write_text('import "github.com/nyaruka/phonenumbers"')
        (app / "web" / "AddressField.tsx").write_text("export function AddressField(){ fetch('https://photon.komoot.io/api/') }")
        if form_validation_hits(app / "web", mine):
            fails += 1
            print(f"FAIL form validation: a validated app still flagged: {form_validation_hits(app / 'web', mine)}")
    if (is_ux_file(Path("scratch/project/Main.dc.html")) or is_ux_file(Path("video/scenes.render.html"))
            or not is_ux_file(Path("web/index.html"))):
        fails += 1
        print("FAIL is_ux_file: an artboard or render template counts as app UI, or a real page doesn't")
    with tempfile.TemporaryDirectory() as d:
        repo = Path(d)
        (repo / "design" / "mockups").mkdir(parents=True)
        page = '<!doctype html><html lang="de"><head><meta charset="utf-8"><title>x</title></head><body></body></html>'
        (repo / "design" / "mockups" / "Main.dc.html").write_text(page)
        (repo / "video").mkdir()
        (repo / "video" / "scenes.render.html").write_text(page)
        (repo / "video" / "package.json").write_text('{"dependencies":{"playwright":"1.62.1"}}')
        files = [p for p in repo.rglob("*") if p.is_file()]
        if web_roots(repo, files):
            fails += 1
            print(f"FAIL web_roots: artboards or a render template became an app root: {web_roots(repo, files)}")
        (repo / "site").mkdir()
        (repo / "site" / "index.html").write_text(page)
        files = [p for p in repo.rglob("*") if p.is_file()]
        if [r for r, _ in web_roots(repo, files)] != [repo / "site"]:
            fails += 1
            print(f"FAIL web_roots: a real page next to artboards isn't its own root: {web_roots(repo, files)}")
        (repo / "cv").mkdir()
        (repo / "cv" / "cv.html").write_text(page.replace("</head>", "<style>@page { size: A4; }</style></head>"))
        files = [p for p in repo.rglob("*") if p.is_file()]
        if [r for r, _ in web_roots(repo, files)] != [repo / "site"]:
            fails += 1
            print(f"FAIL web_roots: a print page (@page, no viewport) became an app root: {web_roots(repo, files)}")
    with tempfile.TemporaryDirectory() as d:
        app = Path(d)
        (app / "package.json").write_text('{"dependencies":{"react":"19","vite":"8"}}')
        (app / "src" / "pages").mkdir(parents=True)
        (app / "src" / "main.tsx").write_text("createRoot(document.getElementById('root')).render(<App/>)")
        routes = "".join(f'<Route path="/{n}" element={{<P{n}/>}} />\n' for n in "abcd")
        routes += '<Route path="/" element={<Navigate to="/a" />} />\n<Route path="*" element={<Navigate to="/a" />} />\n'
        (app / "src" / "App.tsx").write_text(routes)
        for n in ["A", "B", "C", "D", "A.test"]:
            (app / "src" / "pages" / f"{n}.tsx").write_text("<Route path='/x' element={<X/>} />" if n == "A.test" else "export default 1")
        files = [p for p in app.rglob("*") if p.is_file()]
        if any("Cmd+K" in h for h in web_app_hits(app, files, False)):
            fails += 1
            print("FAIL routes: a 4-page app (+redirects, +a test) was asked for a Cmd+K palette")
        (app / "src" / "App.tsx").write_text(
            routes + '<Route\n  path="/dev/components"\n  element={<Gallery />}\n/>\n<Route path="/dev/forms" element={<F/>} />\n')
        files = [p for p in app.rglob("*") if p.is_file()]
        if any("Cmd+K" in h for h in web_app_hits(app, files, False)):
            fails += 1
            print("FAIL routes: a 4-page app's two /dev/ galleries counted as pages")
        (app / "scripts").mkdir()
        (app / "scripts" / "libs.ts").write_text(
            'b.onResolve({ filter: /^react$/ }, () => ({ path: "react", namespace: "win" }));\n'
            'b.onResolve({ filter: /^react-dom$/ }, () => ({ path: "react-dom", namespace: "win" }));')
        files = [p for p in app.rglob("*") if p.is_file()]
        if any("Cmd+K" in h for h in web_app_hits(app, files, False)):
            fails += 1
            print("FAIL routes: a build script's bundler paths counted as pages")
        for n in "EFG":
            (app / "src" / "pages" / f"{n}.tsx").write_text("export default 1")
        files = [p for p in app.rglob("*") if p.is_file()]
        if not any("Cmd+K" in h for h in web_app_hits(app, files, False)):
            fails += 1
            print("FAIL routes: a 7-page app no longer gets the Cmd+K hint")
        (app / "src" / "main.tsx").write_text(
            "createRoot(document.getElementById('root')).render(<App/>)\n"
            'addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") open(); });')
        files = [p for p in app.rglob("*") if p.is_file()]
        if any("Cmd+K" in h for h in web_app_hits(app, files, False)):
            fails += 1
            print("FAIL routes: a 7-page app with its own ⌘K handler was told it has no Cmd+K")
    plain = ".a{max-width:1240px;margin:0 auto} @media (min-width: 768px){.a{}} @media (min-width: 1024px){.b{}}"
    got = responsive_hits(Path("/nonexistent"), "", plain, [])
    if got:
        fails += 1
        print(f"FAIL responsive: plain-CSS breakpoints and a width cap still flagged: {got}")
    got = responsive_hits(Path("/nonexistent"), "", "@media (max-width: 1200px){.a{max-width:20px}}", [])
    if len(got) != 3:
        fails += 1
        print(f"FAIL responsive: a desktop-first query or a small max-width passed as a layout: {got}")
    total = len(bad) + 4 + 1 + 2 + 1 + 2 + 2 + 1 + len(good) + len(cli_bad) + len(cli_good) + len(css_bad) + 1 + 5 + 1 + 2 + 5
    print("ux_baseline selftest:", "PASS" if not fails else f"{fails} FAILED", f"({total} cases)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
