#!/usr/bin/env python3
"""Génère l'image de couverture d'un article.

Usage :
    python3 -I generer-image.py "<Titre>" "<Sous-titre court>" <slug>.webp

Dimensions, couleurs et nom de marque viennent de site.json. L'extension de
sortie est forcée en .webp quelle qu'elle soit.

**Choisis le format d'après les cartes d'article de ton thème, pas d'après les
réseaux sociaux.** Le 1200x630 est fait pour Open Graph ; dans une carte
d'article au ratio ~1,38 il s'affiche décalé et letterboxé. Mesure une carte
de ton site avant de fixer `couverture` dans site.json.

Rendu : fond de marque, barre d'accent en haut, nom du site, titre sur 4 lignes
maximum, sous-titre sur 2 lignes maximum, filet en bas. Aucun logo, aucune
image externe.

Le script refuse de produire une image dont le texte déborde : il sort en code 2
et demande un titre plus court, plutôt que de livrer une image tronquée.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
# `python3 -I` retire le dossier du script de sys.path (c'est le but de -P, que
# -I implique). On le remet, sinon `config` est introuvable. On garde -I pour le
# reste de ses protections : PYTHONPATH et les paquets utilisateur restent ignorés.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


from config import CFG


def rvb(hexa):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


_C = CFG["couleurs"]
W = CFG["couverture"]["largeur"]
H = CFG["couverture"]["hauteur"]
MARQUE = CFG["couverture"]["marque"]

FOND = rvb(_C["fond_sombre"])
FOND_CLAIR = rvb(_C["fond_sombre_clair"])
ACCENT = rvb(_C["accent"])
ACCENT_DK = rvb(_C["accent_fonce"])
BLANC = (247, 250, 252)
GRIS = (176, 190, 207)
MARGIN = 72
TOP_BAR = 9
QUALITE_WEBP = 88

TITLE_MAX_LINES = 4
SUB_MAX_LINES = 2

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]


def load_font(candidates, size):
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise SystemExit(
        "Aucune police TrueType trouvée. Chemins testés :\n  "
        + "\n  ".join(candidates)
    )


def text_width(draw, text, font):
    return draw.textbbox((0, 0), text, font=font)[2]


def wrap(draw, text, font, max_width):
    """Découpe le texte en lignes qui tiennent dans max_width."""
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if text_width(draw, trial, font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def fit(draw, text, candidates, max_width, max_lines, sizes):
    """Cherche la plus grande taille de police tenant en max_lines lignes."""
    for size in sizes:
        font = load_font(candidates, size)
        lines = wrap(draw, text, font, max_width)
        too_wide = any(text_width(draw, ln, font) > max_width for ln in lines)
        if len(lines) <= max_lines and not too_wide:
            return font, lines, size
    return None, None, None


def background(img):
    """Dégradé vertical navy -> navy clair, puis barre or et filet bas."""
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        draw.line(
            [(0, y), (W, y)],
            fill=tuple(
                round(FOND[i] + (FOND_CLAIR[i] - FOND[i]) * t) for i in range(3)
            ),
        )
    draw.rectangle([0, 0, W, TOP_BAR], fill=ACCENT)
    draw.rectangle([0, H - 4, W, H], fill=ACCENT_DK)
    return draw


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 1

    title, subtitle, out = argv[1].strip(), argv[2].strip(), argv[3]
    # Format imposé : WebP. On corrige silencieusement toute autre extension.
    base = out[:-4] if out.lower().endswith((".png", ".jpg")) else out
    if base.lower().endswith(".jpeg"):
        base = base[:-5]
    out = base if base.lower().endswith(".webp") else base + ".webp"

    img = Image.new("RGB", (W, H), FOND)
    draw = background(img)
    max_width = W - 2 * MARGIN

    # --- Bandeau de marque ---
    brand_font = load_font(FONT_CANDIDATES_BOLD, 24)
    brand = MARQUE
    brand_y = 78
    spacing = 4
    x = MARGIN
    for ch in brand:
        draw.text((x, brand_y), ch, font=brand_font, fill=ACCENT)
        x += text_width(draw, ch, brand_font) + spacing
    draw.line(
        [(MARGIN, brand_y + 46), (MARGIN + 86, brand_y + 46)], fill=ACCENT_DK, width=3
    )

    # --- Titre ---
    title_font, title_lines, title_size = fit(
        draw,
        title,
        FONT_CANDIDATES_BOLD,
        max_width,
        TITLE_MAX_LINES,
        [76, 70, 64, 58, 52, 48, 44, 40],
    )
    if title_font is None:
        print(
            f"ERREUR : le titre ne tient pas en {TITLE_MAX_LINES} lignes, "
            "même à la plus petite taille. Raccourcis-le.\n"
            f"  Titre reçu ({len(title)} caractères) : {title}",
            file=sys.stderr,
        )
        return 2

    line_height = round(title_size * 1.22)
    block_h = line_height * len(title_lines)

    # --- Sous-titre ---
    sub_lines, sub_font = [], None
    if subtitle:
        sub_font, sub_lines, sub_size = fit(
            draw,
            subtitle,
            FONT_CANDIDATES_REGULAR,
            max_width,
            SUB_MAX_LINES,
            [30, 28, 26, 24, 22],
        )
        if sub_font is None:
            print(
                f"ERREUR : le sous-titre ne tient pas en {SUB_MAX_LINES} lignes. "
                "Raccourcis-le.",
                file=sys.stderr,
            )
            return 2
        sub_line_height = round(sub_size * 1.35)
        block_h += 34 + sub_line_height * len(sub_lines)

    # --- Centrage vertical dans la zone sous le bandeau ---
    zone_top, zone_bottom = brand_y + 92, H - 84
    y = zone_top + max(0, (zone_bottom - zone_top - block_h) // 2)

    if y + block_h > zone_bottom:
        print(
            "ERREUR : le bloc de texte dépasse la zone disponible. "
            "Raccourcis le titre ou le sous-titre.",
            file=sys.stderr,
        )
        return 2

    for line in title_lines:
        draw.text((MARGIN, y), line, font=title_font, fill=BLANC)
        y += line_height

    if sub_lines:
        y += 34
        for line in sub_lines:
            draw.text((MARGIN, y), line, font=sub_font, fill=GRIS)
            y += sub_line_height

    img.save(out, "WEBP", quality=QUALITE_WEBP, method=6)
    taille = Path(out).stat().st_size
    print(
        f"OK  {out}  {W}x{H}  WebP {taille // 1024} Ko  "
        f"titre {title_size}px sur {len(title_lines)} ligne(s), "
        f"sous-titre sur {len(sub_lines)} ligne(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
