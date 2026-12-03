#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/build_beginner_pdf.py — Génère le mode d'emploi PDF illustré pour débutants
à partir des captures réelles de l'interface (docs/assets/guide_*.png).
Sortie : docs/Mode_Emploi_Broadcast_Pro_Debutant.pdf
"""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent.parent
ASSETS_DIR = HERE / "docs" / "assets"
DEFAULT_PDF = HERE / "docs" / "Mode_Emploi_Broadcast_Pro_Debutant.pdf"
PREVIEW_DIR = HERE / "build" / "pdf_assets"

# A4 @ 150 DPI
W, H = 1240, 1754
PAD = 62
CW = W - 2 * PAD

# Palette studio MCCS Broadcast Pro
BG_PAGE = "#F8FAFC"
NAVY = "#0B1D6E"
NAVY_DARK = "#0F172A"
BLUE = "#1D4ED8"
BLUE_SOFT = "#EFF6FF"
BLUE_BDR = "#BFDBFE"
GOLD = "#F5D033"
GOLD_DARK = "#B45309"
GOLD_SOFT = "#FEFCE8"
GOLD_BDR = "#FDE047"
GREEN = "#15803D"
GREEN_SOFT = "#F0FDF4"
GREEN_BDR = "#BBF7D0"
RED = "#B91C1C"
RED_SOFT = "#FEF2F2"
RED_BDR = "#FECACA"
PURPLE = "#6D28D9"
PURPLE_SOFT = "#F5F3FF"
PURPLE_BDR = "#DDD6FE"
SLATE_900 = "#0F172A"
SLATE_700 = "#334155"
SLATE_500 = "#64748B"
SLATE_200 = "#E2E8F0"
WHITE = "#FFFFFF"


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    """Load Windows Segoe UI / Consolas fonts cleanly."""
    paths = {
        "regular": r"C:\Windows\Fonts\segoeui.ttf",
        "semibold": r"C:\Windows\Fonts\seguisb.ttf",
        "bold": r"C:\Windows\Fonts\segoeuib.ttf",
        "mono": r"C:\Windows\Fonts\consolab.ttf",
    }
    return ImageFont.truetype(paths[style], size)


F_HERO = font("bold", 34)
F_SUB = font("semibold", 18)
F_H1 = font("bold", 25)
F_H2 = font("bold", 19)
F_H3 = font("bold", 16)
F_BODY = font("regular", 16)
F_BODY_B = font("bold", 16)
F_SMALL = font("regular", 14)
F_SMALL_B = font("bold", 14)
F_TAG = font("bold", 13)
F_MONO = font("mono", 14)


def line_h(fnt: ImageFont.FreeTypeFont, extra: int = 6) -> int:
    bbox = fnt.getbbox("Ag")
    return (bbox[3] - bbox[1]) + extra


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """Wrap text paragraphs cleanly inside max_w pixels."""
    out = []
    for para in text.split("\n"):
        if not para.strip():
            out.append("")
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if draw.textlength(cand, font=fnt) <= max_w:
                cur = cand
            else:
                if cur:
                    out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return out


def draw_text_block(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    fnt: ImageFont.FreeTypeFont,
    max_w: int,
    fill: str = SLATE_700,
    extra: int = 7,
) -> int:
    """Draw wrapped text and return bottom Y coordinate."""
    lh = line_h(fnt, extra)
    for ln in wrap_lines(draw, text, fnt, max_w):
        if ln:
            draw.text((x, y), ln, font=fnt, fill=fill)
        y += lh
    return y


def card(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    fill: str = WHITE,
    outline: str = SLATE_200,
    width: int = 2,
    radius: int = 16,
) -> None:
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill, outline=outline, width=width)


def badge_num(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    label: str,
    r: int = 18,
    fill: str = GOLD,
    text_fill: str = NAVY_DARK,
    ring: str = WHITE,
) -> None:
    draw.ellipse((cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3), fill=ring)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill, outline=NAVY_DARK, width=2)
    tb = draw.textbbox((0, 0), label, font=F_H3)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.text((cx - tw // 2 - tb[0], cy - th // 2 - tb[1]), label, font=F_H3, fill=text_fill)


def pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    fill: str = BLUE,
    text_fill: str = WHITE,
    fnt: ImageFont.FreeTypeFont = F_TAG,
    pad_x: int = 12,
    pad_y: int = 5,
) -> int:
    tb = draw.textbbox((0, 0), text, font=fnt)
    pw = (tb[2] - tb[0]) + 2 * pad_x
    ph = (tb[3] - tb[1]) + 2 * pad_y
    draw.rounded_rectangle((x, y, x + pw, y + ph), radius=ph // 2, fill=fill)
    draw.text((x + pad_x - tb[0], y + pad_y - tb[1]), text, font=fnt, fill=text_fill)
    return x + pw


def keycap(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, w_min: int = 64) -> int:
    tb = draw.textbbox((0, 0), label, font=F_SMALL_B)
    kw = max(w_min, (tb[2] - tb[0]) + 24)
    kh = 34
    draw.rounded_rectangle((x, y + 3, x + kw, y + kh + 3), radius=8, fill="#94A3B8")
    draw.rounded_rectangle((x, y, x + kw, y + kh), radius=8, fill=WHITE, outline="#64748B", width=2)
    draw.text((x + (kw - (tb[2] - tb[0])) // 2 - tb[0], y + (kh - (tb[3] - tb[1])) // 2 - tb[1]), label, font=F_SMALL_B, fill=SLATE_900)
    return x + kw


def load_icon(size: int) -> Image.Image:
    ico = HERE / "icone_mccs.ico"
    with Image.open(ico) as im:
        return im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


def new_page(page_num: int, total: int, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    """Create a branded A4 page with header and footer; returns (img, draw, content_start_y)."""
    img = Image.new("RGB", (W, H), BG_PAGE)
    draw = ImageDraw.Draw(img)

    # Top compact bar for pages 2+
    if page_num > 1:
        draw.rectangle((0, 0, W, 86), fill=NAVY_DARK)
        draw.rectangle((0, 86, W, 92), fill=GOLD)
        ico = load_icon(46)
        img.paste(ico, (PAD, 20), ico)
        draw.text((PAD + 60, 19), "MCCS BROADCAST PRO", font=F_H3, fill=GOLD)
        draw.text((PAD + 60, 45), subtitle, font=F_SMALL_B, fill=WHITE)
        pg_txt = f"Page {page_num} / {total}"
        tw = draw.textlength(pg_txt, font=F_SMALL_B)
        draw.text((W - PAD - tw, 33), pg_txt, font=F_SMALL_B, fill="#CBD5E1")
        start_y = 122
    else:
        start_y = 0

    # Footer
    draw.line((PAD, H - 56, W - PAD, H - 56), fill=SLATE_200, width=2)
    draw.text(
        (PAD, H - 42),
        "MCCS Broadcast Pro (MIT) — Betsaleel_lna (MCCS Grenoble)  •  Adonnayndalago@gmail.com  •  Store : 9NQ8CP3QTGK4",
        font=F_SMALL,
        fill=SLATE_500,
    )
    pg_f = f"{page_num}/{total}"
    tw = draw.textlength(pg_f, font=F_SMALL_B)
    draw.text((W - PAD - tw, H - 42), pg_f, font=F_SMALL_B, fill=SLATE_500)
    return img, draw, start_y


def paste_annotated_shot(
    page: Image.Image,
    draw: ImageDraw.ImageDraw,
    shot_file: Path,
    x: int,
    y: int,
    target_w: int,
    callouts: list[tuple[float, float, str, str]],
) -> int:
    """Paste screenshot into rounded dark frame and overlay numbered callouts."""
    with Image.open(shot_file) as im:
        shot = im.convert("RGBA")
    target_h = int(round(target_w * shot.height / shot.width))
    resized = shot.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Outer studio shadow & frame
    card(draw, x - 4, y - 4, target_w + 8, target_h + 8, fill=NAVY_DARK, outline="#334155", width=3, radius=14)
    page.paste(resized, (x, y), resized)

    for fx, fy, num, col in callouts:
        cx = x + int(round(fx * target_w))
        cy = y + int(round(fy * target_h))
        badge_num(draw, cx, cy, num, r=19, fill=col, text_fill=WHITE if col != GOLD else NAVY_DARK, ring=WHITE)

    return y + target_h


def build_page_1(total: int) -> Image.Image:
    """Couverture + Installation + Premier démarrage + Règle d'or Aperçu vs En direct."""
    img, draw, _ = new_page(1, total, "")

    # Hero Banner
    draw.rectangle((0, 0, W, 236), fill=NAVY_DARK)
    draw.rectangle((0, 236, W, 244), fill=GOLD)
    ico = load_icon(118)
    img.paste(ico, (PAD, 58), ico)
    pill(draw, PAD + 144, 42, "GUIDE DÉBUTANT ILLUSTRÉ  •  WINDOWS 10 / 11", fill=BLUE, text_fill=WHITE)
    draw.text((PAD + 144, 84), "MCCS Broadcast Pro", font=F_HERO, fill=WHITE)
    draw.text((PAD + 144, 130), "Mode d’emploi pas à pas pour les nouveaux utilisateurs", font=F_SUB, fill=GOLD)
    draw.text(
        (PAD + 144, 168),
        "Pilotez la Bible, les chants de louange, les bandeaux et OBS Studio simplement — sans expérience préalable.",
        font=F_BODY,
        fill="#E2E8F0",
    )

    y = 276

    # Section 1: Installation
    draw.text((PAD, y), "1. Installer le logiciel (2 options simples)", font=F_H1, fill=NAVY_DARK)
    y += 44
    col_w = (CW - 24) // 2

    # Card A: Microsoft Store
    card(draw, PAD, y, col_w, 250, fill=GREEN_SOFT, outline=GREEN_BDR, width=2)
    pill(draw, PAD + 22, y + 20, "OPTION A  •  RECOMMANDÉ", fill=GREEN, text_fill=WHITE)
    draw.text((PAD + 22, y + 60), "Microsoft Store (1 clic, sans alerte)", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        PAD + 22,
        y + 98,
        "• Recherchez « MCCS Broadcast Pro » dans le Microsoft Store ou ouvrez :\n"
        "  apps.microsoft.com/detail/9NQ8CP3QTGK4\n"
        "• Signé officiellement par Microsoft : aucune alerte SmartScreen.\n"
        "• Mises à jour automatiques incluses.",
        F_SMALL,
        col_w - 44,
        fill=SLATE_700,
    )

    # Card B: Installer
    bx = PAD + col_w + 24
    card(draw, bx, y, col_w, 250, fill=BLUE_SOFT, outline=BLUE_BDR, width=2)
    pill(draw, bx + 22, y + 20, "OPTION B  •  INSTALLATEUR CLASSIQUE", fill=BLUE, text_fill=WHITE)
    draw.text((bx + 22, y + 60), "Setup_Broadcast_Pro.exe (GitHub)", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        bx + 22,
        y + 98,
        "• Téléchargez Setup_Broadcast_Pro.exe sur GitHub Releases.\n"
        "• Au 1er lancement, si Windows affiche l'écran bleu SmartScreen :\n"
        "  1) Cliquez sur « Informations complémentaires »\n"
        "  2) Cliquez sur « Exécuter quand même » (mémorisé ensuite).",
        F_SMALL,
        col_w - 44,
        fill=SLATE_700,
    )

    y += 282

    # Section 2: Premier démarrage en 3 étapes
    draw.text((PAD, y), "2. Premier démarrage en 30 secondes", font=F_H1, fill=NAVY_DARK)
    y += 44
    step_w = (CW - 40) // 3
    steps = [
        ("1", GOLD, "Assistant d'accueil", "Saisissez le nom de votre église, la ville et votre couleur principale, puis cliquez sur « Enregistrer & démarrer »."),
        ("2", "#16A34A", "Activer Mode Débutant", "En haut à droite, cliquez sur « Interface Pro » pour passer en badge vert « Mode Débutant » (masque les réglages complexes)."),
        ("3", BLUE, "Relier OBS ou Écran 2", "Dans Réglages > OBS & Écran 2 : cliquez « Installer les scènes dans OBS » (OBS fermé) OU « Ouvrir Écran 2 » pour un projecteur."),
    ]
    for i, (num, col, title, desc) in enumerate(steps):
        sx = PAD + i * (step_w + 20)
        card(draw, sx, y, step_w, 224, fill=WHITE, outline=SLATE_200, width=2)
        badge_num(draw, sx + 34, y + 34, num, r=17, fill=col, text_fill=NAVY_DARK if col == GOLD else WHITE)
        draw.text((sx + 64, y + 22), title, font=F_H3, fill=SLATE_900)
        draw_text_block(draw, sx + 20, y + 68, desc, F_SMALL, step_w - 40, fill=SLATE_700, extra=6)

    y += 256

    # Section 3: Règle d'or
    draw.text((PAD, y), "3. La règle d’or pendant le culte : Aperçu vs En direct", font=F_H1, fill=NAVY_DARK)
    y += 44
    card(draw, PAD, y, CW, 420, fill=WHITE, outline=NAVY, width=2, radius=18)

    draw_text_block(
        draw,
        PAD + 24,
        y + 20,
        "Pour éviter toute erreur à l'écran devant la salle ou le live YouTube, Broadcast Pro sépare la préparation de la diffusion :",
        F_BODY,
        CW - 48,
        fill=SLATE_700,
    )

    box_y = y + 66
    bw = 330
    bh = 174
    # Box 1: APERÇU
    card(draw, PAD + 26, box_y, bw, bh, fill=BLUE_SOFT, outline=BLUE, width=2)
    pill(draw, PAD + 44, box_y + 16, "1. APERÇU (PRIVÉ)", fill=BLUE, text_fill=WHITE)
    draw_text_block(
        draw,
        PAD + 44,
        box_y + 58,
        "Vous cliquez sur un verset,\nun couplet ou une image.\nLe public NE VOIT RIEN encore.",
        F_SMALL,
        bw - 36,
        fill=SLATE_900,
    )

    # Arrow + AFFICHER button visual
    ax1 = PAD + 26 + bw + 14
    ax2 = ax1 + 165
    mid_y = box_y + bh // 2
    draw.line((ax1, mid_y, ax2 - 14, mid_y), fill=NAVY_DARK, width=4)
    draw.polygon([(ax2, mid_y), (ax2 - 18, mid_y - 10), (ax2 - 18, mid_y + 10)], fill=NAVY_DARK)
    card(draw, ax1 + 14, mid_y - 44, 128, 36, fill=GREEN, outline="#14532D", width=2, radius=10)
    draw.text((ax1 + 26, mid_y - 36), "AFFICHER", font=F_SMALL_B, fill=WHITE)
    draw.text((ax1 + 22, mid_y + 14), "ou touche Entrée", font=F_SMALL, fill=SLATE_500)

    # Box 2: EN DIRECT
    bx2 = ax2 + 14
    card(draw, bx2, box_y, bw, bh, fill=RED_SOFT, outline=RED, width=2)
    pill(draw, bx2 + 18, box_y + 16, "2. ● EN DIRECT (PUBLIC)", fill=RED, text_fill=WHITE)
    draw_text_block(
        draw,
        bx2 + 18,
        box_y + 58,
        "Ce qui s'affiche réellement sur\nOBS Studio, le vidéoprojecteur\n(Écran 2) et le live.",
        F_SMALL,
        bw - 36,
        fill=SLATE_900,
    )

    # Tip bottom inside golden rule card
    tip_y = box_y + bh + 22
    card(draw, PAD + 26, tip_y, CW - 52, 134, fill=GOLD_SOFT, outline=GOLD_BDR, width=2, radius=12)
    draw.text((PAD + 44, tip_y + 14), "Astuce rapide pour les 4 boutons sous les écrans :", font=F_H3, fill=GOLD_DARK)
    draw_text_block(
        draw,
        PAD + 44,
        tip_y + 44,
        "• [◄ Préc.] et [Suiv. ►] : naviguent entre les versets ou strophes sans interrompre l'écran.\n"
        "• [AFFICHER] (Entrée) : envoie l'Aperçu à l'antenne.   • [EFFACER] (Échap) : vide l'écran immédiatement.\n"
        "• Mode Direct (sans Aperçu) : si vous cliquez sur « Mode Studio » en haut, chaque clic part aussitôt en direct.",
        F_SMALL,
        CW - 88,
        fill=SLATE_900,
        extra=6,
    )
    return img


def build_page_2(total: int) -> Image.Image:
    """Visite guidée de l'écran : Parole & Commandes (capture annotée 1..6)."""
    img, draw, y = new_page(2, total, "Visite guidée — Onglet Parole & Commandes principales")

    draw.text((PAD, y), "Repérer chaque zone en un coup d’œil (Onglet Parole)", font=F_H1, fill=NAVY_DARK)
    y += 38
    draw_text_block(
        draw,
        PAD,
        y,
        "Voici l'interface réelle en Mode Débutant. Suivez les repères numérotés 1 à 6 ci-dessous :",
        F_BODY,
        CW,
        fill=SLATE_700,
    )
    y += 34

    # Annotated screenshot guide_parole.png (1280x820) — badges positioned on corners so labels stay legible
    callouts = [
        (0.385, 0.055, "1", GOLD),
        (0.035, 0.16, "2", RED),
        (0.035, 0.405, "3", BLUE),
        (0.345, 0.075, "4", PURPLE),
        (0.895, 0.20, "5", GREEN),
        (0.945, 0.612, "6", RED),
    ]
    bottom_shot = paste_annotated_shot(img, draw, ASSETS_DIR / "guide_parole.png", PAD, y, CW, callouts)
    y = bottom_shot + 28

    # 6 legend cards in 2 columns x 3 rows
    legends = [
        ("1", GOLD, "Barre du haut (Modes & Sortie)", "Basculez en « Mode Débutant » (vert), activez « Mode Studio » (Aperçu), ouvrez « Écran 2 » (vidéoprojecteur/ATEM) et vérifiez l'état OBS."),
        ("2", RED, "Moniteur Aperçu / En direct", "Montre exactement ce que voit le public (ici un verset dans son cadre avec logos). Le bord rouge indique ● EN DIRECT."),
        ("3", BLUE, "Commandes d'antenne", "« Préc. », « Suiv. », « AFFICHER » (Entrée) et « EFFACER » (Échap) permettent de tout piloter au clavier ou à la souris."),
        ("4", PURPLE, "Les 7 onglets du culte", "Parole (Bible), Louange (Chants), Orateur (Noms & annonces), Conducteur (Playlist), Médias, Programme et Réglages."),
        ("5", GREEN, "Recherche Bible & Double langue", "Tapez « Jean 3:16 » puis Entrée (1re fois = Aperçu, 2e fois = Direct). Cochez « 2 versions » pour afficher 2 langues côte à côte."),
        ("6", RED, "Livres / Chapitres & « Fermer »", "Choisissez un livre (ex. Jn), chapitre puis verset sans rien taper. Cliquez sur le bouton rouge « X Fermer » pour retirer le verset et son cadre."),
    ]
    cw = (CW - 22) // 2
    ch = 188
    for idx, (num, col, title, desc) in enumerate(legends):
        col_i = idx % 2
        row_i = idx // 2
        lx = PAD + col_i * (cw + 22)
        ly = y + row_i * (ch + 16)
        card(draw, lx, ly, cw, ch, fill=WHITE, outline=SLATE_200, width=2)
        badge_num(draw, lx + 30, ly + 32, num, r=16, fill=col, text_fill=NAVY_DARK if col == GOLD else WHITE)
        draw.text((lx + 58, ly + 20), title, font=F_H3, fill=SLATE_900)
        draw_text_block(draw, lx + 20, ly + 62, desc, F_SMALL, cw - 40, fill=SLATE_700, extra=6)

    return img


def build_page_3(total: int) -> Image.Image:
    """Louange + Transcription IA YouTube/Audio + Orateur."""
    img, draw, y = new_page(3, total, "Louange, Transcription IA (YouTube & Audio) et Orateur")

    draw.text((PAD, y), "Projeter un chant & transcrire depuis YouTube ou un MP3", font=F_H1, fill=NAVY_DARK)
    y += 38
    draw_text_block(
        draw,
        PAD,
        y,
        "Dans l'onglet « Louange », vous pouvez saisir un chant ou extraire automatiquement ses paroles depuis une vidéo YouTube :",
        F_BODY,
        CW,
        fill=SLATE_700,
    )
    y += 34

    callouts = [
        (0.44, 0.138, "1", BLUE),
        (0.945, 0.215, "2", GOLD),
        (0.48, 0.34, "3", GREEN),
        (0.355, 0.505, "4", PURPLE),
    ]
    bottom_shot = paste_annotated_shot(img, draw, ASSETS_DIR / "guide_louange.png", PAD, y, CW, callouts)
    y = bottom_shot + 24

    # Steps for Louange
    card(draw, PAD, y, CW, 240, fill=GOLD_SOFT, outline=GOLD_BDR, width=2)
    draw.text((PAD + 22, y + 16), "Comment transcrire un chant en 4 étapes :", font=F_H2, fill=GOLD_DARK)
    steps_yt = [
        ("1", BLUE, "Ouvrir l'outil", "Dans Louange, cliquez sur le bouton « ► YouTube / Audio »."),
        ("2", GOLD, "Coller & Transcrire", "Collez le lien YouTube (ou « Importer fichier audio/vidéo ») puis cliquez sur « Transcrire »."),
        ("3", GREEN, "IA locale Whisper", "En mode « Auto », le logiciel récupère d'abord les sous-titres YouTube puis complète avec l'IA Whisper hors-ligne."),
        ("4", PURPLE, "Enregistrer & Diffuser", "Vérifiez les strophes, cliquez sur Enregistrer, puis cliquez sur un couplet + Entrée (AFFICHER)."),
    ]
    sw = (CW - 68) // 2
    for idx, (num, col, t, d) in enumerate(steps_yt):
        sx = PAD + 22 + (idx % 2) * (sw + 24)
        sy = y + 58 + (idx // 2) * 86
        badge_num(draw, sx + 16, sy + 20, num, r=15, fill=col, text_fill=NAVY_DARK if col == GOLD else WHITE)
        draw.text((sx + 42, sy + 8), t + " :", font=F_BODY_B, fill=SLATE_900)
        draw_text_block(draw, sx + 42, sy + 32, d, F_SMALL, sw - 46, fill=SLATE_700, extra=4)

    y += 264

    # Orateur & Bandeaux card
    card(draw, PAD, y, CW, 270, fill=WHITE, outline=BLUE_BDR, width=2)
    pill(draw, PAD + 22, y + 18, "ONGLET ORATEUR & BANDEAUX", fill=BLUE, text_fill=WHITE)
    draw.text((PAD + 22, y + 56), "Afficher le nom du prédicateur et les annonces du culte", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        PAD + 22,
        y + 96,
        "• Carnet d'intervenants : choisissez le titre (Pasteur, Frère, Soeur, Invité…), tapez le nom puis cliquez sur « Ajouter ».\n"
        "• Rôle (pilule) : sélectionnez « ORATEUR DU JOUR », « MODÉRATION », « LOUANGE » ou « ANNONCES » avant de cliquer sur le nom.\n"
        "• Masquage automatique : choisissez 8 s, 12 s, 20 s ou Manuel — pratique pour ne pas oublier le nom affiché pendant le culte.\n"
        "• 6 bandeaux du culte : modifiez et affichez vos annonces récurrentes en un clic (offrandes, bienvenue, culte suivant…).",
        F_BODY,
        CW - 44,
        fill=SLATE_700,
        extra=9,
    )

    return img


def build_page_4(total: int) -> Image.Image:
    """Conducteur, Médias, Programme & Réglages (OBS / Écran 2 / Tablette / Micro IA)."""
    img, draw, y = new_page(4, total, "Conducteur, Médias, Programme & Réglages (OBS / Écran 2)")

    draw.text((PAD, y), "Préparer le culte et connecter vos écrans", font=F_H1, fill=NAVY_DARK)
    y += 42

    cw = (CW - 22) // 2
    row1_h = 330
    # Card 1: Conducteur
    card(draw, PAD, y, cw, row1_h, fill=WHITE, outline=PURPLE_BDR, width=2)
    pill(draw, PAD + 20, y + 18, "ONGLET CONDUCTEUR", fill=PURPLE, text_fill=WHITE)
    draw.text((PAD + 20, y + 56), "Préparer l'ordre du culte à l'avance", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        PAD + 20,
        y + 94,
        "1. Avant le culte, chargez un verset, un chant, un bandeau ou un média en Aperçu.\n"
        "2. Cliquez sur « + Ajouter l'aperçu » (ou sur « + Conducteur » dans Parole / Louange).\n"
        "3. Pendant le culte, cliquez simplement sur :\n"
        "   [► Diffuser le suivant] pour passer automatiquement à l'élément suivant !",
        F_SMALL,
        cw - 40,
        fill=SLATE_700,
        extra=7,
    )

    # Card 2: Médias & Programme
    rx = PAD + cw + 22
    card(draw, rx, y, cw, row1_h, fill=WHITE, outline=BLUE_BDR, width=2)
    pill(draw, rx + 20, y + 18, "ONGLETS MÉDIAS & PROGRAMME", fill=BLUE, text_fill=WHITE)
    draw.text((rx + 20, y + 56), "Affiches, vidéos, GIF et programme HD", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        rx + 20,
        y + 94,
        "• Médias : cliquez sur « Dossier… » pour choisir votre dossier d'images ou vidéos, cliquez sur un visuel puis sur Entrée pour diffuser.\n"
        "• Couper un média : cliquez sur « ■ Couper média » (ou appuyez deux fois sur Échap).\n"
        "• Programme : remplissez les jours, horaires et thème de la semaine, puis cliquez sur « Export PNG » pour partager l'affiche sur WhatsApp ou OBS.",
        F_SMALL,
        cw - 40,
        fill=SLATE_700,
        extra=7,
    )

    y += row1_h + 24

    # Section Réglages
    draw.text((PAD, y), "Onglet Réglages : connecter OBS Studio, Écran 2 et la Tablette Wi-Fi", font=F_H1, fill=NAVY_DARK)
    y += 44

    # OBS 1 clic
    card(draw, PAD, y, CW, 232, fill=BLUE_SOFT, outline=BLUE, width=2)
    pill(draw, PAD + 22, y + 18, "AVEC OBS STUDIO", fill=NAVY, text_fill=GOLD)
    draw.text((PAD + 22, y + 56), "Installation automatique des scènes OBS en 1 clic", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        PAD + 22,
        y + 94,
        "1. Fermez OBS Studio complètement.\n"
        "2. Dans Broadcast Pro, ouvrez « Réglages » > « OBS & Écran 2 », puis cliquez sur « Installer les scènes dans OBS ».\n"
        "3. Rouvrez OBS Studio : une nouvelle copie sécurisée avec « MCCS Overlay » et « MCCS Programme » est prête (votre collection originale n'est jamais écrasée).\n"
        "4. Pour changer les scènes OBS depuis Broadcast Pro : activez Outils > Paramètres serveur WebSocket dans OBS.",
        F_SMALL,
        CW - 44,
        fill=SLATE_900,
        extra=7,
    )

    y += 252

    # Sans OBS (Ecran 2) + Tablette Wi-Fi + Micro IA
    row2_h = 330
    card(draw, PAD, y, cw, row2_h, fill=GREEN_SOFT, outline=GREEN_BDR, width=2)
    pill(draw, PAD + 20, y + 18, "SANS OBS  •  VIDÉOPROJECTEUR / ATEM", fill=GREEN, text_fill=WHITE)
    draw.text((PAD + 20, y + 56), "Sortie directe « Écran 2 »", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        PAD + 20,
        y + 94,
        "Pas besoin d'installer OBS si vous projetez directement en salle ou sur un mélangeur ATEM :\n\n"
        "• Ouvrez « Réglages » > « OBS & Écran 2 ».\n"
        "• Choisissez le Moniteur cible et le Fond :\n"
        "  - Noir (Vidéoprojecteur / Luma ATEM)\n"
        "  - Vert Chroma (#00b140) ou Thème Église.\n"
        "• Cliquez sur « Ouvrir Écran 2 » (ou le bouton Écran 2 en haut).",
        F_SMALL,
        cw - 40,
        fill=SLATE_900,
        extra=6,
    )

    card(draw, rx, y, cw, row2_h, fill=WHITE, outline=SLATE_200, width=2)
    pill(draw, rx + 20, y + 18, "ASSISTANTS & VOIX IA", fill=NAVY_DARK, text_fill=GOLD)
    draw.text((rx + 20, y + 56), "Tablette Wi-Fi & Micro hors ligne", font=F_H2, fill=SLATE_900)
    draw_text_block(
        draw,
        rx + 20,
        y + 94,
        "• Tablette Wi-Fi : dans « Réglages » > « OBS & Écran 2 », scannez le QR Code depuis un téléphone ou une tablette sur le même Wi-Fi pour proposer des versets à la régie.\n\n"
        "• Micro IA : dans « Réglages » > « Micro IA », cliquez 1 fois sur « Activer le modèle vocal » (avec Internet), puis cochez « Écoute vocale ». Par sécurité, la voix charge uniquement l'Aperçu.",
        F_SMALL,
        cw - 40,
        fill=SLATE_700,
        extra=6,
    )

    y += row2_h + 24
    # Reassurance footer card
    card(draw, PAD, y, CW, 114, fill=GOLD_SOFT, outline=GOLD_BDR, width=2)
    draw.text((PAD + 22, y + 16), "Votre travail est toujours protégé :", font=F_H3, fill=GOLD_DARK)
    draw_text_block(
        draw,
        PAD + 22,
        y + 44,
        "Passer de « Interface Pro » à « Mode Débutant » ne supprime jamais vos chants, vos Bibles, votre thème ni vos réglages : cela masque uniquement les curseurs avancés pendant le service.",
        F_SMALL,
        CW - 44,
        fill=SLATE_900,
    )

    return img


def build_page_5(total: int) -> Image.Image:
    """Mémo Raccourcis Clavier, Check-list avant culte & Dépannage SOS."""
    img, draw, y = new_page(5, total, "Mémo Raccourcis Clavier, Check-list & Dépannage")

    draw.text((PAD, y), "Fiche mémo à garder près du PC de régie", font=F_H1, fill=NAVY_DARK)
    y += 42

    # 1. Keyboard shortcuts
    card(draw, PAD, y, CW, 420, fill=WHITE, outline=NAVY, width=2)
    pill(draw, PAD + 22, y + 18, "RACCOURCIS CLAVIER INDISPENSABLES", fill=NAVY, text_fill=GOLD)

    shortcuts = [
        ("↑ / Retour", "Revenir au verset ou couplet précédent (dans l'Aperçu)."),
        ("↓ / Espace", "Avancer au verset ou couplet suivant (dans l'Aperçu)."),
        ("Entrée", "Envoyer l'Aperçu à l'antenne (AFFICHER EN DIRECT) ou 2e Entrée après une recherche Bible."),
        ("Échap", "Effacer immédiatement l'affichage à l'antenne (EFFACER). Une 2e fois coupe aussi le média."),
        ("Ctrl + Entrée", "Envoyer directement à l'antenne même si votre curseur est dans une zone de texte."),
    ]
    sy = y + 66
    for keys, desc in shortcuts:
        end_x = keycap(draw, PAD + 26, sy, keys, w_min=168)
        draw_text_block(draw, end_x + 22, sy + 6, desc, F_BODY, CW - (end_x - PAD) - 52, fill=SLATE_900)
        sy += 64

    y += 446

    # 2. Check-list 1 minute avant le culte
    draw.text((PAD, y), "Check-list avant le début du culte (1 minute)", font=F_H1, fill=NAVY_DARK)
    y += 42
    card(draw, PAD, y, CW, 270, fill=GREEN_SOFT, outline=GREEN_BDR, width=2)
    checks = [
        "1. Ouvrir Broadcast Pro (vérifier que les 2 écrans Aperçu / En direct répondent).",
        "2. Vérifier la Bible sélectionnée (V1 + V2 si traduction en 2 langues).",
        "3. Tester un verset rapide (ex. Psaumes 23:1) en Aperçu puis AFFICHER, puis cliquez sur « X Fermer ».",
        "4. Ouvrir OBS Studio (ou cliquer sur « Écran 2 » si vous utilisez un vidéoprojecteur / ATEM).",
        "5. Si un nouveau régisseur prend le relais : activer le badge vert « Mode Débutant » en haut à droite.",
    ]
    cy = y + 22
    for line in checks:
        cx_chk, cy_chk = PAD + 32, cy + 11
        draw.ellipse((cx_chk - 11, cy_chk - 11, cx_chk + 11, cy_chk + 11), fill=GREEN)
        draw.line([(cx_chk - 5, cy_chk), (cx_chk - 1, cy_chk + 4), (cx_chk + 6, cy_chk - 4)], fill=WHITE, width=3)
        draw_text_block(draw, PAD + 56, cy, line, F_BODY, CW - 80, fill=SLATE_900)
        cy += 46

    y += 296

    # 3. Dépannage express
    draw.text((PAD, y), "SOS Dépannage rapide", font=F_H1, fill=NAVY_DARK)
    y += 42
    sos = [
        ("Rien n'apparaît dans OBS Studio", "Vérifiez que l'élément est dans « ● EN DIRECT » (bord rouge) et non seulement dans « APERÇU ». Si besoin, fermez OBS puis cliquez sur Réglages > OBS & Écran 2 > Installer les scènes dans OBS."),
        ("Je veux fermer un verset et son cadre", "Cliquez sur le bouton rouge « X Fermer » sous la navigation biblique (ou « EFFACER »). Vérifiez dans Réglages > Apparence que « Toujours afficher le cadre Bible » n'est pas coché."),
        ("La Tablette Wi-Fi ne charge pas", "Le téléphone et le PC doivent être sur le même réseau Wi-Fi. Acceptez l'accès au réseau privé si le pare-feu Windows le demande."),
        ("La transcription YouTube échoue", "Vérifiez votre connexion Internet pour le téléchargement YouTube, ou importez directement le fichier audio (.mp3/.m4a) via le bouton « Importer fichier audio/vidéo » (100 % hors ligne)."),
    ]
    sh = 112
    for idx, (q, a) in enumerate(sos):
        sy2 = y + idx * (sh + 12)
        card(draw, PAD, sy2, CW, sh, fill=WHITE, outline=RED_BDR if idx == 0 else SLATE_200, width=2)
        draw.text((PAD + 20, sy2 + 12), f"► {q}", font=F_H3, fill=NAVY)
        draw_text_block(draw, PAD + 20, sy2 + 40, a, F_SMALL, CW - 40, fill=SLATE_700, extra=5)

    return img


def main() -> None:
    parser = argparse.ArgumentParser(description="Génère le guide PDF illustré pour débutants.")
    parser.add_argument("--out", default=str(DEFAULT_PDF))
    parser.add_argument("--previews", action="store_true", help="Enregistre aussi les PNG de chaque page dans build/pdf_assets/.")
    args = parser.parse_args()

    for asset in ("guide_parole.png", "guide_louange.png"):
        p = ASSETS_DIR / asset
        if not p.is_file():
            raise FileNotFoundError(f"Asset manquant : {p}")

    total = 5
    pages = [
        build_page_1(total),
        build_page_2(total),
        build_page_3(total),
        build_page_4(total),
        build_page_5(total),
    ]

    if args.previews:
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        for idx, pg in enumerate(pages, 1):
            pg.save(PREVIEW_DIR / f"page_{idx}.png", format="PNG")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(
        out_path,
        format="PDF",
        resolution=150.0,
        save_all=True,
        append_images=pages[1:],
    )
    print(f"OK : PDF généré -> {out_path} ({out_path.stat().st_size / 1024:.0f} Ko, {len(pages)} pages)")


if __name__ == "__main__":
    main()
