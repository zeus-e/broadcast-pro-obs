# Test unitaire de convert_bibleshow.py (compression Jet 4.0, nettoyage HTML, table Info)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import convert_bibleshow as cb
import access_parser.utils as ap_utils

# 1. Jet 4.0 Unicode compressé avec bascule 0x00 pour « œ » (U+0153) et accents FR / PT
jet_bytes = (
    b"\xff\xfe"
    + "Le c".encode("latin1")
    + b"\x00" + "œ".encode("utf-16-le") + b"\x00"
    + "ur, l’".encode("cp1252")
    + "Éternel — Gênesis, Provérbios, João".encode("cp1252")
)
decoded = ap_utils.parse_type(ap_utils.TYPE_TEXT, jet_bytes, version=4)
assert decoded == "Le cœur, l’Éternel — Gênesis, Provérbios, João", f"Décodage inattendu : {decoded!r}"

# 2. Nettoyage HTML BibleShow + astérisques de notes
raw_html = "<p><span style='padding:1em;'></span>Car Dieu* a tant aim&eacute;<br/>le monde.*</p>"
cleaned = cb.clean_scripture(raw_html)
assert cleaned == "Car Dieu a tant aimé le monde.", f"Nettoyage inattendu : {cleaned!r}"

# 3. Mojibake UTF-8 lu en Latin-1
assert cb.repair_text("Ã©ternel") == "éternel"

print("OK   tests convert_bibleshow (Jet 4.0 œ/FR/PT, HTML, astérisques)")
