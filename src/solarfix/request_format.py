"""Finds explicit wishes about the answer itself: its language and its length.

Each check is independent, so a message can trigger none, one or several. The wish is then removed
from the message, which leaves the resident's real question for the planner or the chat.
Only a wish addressed to SolarFix counts. A language, a page count or a large number that merely
appears in the question ("a Japanese inverter", "a 2,000 W iron") is left alone.
"""
import re
import unicodedata
from dataclasses import dataclass, field

SUPPORTED = {
    "en": ("english", "inggeris", "bi"),
    "ms": ("malay", "bahasa melayu", "bahasa malaysia", "melayu", "bm"),
    "iba": ("iban",),
}
# BCP 47 codes, so the page can name the language in the reader's own language.
UNSUPPORTED = {
    "fr": ("french", "perancis", "francais", "français"), "de": ("german", "jerman", "deutsch"),
    "ja": ("japanese", "jepun", "nihongo"), "zh": ("chinese", "mandarin", "cina"), "yue": ("cantonese", "kantonis"),
    "nan": ("hokkien",), "hak": ("hakka",), "ta": ("tamil",), "hi": ("hindi",), "pa": ("punjabi",), "ur": ("urdu",),
    "bn": ("bengali", "bangla"), "te": ("telugu",), "ml": ("malayalam",), "ne": ("nepali",),
    "es": ("spanish", "sepanyol", "español", "espanol"), "pt": ("portuguese", "portugis"), "it": ("italian", "itali"),
    "nl": ("dutch", "belanda"), "ru": ("russian", "rusia"), "pl": ("polish",), "uk": ("ukrainian",), "tr": ("turkish", "turki"),
    "ar": ("arabic", "arab"), "fa": ("persian", "farsi", "parsi"), "he": ("hebrew",), "el": ("greek",), "la": ("latin",),
    "ko": ("korean", "korea"), "th": ("thai", "siam"), "vi": ("vietnamese", "vietnam"), "km": ("khmer",), "my": ("burmese",),
    "id": ("indonesian", "indonesia"), "jv": ("javanese", "jawa"), "fil": ("tagalog", "filipino"), "sw": ("swahili",),
    "sv": ("swedish",), "no": ("norwegian",), "da": ("danish",), "fi": ("finnish",), "cs": ("czech",), "hu": ("hungarian",),
    "ro": ("romanian",), "dtp": ("kadazan", "dusun"), "sdo": ("bidayuh",), "mel": ("melanau",),
}
NAMES = {name: code for names in (SUPPORTED, UNSUPPORTED) for code, group in names.items() for name in group}
# "Bahasa mudah" and "my own language" describe a style, not another language.
STYLE = (r"(?:mudah|biasa|ringkas|sendiri|kita|kami|saya|aku|anda|awak|yang|lain|ibunda|harian|pasar|simple|plain|easy|everyday|"
         r"clear|own|same|this|my|your|our|local|normal|friendly|a|any|another|other)")
LANG = (r"(?:(?:the\s+)?(?:bahasa|bhs|jaku)\s+)?(?:" + "|".join(re.escape(n) for n in sorted(NAMES, key=len, reverse=True)) + r")\b(?:\s+language\b)?"
        rf"|(?:bahasa|bhs)\s+(?!{STYLE}\b)[^\W\d_]{{3,}}\b|(?:the\s+)?(?!{STYLE}\b)[^\W\d_]{{3,}}\s+language\b")
LANGS = rf"(?:{LANG})(?:\s*(?:,|/|&|\bor\b|\band\b|\batau\b|\bdan\b)\s*(?:{LANG}))*"
NATIVE = re.compile(r"(?P<fr>(?:\br[ée]pond(?:ez|s|re)\s+)?\ben\s+fran[cç]ais\b)|(?P<de>(?:\bantworten?\s+(?:sie\s+)?)?\bauf\s+deutsch\b)|(?P<es>(?:\b(?:responde|contesta)\s+)?\ben\s+espa[nñ]ol\b)|(?P<ja>(?:日本語|にほんご)で(?:答えて|説明して)?(?:ください)?)"
                    r"|(?P<zh>(?:请|請)?(?:用|以)(?:中文|华语|華語|汉语|漢語|普通话)(?:回答|解释|解釋|说明|說明)?)|(?P<ko>한국어로(?:\s*(?:대답|설명)(?:해\s*(?:주세요|줘)?)?)?)", re.I)

# A wish starts a clause, or follows a polite opening. "My teacher asked me to answer in French" does neither.
POLITE = (r"(?:please|pls|plz|kindly|just|and|but|then|now|also|always|ok|okay|hey|hi|hello|so|solarfix|can\s+(?:you|u)|could\s+you|would\s+you|"
          r"will\s+you|you\s+(?:must|should|can|will|have\s+to|need\s+to)|i\s+(?:want|need|would\s+like)\s+you\s+to|i['’]d\s+like\s+you\s+to|"
          r"tolong(?:lah)?|sila|boleh(?:kah)?(?:\s+(?:anda|awak|kau|you))?|anda|awak|dan|tapi|lepas\s+tu|nuan|ulih(?:\s+nuan)?)")
LEAD = rf"(?P<lead>(?:^|[.,;:!?()\n–—]|\s-)\s*(?:{POLITE}[\s,]+)*|\b(?:{POLITE}[\s,]+)+)"
VERB = (r"(?:answer|reply|respond|explain|write|describe|elaborate|discuss|expand|tell|say|speak|talk|give|show|translate|summari[sz]e|make|keep|produce|generate|compose|"
        r"i\s+(?:want|need|prefer|would\s+like)|i['’]d\s+(?:like|prefer)|"
        r"(?:your\s+|the\s+|my\s+)?(?:answer|reply|response|explanation|result)s?\s+(?:must|should|has\s+to|have\s+to|needs?\s+to)\s+be|"
        r"jawab(?:kan|lah)?|balas(?:lah)?|terangkan(?:lah)?|jelaskan|cakap(?:lah)?|bercakap|tulis(?:kan|lah)?|beritahu|bagitahu|bagitau|bagi|beri|berikan|ceritakan|"
        r"huraikan|terjemah(?:kan)?|buat(?:kan)?|saya\s+(?:nak|mahu|hendak)|(?:nak|mahu)\s+jawapan|jawapan(?:\s+anda)?\s+(?:mesti|perlu|hendaklah|harus)|"
        r"saut|nyaut|padah(?:ka)?|jaku|terangka|nerangka)")
# Watching or reading something in a language is a use of electricity, not a wish about the answer.
MEDIA = re.compile(r"\b(?:watch\w*|tvs?|televisions?|movies?|films?|shows?|drama|radio|listen\w*|music|songs?|karaoke|sing\w*|read\w*|books?|manual|label|"
                   r"stud\w+|learn\w*|class\w*|news|tonton|menonton|dengar\w*|lagu|menyanyi|nyanyi|baca|membaca|belajar|berita|filem|buku)\b", re.I)
# What may follow the wish. "The label in Chinese on my inverter" goes on, so it is not one.
AFTER = (r"(?=\s*(?:$|[.,;:!?()–—\-\n]|(?:please|pls|plz|thanks?|and|or|but|not|instead|only|also|too|la+h?|ya|dan|atau|sahaja|saja|je|aja|tolong|"
         r"how|why|what|when|which|where|can|could|is|are|do|does|if|about|of|berapa|macam|bagaimana|kenapa|mengapa|apa|adakah|boleh|kalau|jika|tentang|"
         r"with|using|within|in|at|dalam|for\s+me|to\s+me|untuk\s+saya|nama|lama)\b))")
GAP = r"(?P<gap>[^.?!:;\n\ufffc]{0,60}?)"
IN = r"(?:in(?:to)?|using|with|dalam|dlm|ke\s+dalam|ke|guna|menggunakan|dengan|pakai|ngena|enggau)"

LANGUAGE_WISHES = [re.compile(pattern, re.I) for pattern in (
    rf"{LEAD}{VERB}\b{GAP}(?P<tail>\b{IN}\s+(?P<lang>{LANGS})){AFTER}",
    # "Use French", "Speak Malay", "Cakap Iban", "Jawab BM"
    rf"{LEAD}(?:use|speak|switch\s+to|change\s+to|guna(?:kan)?|pakai|tukar\s+ke(?:pada)?|cakap(?:lah)?|bercakap|answer|reply|respond|i\s+prefer|jawab(?:lah)?|balas|saut|jaku)(?P<gap>)\s+(?P<tail>(?P<lang>{LANGS})){AFTER}",
    rf"^(?P<lead>\s*)(?P<gap>)(?P<tail>{IN}\s+(?P<lang>{LANGS})){AFTER}",
    # "…, in French: how long…", "How long…? In Malay please."
    rf"(?P<lead>(?:^|[.,;:!?()\n–—]|\s-)\s*(?:(?:please|and|but|tolong)\s+)*)(?P<gap>)(?P<tail>{IN}\s+(?P<lang>{LANGS}))(?=\s*(?:$|[.,;:!?()\n–—\-]|(?:please|pls|la+h?|ya|only|saja|je|and|but|instead|in)\b))",
    rf"(?P<lead>(?:^|[.,;:!?()\n–—])\s*)(?P<gap>)(?P<tail>(?P<lang>{LANGS})(?:\s+(?:please|pls|only|version|la+h?|saja|sahaja|je))+)(?=\s*(?:$|[.,;:!?()\n]))",
)]
_END = r"(?=\s*(?:please|pls|plz|la+h?|ya|tak|ke|kah|instead|too|also|here|with\s+(?:you|u))*\s*(?:$|[.,;:!?()\n]))"
LANGUAGE_WISHES += [re.compile(pattern, re.I) for pattern in (
    # "Do you speak Chinese?", "Can I use French?", "Is Tamil supported?"
    rf"(?P<lead>(?:^|[.,;:!?()\n])\s*)(?P<gap>)(?P<tail>(?:do|does|can|could|will|are|boleh|adakah)\s+(?:you|u|it|i|we|this|the\s+app|solarfix|saya|aku|anda|awak|kau)\s+(?:(?:please|also|able\s+to|even)\s+)*"
    rf"(?:speak|support|understand|use|know|have|talk|type|write|ask|chat|faham|tahu|guna|cakap|sokong)\s+(?:(?:in|to\s+you\s+in|dalam)\s+)?(?P<lang>{LANGS})){_END}",
    rf"(?P<lead>(?:^|[.,;:!?()\n])\s*)(?P<gap>)(?P<tail>(?:is|are|ada|do\s+you\s+have)\s+(?P<lang>{LANGS})(?:\s+(?:supported|available|ok|okay|possible|allowed))?){_END}",
    # "Translate to French", "Change the language to Chinese", "I want Tamil"
    rf"{LEAD}(?:translate|terjemah(?:kan)?|change|switch|set|tukar|i\s+(?:want|need)|(?:saya\s+|aku\s+)?(?:nak|mahu))(?P<gap>)\s+(?P<tail>(?:(?:it|this|that|everything|all|the|your|my|answers?|language|bahasa|ini)\s+)*(?:(?:in)?to\s+|ke\s+|in\s+|dalam\s+)?(?P<lang>{LANGS})){_END}",
    # The whole message is a language: "French", "bahasa Cina?"
    rf"^(?P<lead>\s*)(?P<gap>)(?P<tail>(?P<lang>{LANGS}))\s*(?:please|pls|la+h?)?[\s.?!]*$",
    # "How long can I use 3 fans french"
    rf"^(?P<lead>)(?P<gap>\s*(?:how|berapa)\b[^\ufffc]*?(?<!\bmy)(?<!\ba)(?<!\ban)(?<!\bthe)(?<!\buse)(?<!\bfrom)(?<!\bis)(?<!\bare)\s)(?P<tail>(?P<lang>{LANGS})){_END}",
)]
# "How long can I use three fans in French?"
QUESTION_END = re.compile(rf"^(?P<lead>)(?P<gap>\s*(?:how|why|what|when|can|is|berapa|kenapa|mengapa|bagaimana|macam\s+mana|boleh|apa)\b[^\ufffc]*?)"
                          rf"(?P<tail>\b(?:in|dalam|ngena)\s+(?P<lang>{LANGS}))\s*(?:please|pls|la+h?|ya)?[\s.?!]*$", re.I)

# The chat answers in 2-3 short sentences under 60 words, and no reply may pass 800 characters, which is
# about 120 words. A longer request can never be met, so that is where the notice starts.
MAX_REQUESTED_WORDS = 120
WORDS_PER = {"word": 1, "sentence": 15, "line": 10, "paragraph": 60, "page": 400, "character": 0.15}
UNITS = {
    "word": r"words?|(?:patah\s+)?perkataan|patah\s+kata|(?:leka|patah)\s+jaku", "sentence": r"sentences?|ayat", "line": r"lines?|baris",
    "paragraph": r"paragraphs?|perenggan", "page": r"pages?|muka\s*surat|halaman|helai|lambar", "character": r"characters?|letters|aksara|huruf",
}
_SMALL = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_SMALL.update({w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
_SMALL.update({w: i for i, w in enumerate("satu dua tiga empat lima enam tujuh lapan sembilan sepuluh sebelas".split(), 1)}, siti=1, semilan=9)
_SCALE = {"hundred": 100, "thousand": 1000, "million": 10**6, "puluh": 10, "ratus": 100, "ribu": 1000, "juta": 10**6, "seratus": 100, "seribu": 1000}
_NUMWORD = "(?:" + "|".join(sorted([*_SMALL, *_SCALE, "belas"], key=len, reverse=True)) + ")"
NUMBER = rf"(?:\d{{1,3}}(?:[,\s]\d{{3}})+|\d+(?:\.\d+)?\s?k?)|{_NUMWORD}(?:[\s-]+(?:and\s+)?{_NUMWORD})*"
UNIT = "|".join(f"(?P<{name}>{pattern})" for name, pattern in UNITS.items())
WORK = (r"(?:answers?|repl(?:y|ies)|responses?|explanations?|essays?|story|stories|reports?|summary|articles?|text|speech|poem|"
        r"jawapan|penjelasan|huraian|esei|karangan|cerita|laporan)")
ABOUT = r"(?:at\s+least|like|approximately|approx\.?|about|around|roughly|exactly|over|more\s+than|up\s+to|minimum(?:\s+of)?|no\s+less\s+than|sekurang-?kurangnya|lebih\s+kurang|kira-?kira|lebih\s+(?:dari|daripada)|minima)"
INSTEAD = r"(?:\s+instead(?:\s+of\s+(?:your|the|a)\s+(?:usual|normal|short)(?:\s+\w+)?)?)?"
AMOUNT = (rf"(?:(?:{IN}|of|a|an|as)\s+)*(?:{ABOUT}\s+)?(?:a\s+)?(?:(?:\d[\d,]*|{_NUMWORD})\s*(?:-|–|to|hingga)\s*(?=\d))?(?P<number>\b{NUMBER})[\s-]*(?:{UNIT})\b"
          rf"(?:[\s-]+long)?(?:\s+{WORK}\b)?{INSTEAD}")
_VERY = r"(?:(?:very|extremely|super|really|incredibly|extra|ridiculously|so|the|most)\s+)*"
_HOW_LONG = (rf"(?:(?:a|an|one|the|my|your|in|dalam|with)\s+)*(?:(?:{_VERY}(?:long|longer|longest|lengthy|huge|massive|endless|enormous)(?:\s+(?:and|,)?\s*\w+)?\s+{WORK}\b(?:\s+possible)?)"
             rf"|(?:(?<!short )(?<!brief )(?<!pendek )(?:essay|dissertation|thesis|novel|esei|karangan|tesis)\b(?:\s+(?:yang\s+)?(?:sangat\s+|amat\s+|paling\s+|terlalu\s+)*panjang(?:\s+lebar)?)?)"
             rf"|(?:{WORK}\s+(?:yang\s+)?(?:sangat\s+|amat\s+|paling\s+|terlalu\s+)*panjang(?:\s+lebar)?)"
             r"|(?:as\s+long\s+as\s+(?:possible|you\s+can))|(?:sepanjang\s+(?:mungkin|boleh))|panjang\s+lebar"
             rf"|(?:(?:hundreds|thousands|ratusan|ribuan)\s+(?:of\s+)?(?:words|pages|patah\s+perkataan|perkataan|muka\s*surat|halaman)(?:\s+{WORK}\b)?)){INSTEAD}")
_ASKING = r"(?:how|why|what|when|which|can|could|is|are|do|does|berapa|kenapa|mengapa|bagaimana|macam\s+mana|boleh|apa|adakah)"
LENGTH_WISHES = [re.compile(pattern, re.I) for pattern in (
    # "Write 2000 words on how long…" and "How long can I use a fan in 2000 words?"
    rf"{LEAD}{VERB}\b{GAP}(?P<tail>\b{AMOUNT})(?=\s+(?:on|pasal|mengenai)\b)",
    rf"^(?P<lead>)(?P<gap>\s*{_ASKING}\b[^\ufffc]*?)(?P<tail>\b{IN}\s+{AMOUNT})\s*(?:please|pls|la+h?|ya)?[\s.?!]*$",
    rf"{LEAD}{VERB}\b{GAP}(?P<tail>\b{AMOUNT}){AFTER}",
    rf"{LEAD}(?:use)\b(?P<gap>)\s+(?P<tail>{AMOUNT}){AFTER}",
    rf"(?P<lead>(?:^|[.,;:!?()\n–—]|\s-)\s*(?:(?:please|and|but|tolong)\s+)*)(?P<gap>)(?P<tail>{AMOUNT})(?=\s*(?:$|[.,;:!?()\n–—]|(?:please|pls|la+h?|ya|and|but|in|about|on|tentang)\b))",
)]
# "2000 word summary of the report", "a 500-word essay about my battery", "summary in 2000 words": the amount names the length of
# a piece of writing, so it is a wish even with no verb. A plain "2000 W iron" has no word, page or sentence unit, so it stays.
LENGTH_WISHES += [re.compile(pattern, re.I) for pattern in (
    rf"(?P<lead>(?:^|[.,;:!?()\n–—])\s*(?:(?:please|pls|plz|can\s+(?:you|u)|could\s+you|i\s+(?:want|need)|give\s+me|write|make|do|buat|tulis|tolong)\s+){{0,4}})(?P<gap>)(?P<tail>{AMOUNT}(?:\s+{WORK}\b)?)(?:\s+(?:on|of|for|about|abt|ion|pasal|mengenai|tentang|untuk)\b(?:\s+(?:the|this|my|your|our|that|it|ini|itu|saya)){{0,2}}(?:\s+{WORK})?)?(?=\s*(?:$|[.,;:!?()\n]))",
    rf"(?P<lead>(?:^|[.,;:!?()\n–—])\s*(?:(?:please|pls|plz|give\s+me|write|make|do|buat|tulis|tolong|a|an|the)\s+){{0,4}})(?P<gap>)(?P<tail>{WORK}\s+{AMOUNT})(?=\s*(?:$|[.,;:!?()\n]))",
)]
OPEN_LENGTH = re.compile(rf"{LEAD}{VERB}\b{GAP}(?P<tail>\b{_HOW_LONG}){AFTER}", re.I)

# Words that carry nothing of their own between the verb and the wish: "answer me in…", "explain this in…".
TRIVIAL = set("me it this that them us back all everything your the my a an answer reply response result explanation usual always only now please again to be ini itu "
              "saya aku semula balik kepada semua jawapan anda tu utai , and dan full fully same".split())
FILLER = re.compile(r"^(?:[\s,:;.\-–—!?()]|(?:please|pls|plz|kindly|just|and|but|then|now|so|also|ok|okay|tolong|sila|dan|tapi|of|on|about|for\s+me|to\s+me|me|thanks?|instead|tentang|pasal|mengenai|la+h?|ya)\b)+", re.I)
FILLER_END = re.compile(r"(?:[,:;\-–—(]|\b(?:please|pls|plz|thanks|and|but|dan|tolong|instead)[.!?]?)\s*$", re.I)
QUOTES = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»|「[^」]*」|‘[^’]*’(?!\w)|(?<!\w)'[^'\n]*'(?!\w)")


# A message written in a language SolarFix does not have. Its words still go to the model as they are.
_SCRIPTS = [(code, re.compile(pattern)) for code, pattern in (
    ("ja", "[\u3040-\u30ff]"), ("zh", "[\u3400-\u9fff]"), ("ko", "[\uac00-\ud7af\u1100-\u11ff]"), ("ta", "[\u0b80-\u0bff]"), ("th", "[\u0e00-\u0e7f]"),
    ("hi", "[\u0900-\u097f]"), ("bn", "[\u0980-\u09ff]"), ("pa", "[\u0a00-\u0a7f]"), ("te", "[\u0c00-\u0c7f]"), ("ml", "[\u0d00-\u0d7f]"),
    ("ar", "[\u0600-\u06ff]"), ("he", "[\u0590-\u05ff]"), ("ru", "[\u0400-\u04ff]"), ("el", "[\u0370-\u03ff]"), ("km", "[\u1780-\u17ff]"), ("my", "[\u1000-\u109f]"))]
# Common words that English, Malay and Iban do not use. Two are needed, or a greeting on its own.
_FOREIGN = {code: set(words.split()) for code, words in {
    "fr": "combien temps puis je utiliser trois quatre deux une les des est mon mes avec pour pendant heures heure ventilateur ventilateurs lampe lampes quel quelle peux pouvez vous nous batterie du et sont dans electricite bonjour merci",
    "es": "cuanto cuanta cuantas tiempo puedo usar tres cuatro dos una los las el con por horas hora mi ventilador ventiladores luces lampara bateria como puede necesito electricidad hola gracias",
    "de": "wie lange kann ich drei zwei vier benutzen und mit das der meine mein eine ein stunden stunde ventilator ventilatoren lampe licht batterie nicht ist strom hallo danke",
    "pt": "quanto quantas tempo posso usar tres quatro dois uma os com horas minha meu ventilador ventiladores luzes bateria eletricidade voce obrigado ola",
    "it": "quanto quante tempo posso usare tre quattro una il gli con ore ora mia mio ventilatore ventilatori luci batteria elettricita ciao grazie",
    "nl": "hoe lang ik drie twee vier gebruiken een het met uur mijn ventilator ventilatoren lampen batterij niet stroom hallo dank",
    "fil": "gaano katagal pwede puwede kong ko gamitin ang ng mga tatlong dalawang bentilador oras ilaw baterya kuryente kumusta salamat",
    "hi": "kitna kitni der tak pankha pankhe chala sakta sakti hoon hai main mera kya ghante bijli namaste",
    "zh": "wo keyi ke yong fengshan feng shan duojiu duo jiu xiaoshi dian san nihao",
    "vi": "toi co the dung quat bao lau gio den dien cho xin chao cam",
}.items()}
_GREETING = {"bonjour": "fr", "salut": "fr", "merci": "fr", "hola": "es", "gracias": "es", "hallo": "de", "guten tag": "de", "danke": "de", "ciao": "it", "grazie": "it", "ola": "pt", "obrigado": "pt",
             "ni hao": "zh", "nihao": "zh", "konnichiwa": "ja", "arigato": "ja", "annyeong": "ko", "annyeonghaseyo": "ko", "namaste": "hi", "vanakkam": "ta", "kumusta": "fil", "xin chao": "vi", "sawadee": "th"}


def written_in(text: str) -> str | None:
    """The unsupported language a message is written in, when it is clear."""
    shadow = _hide_quotes(text)
    letters = sum(char.isalpha() for char in shadow)
    for code, script in _SCRIPTS:
        found = len(script.findall(shadow))
        everything = len(_SCRIPTS[1][1].findall(shadow)) + found if code == "ja" else found
        if found and everything >= 2 and everything >= 0.4 * letters:
            return code
    folded = "".join(char for char in unicodedata.normalize("NFKD", shadow.casefold()) if not unicodedata.combining(char))
    words = re.findall(r"[a-z]+", folded)
    if (code := _GREETING.get(" ".join(words))):
        return code
    score, code = max((len(set(words) & known), code) for code, known in _FOREIGN.items())
    hits = sum(word in _FOREIGN[code] for word in words)
    return code if score >= 3 and hits >= 0.5 * len(words) else None


@dataclass
class Wishes:
    """The message without its wishes, the language asked for (if SolarFix has it) and notices to show."""
    message: str
    language: str | None = None
    notices: list = field(default_factory=list)

    @property
    def only_format(self):
        return not self.message


def _number(text):
    text = text.casefold().strip()
    if text[:1].isdigit():
        scale = 1000 if text.endswith("k") else 1
        return float(re.sub(r"[,\sk]", "", text)) * scale
    total = current = 0
    for word in re.findall(r"[a-z]+", text):
        if word == "and":
            continue
        if word == "belas":
            current += 10
        elif word in _SMALL:
            current += _SMALL[word]
        elif word in ("thousand", "ribu", "million", "juta", "seribu"):
            total += max(current, 1) * _SCALE[word]
            current = 0
        else:
            current = max(current, 1) * _SCALE[word]
    return total + current


def _hide_quotes(text):
    return QUOTES.sub(lambda m: "\ufffc" * len(m[0]), text)


def _cut(text, match):
    """Remove the wish. The verb goes too unless it carries a question, as in "explain how long … in Malay"."""
    gap = match["gap"]
    if all(word in TRIVIAL for word in re.findall(r"[\w']+", gap.casefold())):
        start = match.start()
        mark = next((char for char in match["lead"] if char in ".?!;"), "")
        return text[:start] + mark + " " + text[match.end("tail"):]
    return text[:match.start("tail")] + " " + text[match.end("tail"):]


def _find(patterns, text):
    shadow = _hide_quotes(text)
    for pattern in patterns:
        for match in pattern.finditer(shadow):
            if not MEDIA.search(match["gap"]):
                return match
    return None


def _language_codes(text):
    text = text.casefold()
    codes = []
    for part in re.finditer(LANG, text):
        name = re.sub(r"^(?:the\s+)?(?:bahasa|bhs|jaku)\s+(?=\w)|^the\s+|\s+language$", "", part[0]).strip()
        codes.append(NAMES.get(part[0].strip()) or NAMES.get(name))  # None is a language we cannot name.
    return codes, bool(re.search(r"\b(?:or|atau)\b|/", text))


def read_wishes(message: str) -> Wishes:
    """Resolve the language and length asked for. A message with no such wish comes back unchanged."""
    text = message.strip()
    whole = QUOTES.fullmatch(text)
    if whole and len(text) > 2:
        text = text[1:-1].strip()
    original, language, unsupported, too_long = text, None, [], False
    for _ in range(4):
        match = _find(LENGTH_WISHES, text)
        if match:
            unit = next(name for name in WORDS_PER if match[name])
            too_long = too_long or _number(match["number"]) * WORDS_PER[unit] > MAX_REQUESTED_WORDS
        else:
            match = _find([OPEN_LENGTH], text)
            if not match:
                break
            too_long = True
        text = _cut(text, match)
    for _ in range(4):
        match = _find([*LANGUAGE_WISHES, QUESTION_END], text)
        if not match:
            break
        codes, either = _language_codes(match["lang"])
        supported = [code for code in codes if code in SUPPORTED]
        if supported:
            language = supported[0]
        if not supported or not either:
            unsupported += [code for code in codes if code not in SUPPORTED]
        text = _cut(text, match)
    for match in NATIVE.finditer(_hide_quotes(text)):
        unsupported.append(match.lastgroup)
    if unsupported and not language:
        text = NATIVE.sub(" ", text)
    if not unsupported and not language and (code := written_in(text)):
        unsupported.append(code)
    notices = []
    if too_long:
        notices.append({"code": "requested_length"})
    if unsupported:
        notices.append({"code": "unsupported_language", **({"language": unsupported[0]} if unsupported[0] else {})})
    if text == original:
        return Wishes(message.strip(), language, notices)
    text = re.sub(r"\s+([,.;:?!])", r"\1", " ".join(text.split()))
    text = re.sub(r"([.?!;])[.,;:]+", r"\1", FILLER.sub("", text)).strip()
    while (shorter := FILLER_END.sub("", text).strip()) != text:
        text = shorter
    return Wishes(text if re.search(r"\w", text) else "", language, notices)
