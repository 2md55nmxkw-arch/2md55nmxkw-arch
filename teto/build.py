"""Render every README piece to SVG, once per GitHub theme, and write README.md from the template.

    python teto/build.py

Inputs: teto/config.json (what to show), teto/data.json (GitHub numbers, see fetch.py),
teto/state.json (baguettes, guests, Teto's last reply, see interact.py). Output: assets/teto/*.svg
with content-hashed names (so GitHub's image cache never serves a stale copy) and README.md.

Teto has moods (lib.mood). Hungry: nobody fed her for a few days, so she says so, the feed button
breathes and the banner loses its glow. Happy: for a day after a baguette the banner glows and
sparkles. Birthday: April 1st, with its own line, a banner with confetti and a highlighted 0401.
In December it snows in the banner, around the end of March petals fall.
TETO_NOW=2027-04-01T03:00:00Z python teto/build.py previews a date.

Full-width pieces are fluid (lib.fluid): they keep their pixel height and real text size at any
column width and switch layout on their own, from wide down to phone-narrow. They share
one edge grid: content starts at x=0 and ends at 100%, so every block lines up with the others.
"""
import re
import urllib.parse

from lib import (FIT, REPO, THEMES, anchor, avatar_uri, balance, cap_height, char_widths, ellipsize,
                 esc, fam, fluid, fonts_css, load_json, measure, mood, now, parse_time, short_hash, svg,
                 top_feeder, wrap)

OUT = REPO / "assets" / "teto"
CFG = load_json("config.json")
DATA = load_json("data.json", {})
STATE = load_json("state.json")
NOW = now()
MOOD = mood(STATE, CFG, NOW)
# Never reuse an earlier day's snapshot when an interaction triggers a build.
if DATA.get("through") != NOW.date().isoformat() or len(DATA.get("activity", [])) != 84:
    DATA = {}


def activity_line():
    week = DATA.get("week_contributions")
    if week is None:
        return "I'm on baguette duty. Feed me, poke me, or ask me for news!"
    unit = "contribution" if week == 1 else "contributions"
    return f"{week} {unit} in the seven days through {DATA['through']}. I've been counting!"


HUNGRY = ("{d} days without a baguette. I'm counting.",
          "Day {d} with no bread. My drills are starting to droop.",
          "It has been {d} days. The red button is right there.")
BIRTHDAY = "It's April 1st, my birthday. I started out as a joke and I'm still here."


def spoken_lines():
    """What the dialogue types: who this is, recent activity, Teto's last reply. On her birthday she
    opens with that. When she is hungry and nobody has talked to her for a day, she says so instead
    of repeating the old reply (a fresh reply stays, so a poke still shows up on the profile)."""
    first = BIRTHDAY if MOOD["birthday"] else CFG["intro"]
    last = STATE["reply"]
    event = STATE.get("last_event")
    quiet = not event or (NOW - parse_time(event["at"])).days >= 1
    if quiet:
        last = "One baguette at a time. That's how you get me to sing!"
    elif event.get("action") == "news":
        last = f"Thanks for asking, @{event['user']}! Now, about that baguette..."
    if MOOD["hungry"] and quiet:
        d = MOOD["days"]
        if d is None:
            last = "Nobody has fed me yet. The red button is right there."
        elif MOOD["birthday"]:
            last = f"It's my birthday and I haven't had a baguette for {d} days."
        else:
            last = HUNGRY[d % len(HUNGRY)].format(d=d)
    return [first, activity_line(), last]


# ---------------------------------------------------------------- dialogue
# layouts it shows on, font size, line height, longest line
DIALOGUE = (("w", 22, 32, 660), ("m", 20, 30, FIT["m"] - 40), ("s", 19, 28, FIT["s"] - 40), ("n", 16, 24, FIT["n"] - 16))


def dialogue(th):
    lines = spoken_lines()
    laid = [(cls, size, lh, [wrap(t, "ms500", size, max_w) for t in lines]) for cls, size, lh, max_w in DIALOGUE]
    # one height for every layout: fewer, longer lines when wide; more, shorter ones when narrow
    H = round(max((max(len(g) for g in groups) - 1) * lh + size for _, size, lh, groups in laid) + 30)

    # timing depends on the text only, so every layout types in step
    dt_char, lead, tail = 0.032, 0.25, 3.6
    windows, starts, t = [], [], lead
    for text in lines:
        win = max(7.0, len(text) * dt_char + tail)
        starts.append(t)
        windows.append(win)
        t += win
    T = t
    css = [f".t{{{fam('ms500')};fill:{th['fg']}}}",
           "@keyframes b{0%{opacity:1}50%{opacity:0}100%{opacity:1}}.blink{animation:b 1s steps(1) infinite}"]
    for gi in range(len(lines)):
        win, s0 = windows[gi], starts[gi]
        fade_a = (win - 0.35) / T * 100
        vis = win / T * 100
        css.append(f"@keyframes g{gi}{{0%{{opacity:1}}{fade_a:.3f}%{{opacity:1}}{vis:.3f}%{{opacity:0}}100%{{opacity:0}}}}"
                   f".g{gi}{{opacity:0;animation:g{gi} {T:.2f}s linear infinite;animation-delay:{s0:.2f}s}}")
        css.append(f"@keyframes c{gi}{{0%{{fill-opacity:1}}{vis - 0.001:.3f}%{{fill-opacity:1}}{vis:.3f}%{{fill-opacity:0}}"
                   f"100%{{fill-opacity:0}}}}.c{gi}{{fill-opacity:0;animation:c{gi} {T:.2f}s linear infinite}}")

    body = []
    for cls, size, lh, groups in laid:
        max_lines = max(len(g) for g in groups)
        cap = cap_height("ms500", size)
        y_first = (H - (max_lines - 1) * lh) / 2 + cap / 2
        tier = []
        for gi, g in enumerate(groups):
            s0 = starts[gi]
            off = (max_lines - len(g)) * lh / 2
            parts, k, end = [], 0, (0, 0)
            for li, line in enumerate(g):
                y = y_first + off + li * lh
                ws = char_widths(line, "ms500", size)
                x = -sum(ws) / 2  # relative to the centre anchor
                spans = []
                for ch, cw in zip(line, ws):
                    if ch != " ":
                        spans.append(f'<tspan x="{x:.1f}" class="c{gi}" style="animation-delay:{s0 + k * dt_char:.3f}s">{esc(ch)}</tspan>')
                    x += cw
                    k += 1
                k += 1  # the wrapped space
                parts.append(f'<text class="t" y="{y:.1f}" style="font-size:{size}px">{"".join(spans)}</text>')
                end = (x, y)
            cx, cy = end
            parts.append(f'<g class="blink"><rect x="{cx + 3:.1f}" y="{cy - cap - 3:.1f}" width="2" height="{cap + 7:.1f}" '
                         f'rx="1" fill="{th["teto"]}" class="c{gi}" style="animation-delay:{s0 + k * dt_char:.3f}s"/></g>')
            tier.append(f'<g class="g{gi}">{"".join(parts)}</g>')
        body.append(f'<g class="L {cls}">{anchor("50%", "".join(tier))}</g>')

    css.append("@media (prefers-reduced-motion:reduce){.g0{animation:none;opacity:1}.g1,.g2{animation:none;opacity:0}"
               ".c0{animation:none;fill-opacity:1}.blink{animation:none}}")
    alt = " / ".join(lines)
    return fluid(H, "".join(body), fonts_css({"ms500": "".join(lines)}) + "".join(css), "Kasane Teto: " + alt), alt, H


# ---------------------------------------------------------------- small pieces
def button(th, label, primary=False):
    """The primary button is filled Teto red, the others are outlines. 2px of air on each side is
    part of the image, which with the space between the <img> tags makes an 8px gap. Padding and
    air are sized so the three buttons still share one line in a 328px column (a 360px phone).
    While Teto is hungry the primary button breathes."""
    size, h, mx, pad = 13, 32, 2, 12
    w = round(measure(label, "ms500", size) + 2 * pad) + 2 * mx
    css = ""
    if primary:
        box, ink = f'<rect class="hp" x="{mx}" width="{w - 2 * mx}" height="{h}" rx="6" fill="{th["btn"]}"/>', th["btnFg"]
        if MOOD["hungry"]:
            css = ("@keyframes hp{0%,100%{opacity:1}50%{opacity:.62}}.hp{animation:hp 1.8s ease-in-out infinite}"
                   "@media (prefers-reduced-motion:reduce){.hp{animation:none}}")
    else:
        box = (f'<rect x="{mx + .5}" y=".5" width="{w - 2 * mx - 1}" height="{h - 1}" rx="5.5" fill="none" '
               f'stroke="{th["border"]}"/>')
        ink = th["fg"]
    body = (f'{box}<text x="{mx + pad}" y="{h / 2 + cap_height("ms500", size) / 2:.1f}" '
            f'style="{fam("ms500")};font-size:{size}px" fill="{ink}">{esc(label)}</text>')
    return svg(w, h, body, fonts_css({"ms500": label}) + css, label), label, h


def counter(th):
    """Baguettes so far and who or what is behind the number; under it, ten pips that fill up
    towards the next round baguette, with what that one brings."""
    n, who, d = STATE["baguettes"], STATE.get("last_feeder"), MOOD["days"]
    unit = f"{n} baguette{'s' if n != 1 else ''}"
    if n == 0 or d is None:
        full = short = "No baguettes yet · be the first to feed her"
    elif MOOD["birthday"] and MOOD["hungry"]:
        full, short = f"{unit} so far · it's her birthday and she's hungry", f"{unit} · birthday, and hungry"
    elif MOOD["birthday"]:
        full, short = f"{unit} so far · today is her birthday", f"{unit} · it's her birthday"
    elif MOOD["hungry"]:
        full, short = f"{unit} so far · she hasn't eaten for {d} days", f"{unit} · hungry for {d} days"
    else:
        full = f"{unit} so far · the last one came from @{who}"
        short = ellipsize(f"{unit} · last from @{who}", "ms400", 12, FIT["n"] - 8)
    h = 40
    y = 10 + cap_height("ms400", 12) / 2
    text = (f'<text class="{{c}}" x="50%" y="{y:.1f}" text-anchor="middle" style="{fam("ms400")};font-size:12px" '
            f'fill="{th["fgMuted"]}">{{t}}</text>')
    body = text.format(c="L w m s", t=esc(full)) + text.format(c="L n", t=esc(short))

    step, sing = CFG.get("milestone_every", 10), CFG.get("sing_after", 25)
    done = step if n and n % step == 0 else n % step  # a round baguette shows the scale full
    if n and n % step == 0:
        note = f"baguette {n}, a round one"
    elif n < sing:
        note = f"{sing - n} more and she sings"
    else:
        note = f"{step - done} more to baguette {n - done + step}"
    pw, gap, ph = 8, 3, 4
    scale_w = step * pw + (step - 1) * gap
    x0 = -(scale_w + 10 + measure(note, "ms400", 11)) / 2  # pips and note centred as one group
    pips = "".join(f'<rect x="{x0 + i * (pw + gap):.1f}" y="{30 - ph / 2}" width="{pw}" height="{ph}" rx="{ph / 2}" '
                   + (f'fill="{th["teto"]}"/>' if i < done else f'fill="{th["rest"]}" fill-opacity=".5"/>') for i in range(step))
    body += anchor("50%", pips + f'<text x="{x0 + scale_w + 10:.1f}" y="{30 + cap_height("ms400", 11) / 2:.1f}" '
                                 f'style="{fam("ms400")};font-size:11px" fill="{th["fgMuted"]}">{esc(note)}</text>')
    alt = f"{full}; {note}"
    return fluid(h, body, fonts_css({"ms400": full + short + note}), alt), alt, h


def mark(th, mid):
    """0401 on the right edge at height mid, and the width it takes. On Teto's birthday it is
    highlighted: page-coloured digits on a red block."""
    tw = measure("0401", "stencil", 15, 0.9) - 0.9
    y = mid + cap_height("stencil", 15) / 2
    style = f'style="{fam("stencil")};font-size:15px;letter-spacing:.9px"'
    if not MOOD["birthday"]:
        return anchor("100%", f'<text x="{-tw:.1f}" y="{y:.1f}" {style} fill="{th["teto"]}">0401</text>'), tw
    w = tw + 12
    return anchor("100%", f'<rect x="{-w:.1f}" y="{mid - 9}" width="{w:.1f}" height="18" rx="4" fill="{th["teto"]}"/>'
                          f'<text x="{-w + 6:.1f}" y="{y:.1f}" {style} fill="{th["canvas"]}">0401</text>'), w


def rule_row(th, mid, x, label):
    """Tracked label starting at x, a rule, and the 0401 mark: the line every section opens with."""
    lw = measure(label, "ms600", 11, 1.76)
    m, mw = mark(th, mid)
    r = mw + 12  # what the rule leaves free for 0401
    return (f'<text x="{x:.1f}" y="{mid + cap_height("ms600", 11) / 2:.1f}" style="{fam("ms600")};font-size:11px;letter-spacing:1.76px" '
            f'fill="{th["fgMuted"]}">{esc(label)}</text>'
            # x2 is the right edge; shifting the whole line left by r makes it stop short of 0401
            f'<line x1="{x + lw + 12 + r:.1f}" y1="{mid + .5}" x2="100%" y2="{mid + .5}" transform="translate({-r:.1f},0)" '
            f'stroke="{th["border"]}" stroke-opacity=".7"/>' + m)


def separator(th, label, pad):
    """Section label, a rule, and 0401 on the right edge. pad is the air above it."""
    h, mid = pad + 14, pad + 7
    return fluid(h, rule_row(th, mid, 0, label), fonts_css({"ms600": label, "stencil": "0401"}), label.title()), label.title(), h


# ---------------------------------------------------------------- activity
STRIP_Y, STRIP_H = 24, 10


def levels(values):
    """0 for an empty cell, else 1-4 by quartile among the cells that have something."""
    busy = sorted(v for v in values if v > 0)
    if not busy:
        return [0] * len(values)
    cuts = [busy[int((len(busy) - 1) * f)] for f in (0.25, 0.5, 0.75)]
    return [0 if v == 0 else 1 + sum(v > c for c in cuts) for v in values]


def level_fill(th, level):
    """More contributions sit further from the page colour; an empty cell is a faint neutral."""
    if level == 0:
        return f'fill="{th["rest"]}" fill-opacity=".45"'
    return f'fill="{th["ramp"][4 - level]}"'


def strip(th, values, gap, mask_id):
    """A row of equal cells across the full width, separated by a mask."""
    n = len(values)
    cells = "".join(f'<rect x="{i * 100 / n:.3f}%" y="{STRIP_Y}" width="{100 / n:.3f}%" height="{STRIP_H}" {level_fill(th, lv)}/>'
                    for i, lv in enumerate(levels(values)))
    cuts = "".join(f'<rect x="{i * 100 / n:.3f}%" y="{STRIP_Y}" width="{gap}" height="{STRIP_H}" transform="translate({-gap / 2},0)"/>'
                   for i in range(1, n))
    return (f'<mask id="{mask_id}"><rect y="{STRIP_Y}" width="100%" height="{STRIP_H}" rx="3" fill="#fff"/>{cuts}</mask>'
            f'<g mask="url(#{mask_id})">{cells}</g>')


def activity(th):
    """The last 12 weeks, oldest on the left: a cell per day, or a cell per week where the column
    is too narrow for 84 of them. The caption carries the number; the key reads less to more."""
    days = (DATA.get("activity") or [])[-84:]
    weeks = [sum(days[max(0, i - 7):i]) for i in range(len(days), 0, -7)][::-1]  # counted back from today
    total = sum(days)
    h = STRIP_Y + STRIP_H + 32
    y = STRIP_Y + STRIP_H + 22
    n = f"{total:,}"
    nw = measure(n, "ms500", 12)
    tail = {"L w m s": "contributions over 12 weeks", "L n": "contributions · 12 weeks"}
    body = [f'<g class="L w m">{strip(th, days, 2, "d")}</g>', f'<g class="L s n">{strip(th, weeks, 3, "k")}</g>',
            f'<text x="0" y="{y}" style="{fam("ms500")};font-size:12px" fill="{th["fg"]}">{n}</text>']
    body += [f'<text class="{cls}" x="{nw + 4:.1f}" y="{y}" style="{fam("ms400")};font-size:12px" fill="{th["fgMuted"]}">{esc(t)}</text>'
             for cls, t in tail.items()]
    # key on the right edge: less, five swatches, more
    more_w = measure("more", "ms400", 12)
    x = -(more_w + 6 + 5 * 11 - 3)
    key = [f'<text x="{x - 6:.1f}" y="{y}" text-anchor="end" style="{fam("ms400")};font-size:12px" fill="{th["fgMuted"]}">less</text>']
    key += [f'<rect x="{x + i * 11:.1f}" y="{y - 8.5}" width="8" height="8" rx="2" {level_fill(th, i)}/>' for i in range(5)]
    key.append(f'<text x="{-more_w:.1f}" y="{y}" style="{fam("ms400")};font-size:12px" fill="{th["fgMuted"]}">more</text>')
    body.append(anchor("100%", "".join(key)))
    alt = f"{n} contributions over 12 weeks"
    return fluid(h, "".join(body), fonts_css({"ms500": n, "ms400": "".join(tail.values()) + "lessmore"}), alt), alt, h


# ---------------------------------------------------------------- guests
VERB = {"feed": "fed her", "poke": "poked her", "news": "asked what's new", "sing": "asked for a song"}


def guest_list():
    """The last visitors, newest first. Whoever has fed Teto the most always stands first, wearing a
    crown, even when their last visit is too long ago to be in the list. -> [(guest, baguettes or None)]"""
    guests = list(STATE.get("guests") or [])
    top = top_feeder(STATE)
    if not top:
        return [(g, None) for g in guests]
    first = next((g for g in guests if g["user"].lower() == top[0].lower()), {"user": top[0], "action": "feed"})
    rest = [g for g in guests if g is not first][: CFG.get("guests_shown", 8) - 1]
    return [(first, top[1])] + [(g, None) for g in rest]


def guest_title(g, most):
    if most:
        return f"@{g['user']} has fed her the most: {most} baguette{'s' if most != 1 else ''}"
    return f"@{g['user']} {VERB.get(g['action'], 'was here')}"


def guest(th, g, most=None):
    """One of the last visitors: a round avatar in a ring, Teto red if they fed her. The avatar is
    embedded from teto/guests/; until it has been fetched, the first letter of the login stands in.
    most: this is the top feeder, who gets a small crown on the ring."""
    w, h, r = 34, 38, 13
    cx, cy = w / 2, h - w / 2
    uri, css = avatar_uri(g["user"]), ""
    if uri:
        face = (f'<clipPath id="c"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>'
                f'<image href="{uri}" x="{cx - r}" y="{cy - r}" width="{2 * r}" height="{2 * r}" clip-path="url(#c)" '
                f'preserveAspectRatio="xMidYMid slice"/>')
    else:
        letter = g["user"][0].upper()
        css = fonts_css({"ms600": letter})
        face = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{th["rest"]}" fill-opacity=".5"/>'
                f'<text x="{cx}" y="{cy + cap_height("ms600", 13) / 2:.1f}" text-anchor="middle" '
                f'style="{fam("ms600")};font-size:13px" fill="{th["fg"]}">{esc(letter)}</text>')
    ring = th["teto"] if g["action"] == "feed" else th["border"]
    body = face + f'<circle cx="{cx}" cy="{cy}" r="{r + 2.75}" fill="none" stroke="{ring}" stroke-width="1.5"/>'
    if most:
        # three points on a band, with a rim in the page colour so it reads against the ring it sits on
        body += (f'<path d="M{cx - 7} 9.5 L{cx - 7} 2.5 L{cx - 3.5} 6 L{cx} 1 L{cx + 3.5} 6 L{cx + 7} 2.5 L{cx + 7} 9.5 Z" '
                 f'fill="{th["teto"]}" stroke="{th["canvas"]}" stroke-width="2" stroke-linejoin="round" paint-order="stroke"/>')
    alt = guest_title(g, most)
    return svg(w, h, body, css, alt), alt, h


# ---------------------------------------------------------------- footer
def footer(th):
    t = CFG["credits"]
    segs = t.split(" · ")
    size, lh, top = 12, 18, 40
    laid = [(cls, balance(segs, " · ", "ms400", size, max_w))
            for cls, max_w in (("w m", 520), ("s", FIT["s"] - 40), ("n", FIT["n"] - 16))]
    cap = cap_height("stencil", 30)
    big = f'style="{fam("stencil")};font-size:30px;letter-spacing:1.8px"'
    used = {"stencil": "0401", "ms400": t}
    if MOOD["birthday"]:
        # the day the number stands for: 0401 on a red block, and a line under it
        wish = "HAPPY BIRTHDAY, TETO"
        bw = measure("0401", "stencil", 30, 1.8) - 1.8 + 32
        y0 = top + 22 + cap / 2
        body = [anchor("50%", f'<rect x="{-bw / 2:.1f}" y="{top}" width="{bw:.1f}" height="44" rx="8" fill="{th["teto"]}"/>'),
                f'<text x="50%" dx=".9" y="{y0:.1f}" text-anchor="middle" {big} fill="{th["canvas"]}">0401</text>',
                f'<text x="50%" dx=".9" y="{top + 44 + 24}" text-anchor="middle" style="{fam("ms600")};font-size:11px;letter-spacing:1.76px" '
                f'fill="{th["fg"]}">{wish}</text>']
        used["ms600"] = wish
        y1 = top + 44 + 24 + 26
    else:
        y0 = top + cap
        body = [f'<text x="50%" dx=".9" y="{y0:.1f}" text-anchor="middle" {big} fill="{th["teto"]}">0401</text>']
        y1 = y0 + 28
    h = round(y1 + (max(len(lines) for _, lines in laid) - 1) * lh + 10)
    for cls, lines in laid:
        for li, line in enumerate(lines):
            body.append(f'<text class="L {cls}" x="50%" y="{y1 + li * lh:.1f}" text-anchor="middle" '
                        f'style="{fam("ms400")};font-size:{size}px" fill="{th["fgMuted"]}">{esc(line)}</text>')
    return fluid(h, "".join(body), fonts_css(used), t), t, h


# ---------------------------------------------------------------- write
def issue_url(action, prompt):
    body = (f"{prompt}\n\nJust press **Create**. Teto answers here and on the profile in about a minute.\n\n"
            "Please don't change the title.")
    q = urllib.parse.urlencode({"title": f"teto|{action}", "body": body})
    return f"https://github.com/{CFG['owner']}/{CFG['repo']}/issues/new?{q}"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def banner():
    """The banner for Teto's mood and the reader's theme and motion setting. A mood whose
    banner has not been rendered yet (teto/banner/make.sh) falls back to the everyday one."""
    kind = "birthday" if MOOD["birthday"] else "happy" if MOOD["happy"] else MOOD["season"] or ("hungry" if MOOD["hungry"] else "")
    base = "banner-teto" + (f"-{kind}" if kind else "")
    if not all((OUT / f).exists() for f in (f"{base}.webp", f"{base}-static.png", f"{base}-light.webp", f"{base}-light-static.png")):
        base = "banner-teto"
    alt = "Kasane Teto pressed against the glass of your screen, interaction cards floating around her"
    alt += {"banner-teto-birthday": ", confetti falling: it is her birthday", "banner-teto-happy": ", sparkling: she has just been fed",
            "banner-teto-snow": ", snow falling", "banner-teto-sakura": ", cherry petals falling"}.get(base, "")
    at = "./assets/teto/" + base
    return (f'<picture>\n'
            f'    <source media="(prefers-color-scheme: light) and (prefers-reduced-motion: reduce)" srcset="{at}-light-static.png">\n'
            f'    <source media="(prefers-reduced-motion: reduce)" srcset="{at}-static.png">\n'
            f'    <source media="(prefers-color-scheme: light)" srcset="{at}-light.webp">\n'
            f'    <img src="{at}.webp" width="100%" alt="{esc(alt)}">\n'
            f'  </picture>')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {}

    def picture(name, render, full_width=True):
        """Render a piece for both themes and return the <picture> that shows the right one.
        Dark is the default, as in GitHub's own docs for theme-specific images."""
        src = {}
        for theme, th in THEMES.items():
            content, alt, h = render(th)
            fname = f"{name}-{theme}-{short_hash(content)}.svg"
            files[fname] = content
            src[theme] = f"./assets/teto/{fname}"
        size = f'width="100%" height="{h}"' if full_width else f'height="{h}"'
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{src["dark"]}">'
                f'<source media="(prefers-color-scheme: light)" srcset="{src["light"]}">'
                f'<img src="{src["dark"]}" {size} alt="{esc(alt)}"></picture>')

    has_activity = len(DATA.get("activity") or []) == 84
    ctx = {"banner": banner(), "dialogue": picture("dialogue", dialogue), "counter": picture("counter", counter),
           "footer": picture("footer", footer)}

    buttons = [("feed", "Feed her a baguette", "🥖 A baguette for Teto."), ("news", "What's new?", "Teto, what's new?"),
               ("poke", "Poke", "*poke*")]
    if STATE.get("baguettes", 0) >= CFG.get("sing_after", 25):  # nobody is told about this one beforehand
        buttons.append(("sing", "Ask her to sing", "Teto, sing something."))
    ctx["buttons"] = "\n  ".join(
        f'<a href="{issue_url(key, prompt)}">'
        + picture(f"btn-{key}", lambda th, label=label, key=key: button(th, label, primary=key == "feed"), full_width=False)
        + "</a>" for key, label, prompt in buttons)

    # the last visitors, each linked to their profile
    guests = guest_list()
    ctx["guests"] = "" if not guests else "\n  <br>\n  " + "\n  ".join(
        f'<a href="https://github.com/{g["user"]}" title="{esc(guest_title(g, most))}">'
        + picture(f"guest-{slug(g['user'])}", lambda th, g=g, most=most: guest(th, g, most), full_width=False)
        + "</a>" for g, most in guests)

    ctx["activity_section"] = "" if not has_activity else (
        "<p>\n  " + picture("sep-activity", lambda th: separator(th, "ACTIVITY / " + DATA["through"], 20)) + "\n</p>\n\n"
        "<p>\n  " + picture("activity", activity) + "\n</p>\n\n")

    for old in OUT.glob("*.svg"):
        if old.name not in files:
            old.unlink()
    for name, content in files.items():
        (OUT / name).write_text(content, encoding="utf-8")

    tpl = (REPO / "teto" / "README.template.md").read_text(encoding="utf-8")
    readme = re.sub(r"\{\{(\w+)\}\}", lambda m: ctx[m.group(1)], tpl)
    (REPO / "README.md").write_text(readme, encoding="utf-8")
    print(f"built {len(files)} svgs, README.md ({len(readme)} bytes), mood {MOOD}")


if __name__ == "__main__":
    main()
