/* ==========================================================================
   books_i18n.js — Les 66 livres de la Bible en Français, Lingala, Portugais, Anglais
   + analyse de références bibliques (tapées ou dictées) dans n'importe quelle langue.
   Script classique : window.BOOKS (tableau), window.BibleRef (fonctions).
   Les numéros de livre (id) suivent BibleShow / BibleWorks : 1 = Genèse … 66 = Apocalypse.
   ========================================================================== */
(function (global) {
  'use strict';

  // [Français, Lingala, Portugais, Anglais, alias supplémentaires (séparés par |), nb de chapitres]
  const RAW = [
    // ----- Ancien Testament -----
    ['Genèse', 'Ebandeli', 'Gênesis', 'Genesis', 'gn|gen|ge|gn', 50],
    ['Exode', 'Kobima', 'Êxodo', 'Exodus', 'ex|exo|exod|exode|esode|ex', 40],
    ['Lévitique', 'Balevi', 'Levítico', 'Leviticus', 'lv|lev|levitike|le', 27],
    ['Nombres', 'Mitángo', 'Números', 'Numbers', 'nb|nom|num|nu|mituya|mitango', 36],
    ['Deutéronome', 'Kolimbola Mibeko', 'Deuteronômio', 'Deuteronomy', 'dt|deut|deu|deteronome|deuteronomio', 34],
    ['Josué', 'Yosua', 'Josué', 'Joshua', 'jos|josue|jsh', 24],
    ['Juges', 'Basambisi', 'Juízes', 'Judges', 'jg|jug|jdg|jui|juizes', 21],
    ['Ruth', 'Ruta', 'Rute', 'Ruth', 'rt|rut|ru|rute', 4],
    ['1 Samuel', '1 Samwele', '1 Samuel', '1 Samuel', '1 s|1 sa|1 sam|1 sm|1 samuele', 31],
    ['2 Samuel', '2 Samwele', '2 Samuel', '2 Samuel', '2 s|2 sa|2 sam|2 sm|2 samuele', 24],
    ['1 Rois', '1 Bakonzi', '1 Reis', '1 Kings', '1 r|1 ro|1 roi|1 ki|1 kgs|1 re', 22],
    ['2 Rois', '2 Bakonzi', '2 Reis', '2 Kings', '2 r|2 ro|2 roi|2 ki|2 kgs|2 re', 25],
    ['1 Chroniques', '1 Ntango', '1 Crônicas', '1 Chronicles', '1 ch|1 chr|1 chron|1 cr|1 cro', 29],
    ['2 Chroniques', '2 Ntango', '2 Crônicas', '2 Chronicles', '2 ch|2 chr|2 chron|2 cr|2 cro', 36],
    ['Esdras', 'Ezera', 'Esdras', 'Ezra', 'esd|esdr|ezr|ezra', 10],
    ['Néhémie', 'Nehemia', 'Neemias', 'Nehemiah', 'ne|neh|nehemie|nee', 13],
    ['Esther', 'Estere', 'Ester', 'Esther', 'est|esth|es', 10],
    ['Job', 'Yobo', 'Jó', 'Job', 'jb|jo', 42],
    ['Psaumes', 'Nzembo', 'Salmos', 'Psalms', 'ps|psa|psaume|psalm|psalms|psaumes|sl|sal|nzembo', 150],
    ['Proverbes', 'Masese', 'Provérbios', 'Proverbs', 'pr|pro|prov|proverbe|prv|proverbios', 31],
    ['Ecclésiaste', 'Mosakoli', 'Eclesiastes', 'Ecclesiastes', 'ec|ecc|eccl|eccle|qo|qohelet', 12],
    ['Cantique des Cantiques', 'Loyembo ya Salomo', 'Cantares de Salomão', 'Song of Solomon', 'ct|cant|cantique|ca|song|song of songs|sos|cantares|cantico', 8],
    ['Ésaïe', 'Yisaya', 'Isaías', 'Isaiah', 'es|esa|esaie|isaie|is|isa|isaias|yisaya|isaya', 66],
    ['Jérémie', 'Yirimia', 'Jeremias', 'Jeremiah', 'jr|jer|jeremie|je|yelemia', 52],
    ['Lamentations', 'Bileli', 'Lamentações', 'Lamentations', 'la|lam|lm|lamentacoes|mawa', 5],
    ['Ézéchiel', 'Ezekiele', 'Ezequiel', 'Ezekiel', 'ez|eze|ezech|ezechiel|ezek|ezequiel', 48],
    ['Daniel', 'Danyele', 'Daniel', 'Daniel', 'da|dan|dn|danieli', 12],
    ['Osée', 'Hosea', 'Oseias', 'Hosea', 'os|osee|ho|hos|oseas', 14],
    ['Joël', 'Yoele', 'Joel', 'Joel', 'joe|jl|joel', 3],
    ['Amos', 'Amose', 'Amós', 'Amos', 'am|amo|amosi', 9],
    ['Abdias', 'Obadia', 'Obadias', 'Obadiah', 'ab|abd|abdi|ob|oba|obad', 1],
    ['Jonas', 'Yona', 'Jonas', 'Jonah', 'jon|jna|jnh', 4],
    ['Michée', 'Mika', 'Miqueias', 'Micah', 'mi|mic|michee|mq|miq', 7],
    ['Nahum', 'Nahumu', 'Naum', 'Nahum', 'na|nah|nahume', 3],
    ['Habacuc', 'Habakuku', 'Habacuque', 'Habakkuk', 'ha|hab|habac|hc', 3],
    ['Sophonie', 'Sefania', 'Sofonias', 'Zephaniah', 'so|sop|soph|zep|zeph|sf|sofonias', 3],
    ['Aggée', 'Hagai', 'Ageu', 'Haggai', 'ag|agg|aggee|hag|ag', 2],
    ['Zacharie', 'Zekaria', 'Zacarias', 'Zechariah', 'za|zac|zach|zec|zech|zakaria', 14],
    ['Malachie', 'Malaki', 'Malaquias', 'Malachi', 'ml|mal|mala|malach', 4],
    // ----- Nouveau Testament -----
    ['Matthieu', 'Matai', 'Mateus', 'Matthew', 'mt|mat|matt|matthieu|matayo|mateus', 28],
    ['Marc', 'Marko', 'Marcos', 'Mark', 'mc|mar|mrk|mk|marcos', 16],
    ['Luc', 'Luka', 'Lucas', 'Luke', 'lc|luc|lu|lk|lucas', 24],
    ['Jean', 'Yoane', 'João', 'John', 'jn|jea|joh|jhn|joao', 21],
    ['Actes', 'Misala', 'Atos', 'Acts', 'ac|act|actes des apotres|actes des apôtres|atos|actes', 28],
    ['Romains', 'Baroma', 'Romanos', 'Romans', 'rm|rom|ro|romanos', 16],
    ['1 Corinthiens', '1 Bakorinti', '1 Coríntios', '1 Corinthians', '1 co|1 cor|1 corinthiens|1 corintios', 16],
    ['2 Corinthiens', '2 Bakorinti', '2 Coríntios', '2 Corinthians', '2 co|2 cor|2 corinthiens|2 corintios', 13],
    ['Galates', 'Bagalatia', 'Gálatas', 'Galatians', 'ga|gal|galatas', 6],
    ['Éphésiens', 'Baefese', 'Efésios', 'Ephesians', 'ep|eph|ephe|ephesiens|efe|efesios', 6],
    ['Philippiens', 'Bafilipi', 'Filipenses', 'Philippians', 'ph|phil|php|philippiens|fp|filipenses', 4],
    ['Colossiens', 'Bakolose', 'Colossenses', 'Colossians', 'col|colo|colossiens|colossenses', 4],
    ['1 Thessaloniciens', '1 Batesaloniki', '1 Tessalonicenses', '1 Thessalonians', '1 th|1 thes|1 thess|1 thessaloniciens|1 ts|1 tes|1 batesalonike', 5],
    ['2 Thessaloniciens', '2 Batesaloniki', '2 Tessalonicenses', '2 Thessalonians', '2 th|2 thes|2 thess|2 thessaloniciens|2 ts|2 tes|2 batesalonike', 3],
    ['1 Timothée', '1 Timote', '1 Timóteo', '1 Timothy', '1 ti|1 tim|1 timothee|1 timoteo', 6],
    ['2 Timothée', '2 Timote', '2 Timóteo', '2 Timothy', '2 ti|2 tim|2 timothee|2 timoteo', 4],
    ['Tite', 'Tito', 'Tito', 'Titus', 'tit|tite|tt', 3],
    ['Philémon', 'Filemo', 'Filemom', 'Philemon', 'phm|philem|philemon|flm|filemom', 1],
    ['Hébreux', 'Baebre', 'Hebreus', 'Hebrews', 'he|heb|hebr|hebreux|baebele|hebreus', 13],
    ['Jacques', 'Yakobo', 'Tiago', 'James', 'jc|jac|jas|jm|tg|jacques', 5],
    ['1 Pierre', '1 Petro', '1 Pedro', '1 Peter', '1 p|1 pi|1 pie|1 pierre|1 pe|1 pet|1 pd|1 petelo', 5],
    ['2 Pierre', '2 Petro', '2 Pedro', '2 Peter', '2 p|2 pi|2 pie|2 pierre|2 pe|2 pet|2 pd|2 petelo', 3],
    ['1 Jean', '1 Yoane', '1 João', '1 John', '1 jn|1 jean|1 jo|1 joh|1 joao', 5],
    ['2 Jean', '2 Yoane', '2 João', '2 John', '2 jn|2 jean|2 jo|2 joh|2 joao', 1],
    ['3 Jean', '3 Yoane', '3 João', '3 John', '3 jn|3 jean|3 jo|3 joh|3 joao', 1],
    ['Jude', 'Yuda', 'Judas', 'Jude', 'jud|jde|jd|jude|judas', 1],
    ['Apocalypse', 'Emoniseli', 'Apocalipse', 'Revelation', 'ap|apo|apoc|apocalypse|rev|re|rv|ap|revelations|revelation', 22]
  ];

  const LANGS = ['fr', 'ln', 'pt', 'en'];
  const BOOKS = RAW.map((r, i) => ({
    id: i + 1,
    testament: i < 39 ? 'AT' : 'NT',
    fr: r[0], ln: r[1], pt: r[2], en: r[3],
    chapters: r[5],
    extra: r[4] ? r[4].split('|') : []
  }));
  if (BOOKS.length !== 66) console.error('books_i18n : 66 livres attendus, trouvé ' + BOOKS.length);

  /* ---------- Normalisation ---------- */
  function norm(s) {
    return String(s == null ? '' : s).toLowerCase()
      .replace(/œ/g, 'oe').replace(/æ/g, 'ae')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[’'`]/g, ' ').replace(/\s+/g, ' ').trim();
  }
  // Prépare une chaîne pour l'analyse : ponctuation, espaces lettres/chiffres.
  function prep(s) {
    s = norm(s);
    s = s.replace(/(\d)\s*\.\s*(\d)/g, '$1:$2').replace(/[.;!?«»"()]/g, ' ');
    s = s.replace(/([a-z])(\d)/g, '$1 $2').replace(/(\d)([a-z])/g, '$1 $2');
    s = s.replace(/\s*:\s*/g, ' : ').replace(/\s*-\s*/g, '-').replace(/\s+/g, ' ').trim();
    return s;
  }
  function ordinals(s, anywhere) {
    const fix = (re, n) => { s = s.replace(re, n + ' '); };
    const lead = anywhere ? '(?:^|(?<=\\s))' : '^';
    fix(new RegExp(lead + '(?:premier|premiere|1er|1ere|1re|i)\\s+(?=[a-z])', 'g'), '1');
    fix(new RegExp(lead + '(?:deuxieme|second|seconde|2eme|ii)\\s+(?=[a-z])', 'g'), '2');
    fix(new RegExp(lead + '(?:troisieme|3eme|iii)\\s+(?=[a-z])', 'g'), '3');
    return s;
  }

  /* ---------- Index des alias (nom normalisé → id) ---------- */
  const ALIASES = [];   // { a: alias normalisé, id }
  const seenAlias = new Set();
  function addAlias(a, id) {
    a = prep(a); if (!a) return;
    a = a.replace(/^(\d) /, '$1 ');
    if (seenAlias.has(a)) return; seenAlias.add(a); ALIASES.push({ a, id });
  }
  BOOKS.forEach(b => {
    LANGS.forEach(l => addAlias(b[l], b.id));
    b.extra.forEach(x => addAlias(x, b.id));
  });
  ALIASES.sort((x, y) => y.a.length - x.a.length);

  function bookName(id, lang) { const b = BOOKS[id - 1]; return b ? b[lang] || b.fr : ''; }

  /* ---------- Analyse d'une référence ---------- */
  function parseRest(rest) {
    rest = ' ' + rest + ' ';
    rest = rest.replace(/\b(?:verset|versets|vers|virgule|v)\b/g, ' : ')
               .replace(/\b(?:chapitre|chapitres|chap|ch)\b/g, ' ')
               .replace(/(\d)\s+(?:a|au|jusqu a|jusqu au)\s+(\d)/g, '$1-$2')
               .replace(/\s*:\s*/g, ':').replace(/\s*-\s*/g, '-').replace(/\s+/g, ' ').trim();
    let m;
    if ((m = rest.match(/^(\d+):(\d+)(?:-(\d+))?/))) return { chapter: +m[1], v1: +m[2], v2: m[3] ? +m[3] : +m[2] };
    if ((m = rest.match(/^(\d+) (\d+)(?:-(\d+))?(?:\s|$)/))) return { chapter: +m[1], v1: +m[2], v2: m[3] ? +m[3] : +m[2] };
    if ((m = rest.match(/^(\d+)(?:\s|$)/))) return { chapter: +m[1], v1: null, v2: null };
    return null;
  }

  /** Référence tapée : "Proverbes 26:25", "Masese 26:25", "1 Co 13.4-7", "Jean 3 16". */
  function parseReference(text) {
    const s = ordinals(prep(text), false);
    for (const al of ALIASES) {
      if (s === al.a) return { id: al.id, chapter: 1, v1: null, v2: null };
      if (s.startsWith(al.a + ' ')) {
        const r = parseRest(s.slice(al.a.length + 1));
        if (r) return Object.assign({ id: al.id }, r);
      }
    }
    return null;
  }

  /* ---------- Reconnaissance vocale : nombres en toutes lettres ---------- */
  const UNITS = { zero: 0, un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9, dix: 10,
    onze: 11, douze: 12, treize: 13, quatorze: 14, quinze: 15, seize: 16, vingt: 20, vingts: 20, trente: 30, quarante: 40,
    cinquante: 50, soixante: 60 };
  function spokenNumbers(s) {
    const toks = s.split(/[\s-]+/), out = [];
    let i = 0;
    while (i < toks.length) {
      if (!(toks[i] in UNITS) && toks[i] !== 'cent' && toks[i] !== 'cents') { out.push(toks[i]); i++; continue; }
      let total = 0, prev = '', start = i;
      while (i < toks.length) {
        const t = toks[i];
        if (t === 'et' && i + 1 < toks.length && (toks[i + 1] in UNITS)) { i++; continue; }
        if (t === 'cent' || t === 'cents') { total = (total === 0 ? 1 : total) * 100; }
        else if (t in UNITS) {
          if ((t === 'vingt' || t === 'vingts') && prev === 'quatre') total += 76;
          else total += UNITS[t];
        } else break;
        prev = t; i++;
      }
      out.push(String(total));
    }
    return out.join(' ');
  }

  /** Texte dicté : "allons à Jean chapitre trois verset seize" → référence (ou null). */
  function parseSpoken(text) {
    let s = ordinals(prep(text.replace(/,/g, ' ')), true);
    s = spokenNumbers(s);
    s = s.replace(/\bdeux points\b/g, ' : ');
    let best = null;
    for (const al of ALIASES) {
      const re = new RegExp('(?:^|\\s)' + al.a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?=\\s|$)');
      const m = re.exec(s);
      if (!m) continue;
      const from = m.index + m[0].length;
      const r = parseRest(s.slice(from).trim());
      if (r && (!best || m.index < best.pos)) best = Object.assign({ id: al.id, pos: m.index }, r);
    }
    if (best) delete best.pos;
    return best;
  }

  global.BOOKS = BOOKS;
  global.BibleRef = { BOOKS, ALIASES, norm, prep, bookName, parseReference, parseSpoken, spokenNumbers };
})(window);
