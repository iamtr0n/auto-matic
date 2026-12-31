"""Draws the moving pictures of the setup pages and the icon. Usage: python demo/setup_pictures.py"""

from pathlib import Path

HERE = Path(__file__).parent.parent / "custom_components/auto_matic"
INK, TEAL, ORANGE, SUN, PAPER, WHITE = "#26342f", "#2f6f6d", "#d8823f", "#e9b44c", "#ece6da", "#ffffff"
EASE = "cubic-bezier(.22,1,.36,1)"

# x, y: the middle of the robot, on the floor
ROBOT = f'''<g id="bot"><ellipse cx="0" cy="3" rx="62" ry="6" fill="{INK}" opacity=".14"/><circle cx="-30" cy="-8" r="11" fill="{INK}"/><circle cx="30" cy="-8" r="11" fill="{INK}"/>
<rect x="-56" y="-58" width="112" height="50" rx="22" fill="{WHITE}"/><rect x="-56" y="-26" width="112" height="18" rx="9" fill="#dcd8cd"/><rect x="-6" y="-49" width="54" height="19" rx="9.5" fill="{INK}"/><circle class="eye" cx="14" cy="-39.500" r="4.500" fill="#7fe0d2"/><circle class="eye" cx="32" cy="-39.500" r="4.500" fill="#7fe0d2"/></g>'''


def page(name: str, step: int, style: str, body: str) -> None:
    dots = "".join(f'<rect x="{366 + i * 26}" y="236" width="16" height="6" rx="3" fill="{TEAL if i < step else "#cfc8b9"}"/>' for i in range(4)) if step else ""
    now = f'<rect class="now" x="{366 + (step - 1) * 26}" y="236" width="16" height="6" rx="3" fill="{ORANGE}"/>' if 1 <= step <= 4 else ""
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 260"><style>
*{{transform-box:fill-box;transform-origin:center}}
.pop{{animation:pop .7s {EASE} both}}.in{{animation:in .9s {EASE} both}}.eye{{animation:blink 4.2s 2s infinite}}.now{{animation:grow .6s .2s {EASE} both;transform-origin:left}}
@keyframes pop{{from{{opacity:0;transform:translateY(18px) scale(.86)}}}}
@keyframes in{{from{{transform:translateX(-330px)}}}}
@keyframes blink{{0%,93%,100%{{transform:scaleY(1)}}96%{{transform:scaleY(.1)}}}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
{style}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style><rect width="800" height="260" rx="24" fill="{PAPER}"/><rect x="60" y="206" width="680" height="4" rx="2" fill="#d3cbbb"/>{body}{dots}{now}</svg>'''
    out = HERE / "www/setup" / f"{name}.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(line.strip() for line in svg.splitlines()) + "\n")


COUCH = f'<g class="pop" style="animation-delay:.25s"><rect x="560" y="118" width="150" height="62" rx="18" fill="{ORANGE}"/><rect x="544" y="142" width="34" height="54" rx="14" fill="#c4722f"/><rect x="692" y="142" width="34" height="54" rx="14" fill="#c4722f"/><rect x="570" y="156" width="130" height="38" rx="10" fill="#e59657"/><rect x="560" y="194" width="8" height="12" fill="{INK}"/><rect x="702" y="194" width="8" height="12" fill="{INK}"/></g>'
PLANT = f'<g class="pop" style="animation-delay:.4s"><path d="M120 164c-30-14-40-44-34-70 24 10 36 34 34 70zM122 164c-6-34 4-64 24-84 14 30 6 62-24 84zM124 166c10-26 30-40 54-40-4 26-24 42-54 40z" fill="{TEAL}"/><path d="M98 164h50l-8 42h-34z" fill="{ORANGE}"/></g>'
LAMP = f'<g class="pop" style="animation-delay:.55s"><rect x="497" y="110" width="4" height="94" fill="{INK}"/><rect x="482" y="202" width="34" height="5" rx="2.500" fill="{INK}"/><path d="M482 74h34l12 40h-58z" fill="{SUN}"/></g>'
FLASH = f'<path class="beam" d="M360 164L548 92v110z" fill="{SUN}"/>'

page("robot", 1, ".beam{transform-origin:left;animation:beam 4s 1.1s infinite both}@keyframes beam{0%{opacity:0;transform:scaleX(.2)}12%{opacity:.5;transform:none}30%,100%{opacity:0;transform:none}}",
     f'{PLANT}{LAMP}{COUCH}{FLASH}<g class="in"><g transform="translate(310 204)">{ROBOT}</g></g>')

page("alarm", 2, ".door{transform-origin:left;animation:door 5s .7s infinite both}.wave{animation:wave 2.5s .9s infinite both}.w2{animation-delay:1.3s}.go{animation:go 5s .7s infinite both}"
     "@keyframes door{0%,8%,92%,100%{transform:none}22%,78%{transform:scaleX(.34)}}@keyframes wave{0%{opacity:0;transform:scale(.3)}30%{opacity:.8}100%{opacity:0;transform:scale(1.25)}}@keyframes go{0%,24%,92%,100%{transform:none}46%,76%{transform:translateX(210px)}}",
     f'<g class="pop" style="animation-delay:.15s"><rect x="592" y="50" width="104" height="156" rx="6" fill="#fffaf0"/><rect x="602" y="60" width="84" height="146" fill="#9fc6d6"/><path d="M602 206v-34c26-18 58-16 84 2v32z" fill="#6f9f5b"/><g class="door"><rect x="602" y="60" width="84" height="146" fill="{TEAL}"/><circle cx="674" cy="136" r="5" fill="{SUN}"/></g></g>'
     f'<g class="pop" style="animation-delay:.35s"><circle class="wave" cx="400" cy="72" r="44" fill="none" stroke="{ORANGE}" stroke-width="4"/><circle class="wave w2" cx="400" cy="72" r="44" fill="none" stroke="{ORANGE}" stroke-width="4"/><path d="M400 44c-15 0-23 11-23 25v13l-7 9h60l-7-9V69c0-14-8-25-23-25z" fill="{ORANGE}"/><circle cx="400" cy="97" r="6" fill="{ORANGE}"/></g>'
     f'<g class="pop"><rect x="92" y="150" width="28" height="56" rx="8" fill="{INK}"/><rect x="92" y="198" width="120" height="8" rx="4" fill="{INK}"/></g><g class="go"><g transform="translate(186 200)">{ROBOT}</g></g>')

NIGHT = "#22324a"
page("checks", 3, ".moon{animation:pop .8s .3s cubic-bezier(.22,1,.36,1) both}.star{animation:star 3s infinite both}.go{animation:go 7s .8s infinite both}.beam{transform-box:view-box;transform-origin:286px 160px;animation:beam 7s .8s infinite both}"
     "@keyframes star{50%{opacity:.25}}@keyframes go{0%,6%,94%,100%{transform:none}40%,60%{transform:translateX(230px)}}@keyframes beam{0%,6%,94%,100%{opacity:.35;transform:none}40%,60%{opacity:.6;transform:translateX(230px)}}",
     f'<rect width="800" height="206" rx="24" fill="{NIGHT}"/><rect y="182" width="800" height="24" fill="{NIGHT}"/><path class="moon" d="M560 40a34 34 0 1 0 26 56 28 28 0 0 1-26-56z" fill="{SUN}"/>'
     + "".join(f'<circle class="star" style="animation-delay:{i * 0.4}s" cx="{x}" cy="{y}" r="3" fill="{WHITE}"/>' for i, (x, y) in enumerate(((90, 48), (210, 30), (330, 62), (450, 34), (740, 58))))
     + f'<g class="pop"><rect x="632" y="104" width="70" height="102" rx="5" fill="{TEAL}"/><circle cx="690" cy="158" r="4" fill="{SUN}"/></g><path class="beam" d="M286 160L392 116v88z" fill="{SUN}"/><g class="go"><g transform="translate(240 204)">{ROBOT}</g></g>')

page("alerts", 4, ".snap{animation:snap 4.5s .7s infinite both}.note{animation:note 4.5s .7s infinite both}"
     "@keyframes snap{0%,6%{opacity:0;transform:translate(0,0) scale(.3)}16%{opacity:1;transform:translate(40px,-44px)}40%{opacity:1;transform:translate(268px,-36px) scale(.8)}46%,100%{opacity:0;transform:translate(300px,-30px) scale(.4)}}@keyframes note{0%,42%{opacity:0;transform:translateY(-16px) scale(.92)}52%,94%{opacity:1;transform:none}100%{opacity:0;transform:none}}",
     f'<g class="in"><g transform="translate(200 204)">{ROBOT}</g></g><g class="snap"><rect x="230" y="102" width="84" height="66" rx="8" fill="{WHITE}"/><rect x="237" y="109" width="70" height="44" rx="4" fill="#9fc6d6"/><path d="M237 153v-12l22-16 18 14 12-8 18 14v8z" fill="{TEAL}"/></g>'
     f'<g class="pop" style="animation-delay:.2s"><rect x="530" y="34" width="112" height="190" rx="20" fill="{INK}"/><rect x="537" y="41" width="98" height="176" rx="14" fill="#f8f4ea"/><rect x="570" y="47" width="32" height="7" rx="3.500" fill="{INK}"/></g>'
     f'<g class="note"><rect x="543" y="66" width="86" height="104" rx="10" fill="{WHITE}"/><rect x="549" y="72" width="74" height="48" rx="6" fill="#9fc6d6"/><path d="M549 120v-12l22-16 20 14 12-8 20 14v8z" fill="{TEAL}"/><rect x="549" y="128" width="54" height="6" rx="3" fill="{INK}"/><rect x="549" y="139" width="68" height="5" rx="2.500" fill="#cfc8b9"/><rect x="549" y="152" width="34" height="11" rx="5.500" fill="{ORANGE}"/><rect x="588" y="152" width="34" height="11" rx="5.500" fill="#dcd8cd"/></g>')

page("place", 0, ".pin{animation:pop .7s .9s cubic-bezier(.22,1,.36,1) both}.look{transform-box:view-box;transform-origin:360px 164px;animation:look 5s 1.6s infinite both}"
     "@keyframes look{0%{opacity:0;transform:none}8%,38%{opacity:.5;transform:none}50%,84%{opacity:.5;transform:scaleX(-1)}94%,100%{opacity:0;transform:scaleX(-1)}}",
     f'{PLANT}{COUCH}<path class="look" d="M360 164L540 96v106z" fill="{SUN}"/><g class="in"><g transform="translate(340 204)">{ROBOT}</g></g>'
     f'<g class="pin"><path d="M340 128c-22-26-34-40-34-58a34 34 0 0 1 68 0c0 18-12 32-34 58z" fill="{TEAL}"/><circle cx="340" cy="70" r="13" fill="{WHITE}"/></g>')

BITS = "".join(f'<rect class="bit" style="--x:{x}px;--y:{y}px;animation-delay:{0.75 + i * 0.03:.2f}s" x="394" y="120" width="12" height="12" rx="{6 if i % 2 else 3}" fill="{(ORANGE, SUN, TEAL)[i % 3]}"/>'
               for i, (x, y) in enumerate(((-230, -60), (-180, -92), (-120, -70), (-70, -98), (70, -98), (120, -66), (180, -92), (230, -56), (-260, 10), (260, 14))))
page("ready", 5, ".tick{stroke-dasharray:90;animation:tick .6s .65s ease-out both}.bit{animation:bit 1.1s cubic-bezier(.16,1,.3,1) both;transform:translate(var(--x),var(--y))}.hop{animation:hop .7s .9s ease-in-out both}"
     "@keyframes tick{from{stroke-dashoffset:90}to{stroke-dashoffset:0}}@keyframes bit{from{opacity:0;transform:scale(.2)}}@keyframes hop{40%{transform:translateY(-16px)}}",
     f'{BITS}<g class="pop" style="animation-delay:.4s"><circle cx="400" cy="72" r="38" fill="{TEAL}"/><path class="tick" d="M382 73l13 13 24-27" fill="none" stroke="{WHITE}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></g><g class="in"><g class="hop"><g transform="translate(400 204)">{ROBOT}</g></g></g>')

icon = ROBOT.replace("<ellipse", '<ellipse display="none"')
(HERE.parent.parent / "docs/images/icon.svg").write_text(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><rect width="256" height="256" rx="58" fill="{TEAL}"/><path d="M146 122L238 66v112z" fill="{SUN}"/><g transform="translate(112 186) scale(1.5)">{icon}</g></svg>\n'
)
