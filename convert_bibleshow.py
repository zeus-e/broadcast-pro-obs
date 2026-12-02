#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
convert_bibleshow.py — Convertit les modules BibleShow 5 (.bib = base Microsoft Access Jet DB 4.0)
en fichiers .json lisibles par dock.html, 100 % hors ligne, sans Microsoft Access.

Dépendance (pur Python) :   pip install access-parser
Utilisation :
    python convert_bibleshow.py                       # lit ./bibles_source/*.bib  ->  ./bibles/*.json
    python convert_bibleshow.py --source D:\\bibles --out bibles
    python convert_bibleshow.py --inspect LSG1910.bib # affiche les tables/colonnes d'un module

Format de sortie  (indexé par livre → chapitre → verset) :
{
  "code": "LSG1910", "abbr": "LSG", "name": "Louis Segond 1910", "language": "Français", "lang": "fr",
  "verses": { "43": { "3": { "16": "Car Dieu a tant aimé le monde…" } } }
}
Un fichier bibles/index.json (liste des Bibles disponibles) est aussi produit pour le dock.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

try:
    import access_parser.access_parser as _ap_mod
    import access_parser.utils as _ap_utils
    from access_parser import AccessParser
except ImportError:  # message clair en français
    sys.exit("Module manquant : installez-le avec  pip install access-parser  (pur Python, sans Access).")

# Modules attendus (repli si la table Info est vide ou illisible)
KNOWN = {
    "LSG1910": {"abbr": "LSG", "name": "Louis Segond 1910", "language": "Français", "lang": "fr"},
    "MNB2020": {"abbr": "MNB", "name": "Mokanda na Bomoi 2020", "language": "Lingala", "lang": "ln"},
    "NVI2011": {"abbr": "NVI", "name": "Nova Versão Internacional 2011", "language": "Português", "lang": "pt"},
    "KJV1769": {"abbr": "KJV", "name": "King James Version 1769", "language": "English", "lang": "en"},
}
LANG_CODES = {"francais": "fr", "français": "fr", "french": "fr", "lingala": "ln", "portugues": "pt",
              "português": "pt", "portuguese": "pt", "english": "en", "anglais": "en"}


# --------------------------------------------------------------------------- texte
def jet4_decompress(raw: bytes) -> str:
    """Décode la compression Unicode de Jet 4.0 (préfixe FF FE, bascule via 0x00)."""
    if not raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16-le", errors="replace")
    data, out, compressed, i = raw[2:], [], True, 0
    while i < len(data):
        b = data[i]
        if b == 0:
            compressed = not compressed
            i += 1
        elif compressed:
            out.append(bytes([b]).decode("cp1252", errors="replace") if 0x80 <= b <= 0x9F else chr(b))
            i += 1
        elif i + 1 < len(data):
            out.append(data[i:i + 2].decode("utf-16-le", errors="replace"))
            i += 2
        else:
            i += 1
    return "".join(out)


# access-parser 0.0.6 ignore la bascule 0x00 de la compression Unicode Jet 4.0 (ex. « œ ») :
# on remplace parse_type pour décoder proprement les champs TEXT/MEMO en Jet 4+.
_orig_parse_type = _ap_utils.parse_type


def _jet4_parse_type(data_type, buffer, length=None, version=3, props=None):
    if data_type == _ap_utils.TYPE_TEXT and version > 3:
        if buffer.startswith(b"\xff\xfe"):
            return jet4_decompress(buffer).replace("\x00", "")
        if buffer.startswith(b"\xfe\xff"):
            return buffer[2:].decode("utf-16-be", errors="replace").replace("\x00", "")
        return buffer.decode("utf-16-le", errors="replace").replace("\x00", "")
    return _orig_parse_type(data_type, buffer, length=length, version=version, props=props)


_ap_utils.parse_type = _jet4_parse_type
_ap_mod.parse_type = _jet4_parse_type


def repair_text(value) -> str:
    """Corrige les restes d'encodage (octets bruts, préfixe ÿþ, texte UTF-8 lu en Latin-1)."""
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray)):
        return jet4_decompress(bytes(value))
    s = str(value)
    if s.startswith("\xff\xfe") or s.startswith("ÿþ"):  # en-tête de compression resté dans la chaîne
        s = s[2:]
    if re.search(r"[\u00c2\u00c3][\u0080-\u00bf]", s):  # mojibake classique « Ã© » → « é »
        try:
            s = s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            try:
                s = s.encode("cp1252").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
    return s.replace("\x00", "")


SPAN_PAD = re.compile(r"<span[^>]*padding[^>]*>\s*</span>", re.I)
BREAKS = re.compile(r"<\s*br\s*/?\s*>|</\s*p\s*>", re.I)
TAGS = re.compile(r"<[^>]+>")
SPACES = re.compile(r"[ \t\r\n]+")


def clean_scripture(raw) -> str:
    """Retire <p>, <br>, <span style='padding:1em;'></span>, autres balises et astérisques de notes."""
    s = repair_text(raw)
    s = SPAN_PAD.sub(" ", s)
    s = BREAKS.sub(" ", s)
    s = TAGS.sub("", s)
    s = html.unescape(s)
    s = s.replace("*", "")
    return SPACES.sub(" ", s).strip()


# --------------------------------------------------------------------------- lecture .bib
def table_rows(db, name):
    """Retourne la table sous forme de liste de dictionnaires {colonne: valeur}."""
    data = db.parse_table(name)
    cols = list(data.keys())
    n = max((len(v) for v in data.values()), default=0)
    return [{c: data[c][i] if i < len(data[c]) else None for c in cols} for i in range(n)]


def find_table(db, wanted):
    for t in db.catalog.keys():
        key = t.decode() if isinstance(t, bytes) else t
        if key.lower() == wanted.lower():
            return key
    return None


def pick(row, *needles):
    for needle in needles:
        for k, v in row.items():
            if needle in k.lower() and v not in (None, ""):
                return repair_text(v).strip()
    return ""


def read_info(db, code):
    info = dict(KNOWN.get(code.upper(), {}))
    t = find_table(db, "Info")
    if not t:
        return info
    rows = table_rows(db, t)
    if not rows:
        return info
    row = rows[0]
    # Disposition clé/valeur (colonnes ID/Parameter/Value ou Name/Value…) ou une seule ligne à plusieurs colonnes
    if len(rows) > 1 and len(row) <= 4:
        low_cols = {k.lower(): k for k in row}
        k_col = low_cols.get("parameter") or low_cols.get("name") or low_cols.get("key")
        v_col = low_cols.get("value") or low_cols.get("val")
        flat = {}
        for r in rows:
            if k_col and v_col:
                if r.get(k_col) not in (None, ""):
                    flat[str(r[k_col])] = r.get(v_col)
            else:
                vals = [v for k, v in r.items() if k.lower() != "id" and v not in (None, "")]
                if len(vals) >= 2:
                    flat[str(vals[0])] = vals[1]
        row = flat or row
    name = pick(row, "biblefullname", "fullname", "title", "name", "description")
    abbr = pick(row, "bibleshortname", "shortname", "abbrev", "abbr", "short")
    lang = pick(row, "language", "lang")
    if name:
        info["name"] = name
    if abbr:
        info["abbr"] = abbr.upper()[:6]
    if lang:
        info["lang"] = LANG_CODES.get(lang.lower(), info.get("lang") or lang[:2].lower())
        info.setdefault("language", lang)
    info.setdefault("abbr", code[:3].upper())
    info.setdefault("name", code)
    info.setdefault("language", "")
    info.setdefault("lang", "fr")
    return info


def convert(bib: Path, out_dir: Path):
    code = bib.stem
    print(f"→ {bib.name} …", flush=True)
    db = AccessParser(str(bib))
    tb = find_table(db, "Bible")
    if not tb:
        raise RuntimeError(f"Table « Bible » introuvable dans {bib.name}. Tables : {list(db.catalog.keys())}")
    data = db.parse_table(tb)
    low = {k.lower(): k for k in data}
    need = [low.get(c) for c in ("book", "chapter", "verse", "scripture")]
    if not all(need):
        raise RuntimeError(f"Colonnes attendues Book/Chapter/Verse/Scripture, trouvées : {list(data)}")
    cb, cc, cv, cs = need
    verses, count, skipped = {}, 0, 0
    for book, chap, ver, text in zip(data[cb], data[cc], data[cv], data[cs]):
        try:
            b, c, v = int(book), int(chap), int(ver)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not 1 <= b <= 66:
            skipped += 1
            continue
        verses.setdefault(str(b), {}).setdefault(str(c), {})[str(v)] = clean_scripture(text)
        count += 1
    info = read_info(db, code)
    result = {"code": code, **info, "verseCount": count, "verses": verses}
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{code}.json"
    target.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"   {count} versets, {len(verses)} livres (ignorés : {skipped}) → {target}")
    if len(verses) != 66:
        print(f"   ⚠ Attention : {len(verses)} livres au lieu de 66 (module partiel ?)")
    return {k: result[k] for k in ("code", "abbr", "name", "language", "lang", "verseCount")} | {"file": target.name}


def inspect(bib: Path):
    db = AccessParser(str(bib))
    for t in db.catalog.keys():
        name = t.decode() if isinstance(t, bytes) else t
        try:
            d = db.parse_table(name)
            first = {k: (v[0] if v else None) for k, v in list(d.items())[:8]}
            print(f"[{name}] colonnes={list(d)}  exemple={first}")
        except Exception as exc:  # table système
            print(f"[{name}] illisible : {exc}")


def main():
    ap = argparse.ArgumentParser(description="Convertit des modules BibleShow 5 (.bib) en .json")
    ap.add_argument("--source", default=str(Path(__file__).parent / "bibles_source"))
    ap.add_argument("--out", default=str(Path(__file__).parent / "bibles"))
    ap.add_argument("--inspect", metavar="FICHIER", help="affiche les tables d'un .bib puis quitte")
    args = ap.parse_args()
    src, out = Path(args.source), Path(args.out)
    if args.inspect:
        p = Path(args.inspect)
        inspect(p if p.exists() else src / args.inspect)
        return
    files = sorted(src.glob("*.bib")) + sorted(src.glob("*.BIB"))
    files = list(dict.fromkeys(files))
    if not files:
        sys.exit(f"Aucun fichier .bib dans {src}. Copiez-y LSG1910.bib, MNB2020.bib, NVI2011.bib, KJV1769.bib.")
    index, errors = [], 0
    for f in files:
        try:
            index.append(convert(f, out))
        except Exception as exc:
            errors += 1
            print(f"   ✗ Échec pour {f.name} : {exc}")
    order = {k: i for i, k in enumerate(KNOWN)}
    index.sort(key=lambda e: order.get(e["code"].upper(), 99))
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTerminé : {len(index)} Bible(s) exportée(s) dans {out}" + (f", {errors} erreur(s)." if errors else "."))
    sys.exit(1 if errors and not index else 0)


if __name__ == "__main__":
    main()
