"""The panel's themes: every colour and font in one place, with stable ids (the displayed name is in i18n)."""

from __future__ import annotations

DEFAULT = "dawn_glass"
_CLASSIC_SANS = ""       # empty: the system font stays


def _dark_scores() -> dict:
    return {"red": "#ff7b7b", "amber": "#e6c35c", "green": "#7fd99a"}


def _light_card(**over) -> dict:
    """Shared colours of the two white guided cards (the card, the glow and the score differ per theme)."""
    return {
        "font": '"Figtree", "Segoe UI"', "big_font": ("Figtree", "Segoe UI"),
        "big_px": 32, "big_weight": 600,
        "card_bg": "#ffffff", "card_border": "rgba(26, 31, 43, 36)",
        "text": "#1a1f2b", "soft": "#5b6476", "hint": "#6d7587",
        "selection": "#cfe0ff", "selection_text": "#1a1f2b",
        "input_bg": "#ffffff", "input_border": "#d9deea", "input_focus": "#1457d9",
        "btn_bg": "#ffffff", "btn_text": "#1a1f2b", "btn_border": "#d9deea",
        "btn_hover_bg": "#eef2fb", "btn_hover_border": "#1457d9",
        "primary_bg": "#12284d", "primary_text": "#ffffff", "primary_border": "#12284d",
        "tab_text": "#6d7587", "tab_on": "#1a1f2b", "tab_line": "#1457d9",
        "item_border": "#e6eaf2", "item_hover": "#eef2fb", "item_sel": "#dfe7f8", "sep": "#e6eaf2",
        "combo_bg": "transparent", "combo_border": "transparent", "combo_hover": "#d9deea",
        "popup_bg": "#ffffff", "popup_text": "#1a1f2b", "popup_border": "#d9deea",
        "tip_bg": "#12284d", "tip_border": "#12284d", "tip_text": "#ffffff",
        "tip_hint": "rgba(255, 255, 255, 190)", "tip_btn": "#ffffff",
        "tip_btn_border": "rgba(255, 255, 255, 120)",
        "hint_rich": "#6d7587", "tip_hint_rich": "#cdd6e8",
        "red": "#b3261e", "amber": "#8a6100", "green": "#0b6b3a",
        "ghost_text": (125, 131, 146, 255), "mark": (50, 120, 255), "mark_on": 70, "mark_off": 26,
        "glow": (120, 170, 255), "glow_min": 90, "glow_max": 235,
        "edge1": (120, 170, 255), "edge2": (20, 87, 217), "edge_min": 0.4,
        "body": (18, 40, 77), "body_hover": (20, 87, 217), "eye": (255, 255, 255),
        "halo": (120, 170, 255),
        "score_num": "#1457d9", "bar_track": (230, 234, 242, 255), "bar_fill": ("#1457d9", "#1457d9"),
        "sun_max": 0.0, "sunline": None,
        "diff_del": "#b3261e", "diff_ins_bg": "#d6f0dd", "diff_ins_fg": "#0b3d20",
        "toast_bg": "rgba(255,255,255,250)", "toast_border": "#d9deea",
        "toast_text": "#1a1f2b", "toast_btn_bg": "#eef2fb",
        "toast_btn_hover": "#dfe7f8", "toast_close": "#5b6476",
        **over,
    }


def _guided(**over) -> dict:
    """The guided card's layout and own colours. margins: (left, top, right, bottom)."""
    return {
        "margins": (16, 12, 14, 12), "inset_pad": (0, 0, 0, 0), "inset_bg": "transparent",
        "head_below": False, "speech": False, "guide_min": 58, "sun_y": 0, "sun_r": 0,
        "head_text": "#5b6476", "head_hover": "rgba(120, 130, 150, 40)",
        "score_label": "#1a1f2b", "score_num": "#1457d9", "score_busy": "#a9bfe8",
        "score_font": '"Figtree", "Segoe UI"', "score_px": 23, "score_weight": 600,
        "pill_bg": "#12284d", "pill_hover": "#1b3a6d", "pill_text": "#ffffff",
        "key_bg": "rgba(255, 255, 255, 50)", "key_text": "#ffffff",
        "ready_bg": "#034f46", "ready_hover": "#066357", "ready_text": "#ffffff",
        "ready_border": "#034f46", "ready_key_bg": "rgba(255, 255, 255, 50)",
        "ready_key_text": "#ffffff", "x_text": "#5b6476", "x_hover": "rgba(120, 130, 150, 40)",
        "chip_bg": "#eef2fb", "chip_hover": "#dfe7f8", "chip_text": "#1a1f2b",
        "chip_on": "#1457d9", "chip_on_text": "#ffffff", "speech_light": "#ffffff",
        "note_on_fill": "rgba(255, 255, 255, 190)",
        **over,
    }


# the old themes' button-row layout: no guided card
_TOOLBAR = {"guided": None}

# what is the same in Dawn frame and Talking ghost, both light and dark
_FRAME_CARD = dict(
    big_font=("EB Garamond", "Garamond", "Georgia"), big_px=40, big_weight=400,
    card_bg="qlineargradient(x1:0, y1:0, x2:1, y2:0.25, stop:0 #034f46, stop:0.7 #0a6b7e, "
            "stop:1 #2c6f9e)",
    card_border="rgba(255, 255, 235, 60)",
    glow=(255, 181, 107), glow_min=40, glow_max=190,
    edge1=(255, 181, 107), edge2=(240, 215, 255),
    body=(255, 255, 235), body_hover=(255, 255, 255), eye=(3, 79, 70), halo=(255, 181, 107),
    sun_max=0.75)
_FRAME_GUIDE = dict(
    margins=(8, 6, 8, 8), inset_pad=(14, 12, 14, 12), sun_y=30, sun_r=230,
    head_text="#ffffeb", head_hover="rgba(255, 255, 235, 40)",
    score_label="#ffffeb", score_num="#ffffeb", score_busy="rgba(255, 255, 235, 110)",
    score_font='"EB Garamond", Garamond, Georgia', score_px=34, score_weight=400)
_SPEECH_GUIDE = dict(
    margins=(14, 10, 14, 7), head_below=True, speech=True, guide_min=0,
    ready_bg="#f0d7ff", ready_hover="#e6c0ff", ready_text="#1a1a1a", ready_border="#1a1a1a",
    ready_key_bg="#ffffff", ready_key_text="#1a1a1a", x_text="#dfe5f2",
    x_hover="rgba(255, 255, 255, 40)")

# Dark mode: instead of the light card's colours (layout and behaviour are the same)
_DARK_CARD = dict(
    card_bg="#171c28", card_border="rgba(255, 255, 255, 34)",
    text="#e9edf5", soft="#a9b2c4", hint="#8d96a9",
    selection="#2c4a82", selection_text="#ffffff",
    input_bg="#10141d", input_border="#343d51", input_focus="#78aaff",
    btn_bg="#1d2330", btn_text="#e9edf5", btn_border="#3a4358",
    btn_hover_bg="#262d3d", btn_hover_border="#78aaff",
    primary_bg="#2b4f94", primary_text="#ffffff", primary_border="#2b4f94",
    tab_text="#8d96a9", tab_on="#e9edf5", tab_line="#78aaff",
    item_border="#2a3142", item_hover="#232a3a", item_sel="#2c3a58", sep="#2a3142",
    combo_hover="#3a4358", popup_bg="#1d2330", popup_text="#e9edf5", popup_border="#3a4358",
    hint_rich="#8d96a9",
    red="#ff8d86", amber="#e6c35c", green="#7fd99a",
    ghost_text=(128, 137, 156, 255), mark=(120, 170, 255), mark_on=95, mark_off=40,
    glow=(120, 170, 255), glow_min=70, glow_max=220,
    body=(232, 236, 245), body_hover=(255, 255, 255), eye=(23, 28, 40),
    score_num="#8fb8ff", bar_track=(255, 255, 255, 26), bar_fill=("#78aaff", "#78aaff"),
    diff_del="#ff8d86", diff_ins_bg="#234a33", diff_ins_fg="#dcf3e2",
    toast_bg="rgba(29,35,48,250)", toast_border="#3a4358",
    toast_text="#e9edf5", toast_btn_bg="#262d3d",
    toast_btn_hover="#303950", toast_close="#a9b2c4")
_DARK_GUIDE = dict(
    head_text="#a9b2c4", head_hover="rgba(255, 255, 255, 24)",
    score_label="#e9edf5", score_num="#8fb8ff", score_busy="#4f6388",
    pill_bg="#2b4f94", pill_hover="#355ead", ready_bg="#0f7a6a", ready_hover="#129080",
    ready_border="#0f7a6a", x_text="#a9b2c4", x_hover="rgba(255, 255, 255, 24)",
    chip_bg="#303950", chip_hover="#3a4560", chip_text="#e9edf5",
    chip_on="#78aaff", chip_on_text="#0e1420", speech_light="#1f2532")

THEMES: dict[str, dict] = {
    # Guided card, A: the web page's white card, the blue glow grows with the score
    "clean_card": _light_card(guided=_guided()),
    # Guided card, B: white sheet in a dawn frame, with a big score and a rising sun
    "dawn_frame": _light_card(
        **_FRAME_CARD, score_num="#034f46", bar_fill=("#034f46", "#2c6f9e"),
        guided=_guided(**_FRAME_GUIDE, inset_bg="#ffffff"),
    ),
    # Guided card, C: the smallest card, the ghost tells the next step in a bubble
    "talking_ghost": _light_card(
        glow_min=0, glow_max=200, guided=_guided(**_SPEECH_GUIDE),
    ),
    # Nothing on the input box: the ghost, its menu and a small card above it (see DISCREET)
    "ghost_only": _light_card(**_TOOLBAR, glow_min=50, glow_max=90),
    # "Ghost only" plus an invisible text box over the app's own, in the app's colour (see DISCREET)
    "chameleon": _light_card(**_TOOLBAR, glow_min=50, glow_max=90),
    # The earlier look: blue-purple glass, the score's colour follows its value
    "classic": {
        **_TOOLBAR,
        "font": _CLASSIC_SANS, "big_font": ("Segoe UI",), "big_px": 30, "big_weight": 600,
        "card_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(30, 40, 72, 232), "
                   "stop:1 rgba(22, 24, 48, 238))",
        "card_border": "rgba(120, 165, 255, 150)",
        "text": "#eef2ff", "soft": "#aeb8d6", "hint": "#7f8bb0",
        "selection": "#4f8cff", "selection_text": "#ffffff",
        "input_bg": "rgba(10, 14, 30, 140)", "input_border": "rgba(120, 165, 255, 70)",
        "input_focus": "rgba(120, 165, 255, 180)",
        "btn_bg": "rgba(120, 150, 255, 28)", "btn_text": "#e3e9ff",
        "btn_border": "rgba(120, 165, 255, 80)", "btn_hover_bg": "rgba(120, 150, 255, 50)",
        "btn_hover_border": "rgba(140, 180, 255, 220)",
        "primary_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f8cff, stop:1 #8a7dff)",
        "primary_text": "white", "primary_border": "transparent",
        "tab_text": "#8792b5", "tab_on": "#eef2ff", "tab_line": "#6f9bff",
        "item_border": "rgba(120, 165, 255, 35)", "item_hover": "rgba(120, 150, 255, 30)",
        "item_sel": "rgba(120, 150, 255, 60)", "sep": "rgba(120, 165, 255, 45)",
        "combo_bg": "rgba(120, 150, 255, 22)", "combo_border": "rgba(120, 165, 255, 70)",
        "combo_hover": "rgba(140, 180, 255, 200)",
        "popup_bg": "#1c2140", "popup_text": "#e3e9ff", "popup_border": "rgba(120, 165, 255, 120)",
        "tip_bg": "rgba(26, 34, 68, 248)", "tip_border": "rgba(120, 165, 255, 170)",
        "tip_text": "#eef2ff", "tip_hint": "#8f9ac0", "tip_btn": "#e3e9ff",
        "tip_btn_border": "rgba(120, 165, 255, 80)",
        "hint_rich": "#7f8bb0", "tip_hint_rich": "#8f9ac0",
        **_dark_scores(),
        "ghost_text": (150, 165, 210, 140), "mark": (79, 140, 255), "mark_on": 120, "mark_off": 45,
        "glow": (77, 163, 255), "glow_min": 120, "glow_max": 120,
        "edge1": (77, 163, 255), "edge2": (138, 125, 255), "edge_min": 1.0,
        "body": (232, 235, 245), "body_hover": (246, 247, 252), "eye": (28, 30, 48),
        "halo": (110, 150, 255),
        "score_num": None, "bar_track": (120, 165, 255, 40), "bar_fill": None,
        "sun_max": 0.0, "sunline": None,
        "diff_del": "#c97a6b", "diff_ins_bg": "#3b5a3b", "diff_ins_fg": "#e8f3e8",
        "toast_bg": "rgba(24,30,52,235)", "toast_border": "rgba(110,160,255,140)",
        "toast_text": "#e9eefc", "toast_btn_bg": "rgba(77,140,255,60)",
        "toast_btn_hover": "rgba(77,140,255,110)", "toast_close": "#9aa7c7",
    },
    # A: the web page's opening image, light rising with the score in the panel
    "dawn_glass": {
        **_TOOLBAR,
        "font": '"Figtree", "Segoe UI"', "big_font": ("EB Garamond", "Garamond", "Georgia"),
        "big_px": 46, "big_weight": 400,
        "card_bg": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(3, 79, 70, 248), "
                   "stop:0.62 rgba(10, 95, 110, 248), stop:1 rgba(42, 95, 158, 248))",
        "card_border": "rgba(255, 255, 235, 80)",
        "text": "#ffffeb", "soft": "rgba(255, 255, 235, 215)", "hint": "rgba(255, 255, 235, 165)",
        "selection": "#2a7f8e", "selection_text": "#ffffeb",
        "input_bg": "rgba(0, 30, 30, 110)", "input_border": "rgba(255, 255, 235, 70)",
        "input_focus": "rgba(255, 181, 107, 200)",
        "btn_bg": "rgba(255, 255, 235, 22)", "btn_text": "#ffffeb",
        "btn_border": "rgba(255, 255, 235, 85)", "btn_hover_bg": "rgba(255, 255, 235, 45)",
        "btn_hover_border": "rgba(255, 255, 235, 200)",
        "primary_bg": "#f0d7ff", "primary_text": "#1a1a1a", "primary_border": "#1a1a1a",
        "tab_text": "rgba(255, 255, 235, 165)", "tab_on": "#ffffeb", "tab_line": "#ffb56b",
        "item_border": "rgba(255, 255, 235, 40)", "item_hover": "rgba(255, 255, 235, 22)",
        "item_sel": "rgba(255, 255, 235, 45)", "sep": "rgba(255, 255, 235, 50)",
        "combo_bg": "rgba(255, 255, 235, 18)", "combo_border": "rgba(255, 255, 235, 70)",
        "combo_hover": "rgba(255, 255, 235, 200)",
        "popup_bg": "#034f46", "popup_text": "#ffffeb", "popup_border": "rgba(255, 255, 235, 120)",
        "tip_bg": "rgba(255, 255, 235, 250)", "tip_border": "#1a1a1a",
        "tip_text": "#1a1a1a", "tip_hint": "#5f5f58", "tip_btn": "#1a1a1a",
        "tip_btn_border": "#8d8d80",
        "hint_rich": "#cfdcc9", "tip_hint_rich": "#5f5f58",
        "red": "#ffb3a6", "amber": "#ffd27d", "green": "#b8f2c6",
        "ghost_text": (255, 255, 235, 130), "mark": (255, 181, 107), "mark_on": 125, "mark_off": 45,
        "glow": (255, 181, 107), "glow_min": 60, "glow_max": 190,
        "edge1": (255, 181, 107), "edge2": (240, 215, 255), "edge_min": 0.4,
        "body": (255, 255, 235), "body_hover": (255, 255, 255), "eye": (28, 30, 48),
        "halo": (255, 181, 107),
        "score_num": "#ffffeb", "bar_track": (255, 255, 235, 45), "bar_fill": ("#ffb56b", "#ffb56b"),
        "sun_max": 0.85, "sunline": None,
        "diff_del": "#ffb3a6", "diff_ins_bg": "#1f6a5a", "diff_ins_fg": "#e9fbef",
        "toast_bg": "rgba(3,79,70,245)", "toast_border": "rgba(255,255,235,110)",
        "toast_text": "#ffffeb", "toast_btn_bg": "rgba(255,255,235,28)",
        "toast_btn_hover": "rgba(255,255,235,60)", "toast_close": "rgba(255,255,235,170)",
    },
    # B: the web page's light sections, butter-coloured paper
    "butter_paper": {
        **_TOOLBAR,
        "font": '"Figtree", "Segoe UI"', "big_font": ("EB Garamond", "Garamond", "Georgia"),
        "big_px": 46, "big_weight": 400,
        "card_bg": "rgba(255, 255, 235, 252)", "card_border": "#1a1a1a",
        "text": "#1a1a1a", "soft": "#4f4f48", "hint": "#77776f",
        "selection": "#f0d7ff", "selection_text": "#1a1a1a",
        "input_bg": "#ffffff", "input_border": "#e4e4d0", "input_focus": "#034f46",
        "btn_bg": "rgba(255, 255, 255, 0)", "btn_text": "#1a1a1a",
        "btn_border": "#cfcfb8", "btn_hover_bg": "#f7e9ff", "btn_hover_border": "#1a1a1a",
        "primary_bg": "#f0d7ff", "primary_text": "#1a1a1a", "primary_border": "#1a1a1a",
        "tab_text": "#77776f", "tab_on": "#1a1a1a", "tab_line": "#034f46",
        "item_border": "#e4e4d0", "item_hover": "#f7e9ff", "item_sel": "#f0d7ff", "sep": "#e4e4d0",
        "combo_bg": "rgba(255, 255, 255, 0)", "combo_border": "#cfcfb8", "combo_hover": "#1a1a1a",
        "popup_bg": "#ffffeb", "popup_text": "#1a1a1a", "popup_border": "#1a1a1a",
        "tip_bg": "rgba(3, 79, 70, 250)", "tip_border": "#034f46",
        "tip_text": "#ffffeb", "tip_hint": "rgba(255, 255, 235, 190)", "tip_btn": "#ffffeb",
        "tip_btn_border": "rgba(255, 255, 235, 120)",
        "hint_rich": "#77776f", "tip_hint_rich": "#d7e2c8",
        "red": "#b3261e", "amber": "#8a6100", "green": "#0b6b3a",
        "ghost_text": (90, 90, 82, 150), "mark": (190, 130, 240), "mark_on": 150, "mark_off": 60,
        "glow": (255, 169, 70), "glow_min": 45, "glow_max": 170,
        "edge1": (3, 79, 70), "edge2": (255, 169, 70), "edge_min": 0.4,
        "body": (3, 79, 70), "body_hover": (10, 107, 126), "eye": (255, 255, 235),
        "halo": (255, 169, 70),
        "score_num": "#034f46", "bar_track": (228, 228, 208, 255), "bar_fill": ("#034f46", "#034f46"),
        "sun_max": 0.0, "sunline": ("#034f46", "#6b8fe8", "#ffb56b"),
        "diff_del": "#b3261e", "diff_ins_bg": "#d6f0dd", "diff_ins_fg": "#0b3d20",
        "toast_bg": "rgba(255,255,235,250)", "toast_border": "#1a1a1a",
        "toast_text": "#1a1a1a", "toast_btn_bg": "#f0d7ff",
        "toast_btn_hover": "#e6c0ff", "toast_close": "#5f5f58",
    },
    # C: the dark blue panel stays, the accent and the motion are dawn-like
    "dawn_accent": {
        **_TOOLBAR,
        "font": '"Figtree", "Segoe UI"', "big_font": ("Figtree", "Segoe UI"),
        "big_px": 32, "big_weight": 600,
        "card_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(28, 38, 64, 240), "
                   "stop:1 rgba(22, 26, 48, 245))",
        "card_border": "rgba(255, 255, 235, 56)",
        "text": "#eef2ff", "soft": "#aeb8d6", "hint": "#7f8bb0",
        "selection": "#6b8fe8", "selection_text": "#ffffff",
        "input_bg": "rgba(10, 14, 30, 140)", "input_border": "rgba(255, 255, 255, 46)",
        "input_focus": "rgba(255, 181, 107, 190)",
        "btn_bg": "rgba(255, 255, 255, 14)", "btn_text": "#e3e9ff",
        "btn_border": "rgba(255, 255, 255, 46)", "btn_hover_bg": "rgba(255, 255, 255, 30)",
        "btn_hover_border": "rgba(255, 181, 107, 210)",
        "primary_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6b8fe8, stop:1 #ffb56b)",
        "primary_text": "#16182a", "primary_border": "transparent",
        "tab_text": "#8792b5", "tab_on": "#eef2ff", "tab_line": "#ffb56b",
        "item_border": "rgba(255, 255, 255, 30)", "item_hover": "rgba(255, 255, 255, 16)",
        "item_sel": "rgba(107, 143, 232, 70)", "sep": "rgba(255, 255, 255, 36)",
        "combo_bg": "rgba(255, 255, 255, 12)", "combo_border": "rgba(255, 255, 255, 46)",
        "combo_hover": "rgba(255, 181, 107, 200)",
        "popup_bg": "#1c2640", "popup_text": "#e3e9ff", "popup_border": "rgba(255, 181, 107, 130)",
        "tip_bg": "rgba(26, 34, 68, 248)", "tip_border": "rgba(255, 181, 107, 170)",
        "tip_text": "#eef2ff", "tip_hint": "#8f9ac0", "tip_btn": "#e3e9ff",
        "tip_btn_border": "rgba(255, 255, 255, 60)",
        "hint_rich": "#7f8bb0", "tip_hint_rich": "#8f9ac0",
        **_dark_scores(),
        "ghost_text": (150, 165, 210, 140), "mark": (107, 143, 232), "mark_on": 130, "mark_off": 50,
        "glow": (255, 181, 107), "glow_min": 45, "glow_max": 150,
        "edge1": (107, 143, 232), "edge2": (255, 181, 107), "edge_min": 0.4,
        "body": (232, 235, 245), "body_hover": (246, 247, 252), "eye": (28, 30, 48),
        "halo": (255, 181, 107),
        "score_num": "#ffb56b", "bar_track": (255, 255, 255, 26), "bar_fill": ("#6b8fe8", "#ffb56b"),
        "sun_max": 0.4, "sunline": ("#034f46", "#6b8fe8", "#ffb56b"),
        "diff_del": "#c97a6b", "diff_ins_bg": "#3b5a3b", "diff_ins_fg": "#e8f3e8",
        "toast_bg": "rgba(28,38,64,240)", "toast_border": "rgba(255,181,107,130)",
        "toast_text": "#eef2ff", "toast_btn_bg": "rgba(255,255,255,18)",
        "toast_btn_hover": "rgba(255,255,255,36)", "toast_close": "#9aa7c7",
    },
}

# in dark mode these replace the light themes; the other themes are dark already and stay
DARK: dict[str, dict] = {
    "clean_card": _light_card(**_DARK_CARD, guided=_guided(**_DARK_GUIDE)),
    "dawn_frame": _light_card(**{
        **_DARK_CARD, **_FRAME_CARD,
        "card_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:0.25, stop:0 #023a34, stop:0.7 #074e5c, "
                   "stop:1 #1f5273)",
        "score_num": "#ffd9ae", "bar_fill": ("#ffb56b", "#ffb56b"), "sun_max": 0.6},
        guided=_guided(**{**_DARK_GUIDE, **_FRAME_GUIDE, "inset_bg": "#171c28"})),
    "talking_ghost": _light_card(**_DARK_CARD, guided=_guided(**{
        **_DARK_GUIDE, **_SPEECH_GUIDE, "x_text": "#dfe5f2"})),
    "ghost_only": _light_card(**{**_DARK_CARD, **_TOOLBAR, "glow_min": 40, "glow_max": 80}),
    "chameleon": _light_card(**{**_DARK_CARD, **_TOOLBAR, "glow_min": 40, "glow_max": 80}),
    "butter_paper": {
        **THEMES["butter_paper"],
        "card_bg": "rgba(32, 31, 24, 250)", "card_border": "rgba(255, 255, 235, 60)",
        "text": "#f4f2df", "soft": "#c6c4ad", "hint": "#9c9a85",
        "selection": "#6b4f86", "selection_text": "#ffffff",
        "input_bg": "#191812", "input_border": "#45443a", "input_focus": "#ffb56b",
        "btn_text": "#f4f2df", "btn_border": "#5a5949", "btn_hover_bg": "#3a3346",
        "btn_hover_border": "#f0d7ff",
        "tab_text": "#9c9a85", "tab_on": "#f4f2df", "tab_line": "#ffb56b",
        "item_border": "#3a392f", "item_hover": "#3a3346", "item_sel": "#4b3f5c", "sep": "#3a392f",
        "combo_border": "#5a5949", "combo_hover": "#f0d7ff",
        "popup_bg": "#26251d", "popup_text": "#f4f2df", "popup_border": "#5a5949",
        "hint_rich": "#9c9a85",
        "red": "#ff8d86", "amber": "#e6c35c", "green": "#7fd99a",
        "ghost_text": (160, 158, 138, 200), "mark": (190, 130, 240), "mark_on": 120, "mark_off": 50,
        "body": (255, 255, 235), "body_hover": (255, 255, 255), "eye": (32, 31, 24),
        "score_num": "#ffd9ae", "bar_track": (255, 255, 235, 40), "bar_fill": ("#ffb56b", "#ffb56b"),
        "diff_del": "#ff8d86", "diff_ins_bg": "#234a33", "diff_ins_fg": "#dcf3e2",
        "toast_bg": "rgba(38,37,29,250)", "toast_border": "#5a5949", "toast_text": "#f4f2df",
        "toast_btn_bg": "#3a3346", "toast_btn_hover": "#4b3f5c", "toast_close": "#c6c4ad",
    },
}

# they appear in this order in the settings
ORDER = ("clean_card", "dawn_frame", "talking_ghost",
         "dawn_glass", "butter_paper", "dawn_accent", "classic", "chameleon", "ghost_only")

# appearances that show no panel on the input box. "ghost": the user types into the app's own field;
# "cover": into our text box, which lies on the app's and looks like it
DISCREET = {"ghost_only": "ghost", "chameleon": "cover"}

_current = DEFAULT
_dark = False
_tone: bool | None = None       # "cover" only: whether the chat app is dark (None: not known yet)


def resolve(theme_id: object) -> str:
    """A valid theme id: the default instead of an unknown or broken value."""
    return theme_id if isinstance(theme_id, str) and theme_id in THEMES else DEFAULT


def set_current(theme_id: object) -> str:
    global _current
    _current = resolve(theme_id)
    return _current


def current_id() -> str:
    return _current


def discreet() -> str:
    """How the current appearance hides the panel ("" = it does not)."""
    return DISCREET.get(_current, "")


def set_dark(on: object) -> None:
    global _dark
    _dark = bool(on)


def is_dark() -> bool:
    return _dark


def set_tone(dark: bool | None) -> bool:
    """"Chameleon" follows the chat app's brightness, not the dark mode setting. True if it changed."""
    global _tone
    changed, _tone = dark != _tone, dark
    return changed


def current() -> dict:
    dark = _tone if _tone is not None and discreet() == "cover" else _dark
    return DARK.get(_current, THEMES[_current]) if dark else THEMES[_current]


def level_of(score: float | None) -> float:
    """Glow strength (0–1) from the score: dark below 30, full from 87, as on the web page."""
    if score is None:
        return 0.0
    return max(0.0, min(1.0, (score - 30) / 57))


def _guided_sheet(th: dict) -> str:
    g = th["guided"]
    if not g:
        return ""
    return f"""
QFrame#inset {{ background: {g['inset_bg']}; border-radius: 11px; }}
QLabel#scoreLabel {{ color: {g['score_label']}; font-size: 13px; font-weight: 600; }}
QLabel#scoreNum {{ color: {g['score_num']}; font-family: {g['score_font']};
    font-size: {g['score_px']}px; font-weight: {g['score_weight']}; }}
QLabel#scoreNum[busy="true"] {{ color: {g['score_busy']}; }}
QFrame#score {{ border-radius: 6px; }}
QFrame#score:hover {{ background: {g['head_hover']}; }}
QComboBox#modeChip {{ background: transparent; color: {g['head_text']}; border: none;
    border-radius: 6px; padding: 1px 4px; font-size: 13px; }}
QComboBox#modeChip:hover {{ background: {g['head_hover']}; }}
QComboBox#modeChip::drop-down {{ border: none; width: 0; }}
QLabel#headHint {{ color: {g['head_text']}; font-size: 11px; }}
QPushButton#more {{ background: transparent; border: none; border-radius: 7px; padding: 1px 7px;
    color: {g['head_text']}; font-size: 15px; font-weight: 600; }}
QPushButton#more:hover {{ background: {g['head_hover']}; }}
QFrame#pill {{ background: {g['pill_bg']}; border: 1px solid {g['pill_bg']}; border-radius: 9px; }}
QFrame#pill:hover {{ background: {g['pill_hover']}; border-color: {g['pill_hover']}; }}
QFrame#pill[ready="true"] {{ background: {g['ready_bg']}; border-color: {g['ready_border']}; }}
QFrame#pill[ready="true"]:hover {{ background: {g['ready_hover']}; }}
QLabel#pillText {{ color: {g['pill_text']}; font-size: 13px; }}
QLabel#pillText[ready="true"] {{ color: {g['ready_text']}; }}
QLabel#key {{ background: {g['key_bg']}; color: {g['key_text']}; border-radius: 4px;
    padding: 1px 6px; font-size: 11px; }}
QLabel#key[ready="true"] {{ background: {g['ready_key_bg']}; color: {g['ready_key_text']}; }}
QPushButton#pillX {{ background: transparent; border: none; border-radius: 8px;
    color: {g['x_text']}; padding: 5px 8px; }}
QPushButton#pillX:hover {{ background: {g['x_hover']}; }}
QPushButton#questionX {{ background: transparent; border: none; border-radius: 8px;
    color: {th['soft']}; padding: 3px 7px; }}
QPushButton#questionX:hover {{ background: {g['head_hover']}; }}
QLabel#hint[onFill="true"] {{ color: {g['note_on_fill']}; }}
QScrollBar:horizontal, QScrollBar:vertical {{ background: transparent; border: none;
    width: 8px; height: 8px; }}
QScrollBar::handle {{ background: {th['btn_border']}; border-radius: 4px; min-height: 20px;
    min-width: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent; border: none; width: 0; height: 0; }}
QPushButton#chip {{ background: {g['chip_bg']}; color: {g['chip_text']}; border: none;
    border-radius: 10px; padding: 5px 12px; font-size: 13px; }}
QPushButton#chip:hover {{ background: {g['chip_hover']}; }}
QPushButton#chip:checked {{ background: {g['chip_on']}; color: {g['chip_on_text']}; }}
QPushButton#chipDone {{ background: {g['pill_bg']}; color: {g['pill_text']}; border: none;
    border-radius: 10px; padding: 5px 12px; font-size: 13px; }}
QPushButton#chipDone:disabled {{ background: {g['chip_bg']}; color: {th['hint']}; }}
""" + menu_sheet(th)


def menu_sheet(th: dict) -> str:
    return f"""
QMenu {{ background: {th['popup_bg']}; color: {th['popup_text']};
    border: 1px solid {th['popup_border']}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 5px 22px 5px 12px; border-radius: 5px; font-size: 13px; }}
QMenu::item:selected {{ background: {th['item_hover']}; }}
QMenu::item:disabled {{ color: {th['hint']}; }}
QMenu::separator {{ background: {th['sep']}; height: 1px; margin: 4px 8px; }}
"""


def dialog_sheet(th: dict) -> str:
    """The settings window in dark mode (in light mode the system look stays)."""
    return menu_sheet(th) + f"""
QDialog {{ background: {th['popup_bg']}; }}
QLabel {{ color: {th['popup_text']}; }}
QLineEdit {{ background: {th['input_bg']}; color: {th['popup_text']};
    border: 1px solid {th['popup_border']}; border-radius: 6px; padding: 3px 7px; }}
QLineEdit:focus {{ border-color: {th['input_focus']}; }}
QComboBox {{ background: {th['input_bg']}; color: {th['popup_text']};
    border: 1px solid {th['popup_border']}; border-radius: 6px; padding: 3px 7px; }}
QComboBox QAbstractItemView {{ background: {th['popup_bg']}; color: {th['popup_text']};
    selection-background-color: {th['selection']}; selection-color: {th['selection_text']};
    border: 1px solid {th['popup_border']}; }}
QPushButton {{ background: {th['input_bg']}; color: {th['popup_text']};
    border: 1px solid {th['popup_border']}; border-radius: 6px; padding: 5px 12px; }}
QPushButton:hover {{ border-color: {th['input_focus']}; }}
QToolTip {{ background: {th['popup_bg']}; color: {th['popup_text']};
    border: 1px solid {th['popup_border']}; }}
QListWidget#settingsNav {{ background: {th['input_bg']}; color: {th['popup_text']};
    border: none; border-radius: 8px; padding: 4px; outline: none; }}
QListWidget#settingsNav::item {{ padding: 7px 10px; border-radius: 6px; }}
QListWidget#settingsNav::item:selected {{ background: {th['selection']};
    color: {th['selection_text']}; }}
QScrollArea, QScrollArea > QWidget > QWidget#settingsPage {{ background: {th['popup_bg']}; border: none; }}
QToolButton {{ background: transparent; color: {th['popup_text']}; border: none; padding: 4px 0; }}
QToolButton:hover {{ color: {th['input_focus']}; }}
QScrollBar:vertical {{ background: {th['popup_bg']}; width: 10px; margin: 0; border: none; }}
QScrollBar::handle:vertical {{ background: {th['popup_border']}; border-radius: 5px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {th['input_focus']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
"""


def settings_nav_sheet(th: dict) -> str:
    """The settings sidebar in light mode: the dialog keeps the system look, the list gets the same
    spacing as in dark mode."""
    return f"""
QListWidget#settingsNav {{ border: 1px solid {th['popup_border']}; border-radius: 8px; padding: 4px;
    outline: none; }}
QListWidget#settingsNav::item {{ padding: 7px 10px; border-radius: 6px; }}
QListWidget#settingsNav::item:selected {{ background: {th['selection']}; color: {th['selection_text']}; }}
"""


def style_sheet(th: dict) -> str:
    font = f"QWidget {{ font-family: {th['font']}; }}\n" if th["font"] else ""
    tips = (f"QToolTip {{ background: {th['popup_bg']}; color: {th['popup_text']};"
            f" border: 1px solid {th['popup_border']}; }}\n" + menu_sheet(th)) if _dark else ""
    return font + tips + _guided_sheet(th) + f"""
#card {{ background: {th['card_bg']};
        border: 1px solid {th['card_border']}; border-radius: 16px; }}
QPlainTextEdit, QTextBrowser {{ background: transparent; border: none; color: {th['text']};
    font-size: 14px; selection-background-color: {th['selection']};
    selection-color: {th['selection_text']}; }}
QLabel {{ color: {th['soft']}; font-size: 12px; }}
QLabel#hint {{ color: {th['hint']}; font-size: 11px; }}
QLabel#toolRec {{ color: {th['hint']}; font-size: 11px; }}
QLabel#toolRec[active="true"] {{ color: {th['text']}; font-weight: 600; }}
QLabel#q {{ color: {th['text']}; font-size: 13px; }}
QLineEdit {{ background: {th['input_bg']}; border: 1px solid {th['input_border']};
    border-radius: 8px; color: {th['text']}; padding: 3px 8px; }}
QLineEdit:focus {{ border-color: {th['input_focus']}; }}
QPushButton {{ background: {th['btn_bg']}; color: {th['btn_text']};
    border: 1px solid {th['btn_border']}; border-radius: 12px; padding: 3px 11px;
    font-size: 12px; }}
QPushButton:hover {{ border-color: {th['btn_hover_border']}; background: {th['btn_hover_bg']}; }}
QPushButton:checked {{ background: {th['primary_bg']}; border-color: {th['primary_border']};
    color: {th['primary_text']}; }}
QPushButton#primary {{ background: {th['primary_bg']}; border-color: {th['primary_border']};
    color: {th['primary_text']}; }}
QPushButton#tab {{ background: transparent; border: none; border-radius: 0;
    color: {th['tab_text']}; padding: 2px 4px; font-size: 12px; }}
QPushButton#tab:checked {{ color: {th['tab_on']}; border-bottom: 2px solid {th['tab_line']}; }}
QListWidget {{ background: transparent; border: none; color: {th['text']}; font-size: 13px; }}
QListWidget::item {{ padding: 6px 4px; border-bottom: 1px solid {th['item_border']}; }}
QListWidget::item:hover {{ background: {th['item_hover']}; }}
QListWidget::item:selected {{ background: {th['item_sel']}; }}
QFrame#sep {{ background: {th['sep']}; max-height: 1px; }}
QComboBox {{ background: {th['combo_bg']}; color: {th['btn_text']}; font-size: 12px;
    border: 1px solid {th['combo_border']}; border-radius: 10px; padding: 2px 8px; }}
QComboBox:hover {{ border-color: {th['combo_hover']}; }}
QComboBox QAbstractItemView {{ background: {th['popup_bg']}; color: {th['popup_text']};
    selection-background-color: {th['selection']}; selection-color: {th['selection_text']};
    border: 1px solid {th['popup_border']}; }}
QPushButton#mini {{ padding: 1px 7px; border-radius: 9px; font-size: 12px; }}
#tip {{ background: {th['tip_bg']}; border: 1px solid {th['tip_border']};
    border-radius: 9px; }}
#tip QPushButton {{ background: transparent; color: {th['tip_btn']};
    border: 1px solid {th['tip_btn_border']}; }}
QLabel#tipText {{ color: {th['tip_text']}; font-size: 13px; }}
QLabel#tipHint {{ color: {th['tip_hint']}; font-size: 11px; }}
"""


def toast_sheet(th: dict) -> str:
    return (
        f"#toast {{ background: {th['toast_bg']}; border: 1px solid {th['toast_border']};"
        " border-radius: 12px; }"
        f"QLabel {{ color: {th['toast_text']}; font-size: 12px; }} QLabel#t {{ font-weight: 600; }}"
        f"QPushButton {{ background: {th['toast_btn_bg']}; color: {th['toast_text']};"
        f" border: 1px solid {th['toast_border']}; border-radius: 8px; padding: 5px 10px; }}"
        f"QPushButton:hover {{ background: {th['toast_btn_hover']}; }}"
        f"QPushButton#x {{ background: transparent; border: none; color: {th['toast_close']}; }}")
