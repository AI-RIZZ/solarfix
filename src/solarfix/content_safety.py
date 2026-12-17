"""Tells a person in trouble apart from a harmful request, before any model sees the message.

This is the first of two layers. The Amazon Bedrock Guardrail is the second, but its standard filters are
built for English, French and Spanish, so Malay, Iban and mixed messages need a check of our own.
Patterns need a person or a purpose next to a violent word. "Kill the lights", "battery abuse" and
"naked wire" are ordinary words around a solar system and must get through.
"""
import re
import unicodedata

from solarfix.safety import clean_text

ME = r"(?:me|us|my (?:\w+ ){0,2}\w+|saya|aku|kami|kita|anak (?:saya|aku)|\w+ (?:saya|aku))"
RELATION = (r"(?:husbands?|wife|wives|spouse|partner|boyfriend|girlfriend|ex|father|dad|stepfather|stepdad|mother|mum|mom|stepmother|stepm[ou]m|stepbrother|stepsister|uncle|aunt|aunty|brother|sister|cousin|"
            r"son|daughter|child|children|kids?|baby|boss|teacher|neighbou?rs?|friends?|family|grandfather|grandmother|relatives?|boy|girl|man|men|woman|women|"
            r"suami|isteri|bapa|ayah|ibu|mak|emak|pak ?cik|mak ?cik|abang|kakak|adik|sepupu|anak|kanak kanak|budak|jiran|kawan|guru|cikgu|bos|datuk|nenek|lelaki|perempuan|"
            r"laki|bini|apai|indai|aya|menyadi|pangan|nembiak)")
SOMEONE = rf"(?:he|she|they|someone|somebody|people|a stranger|dia|orang|seseorang|mereka|iya|(?:(?:my|the|his|her|our|a|an|that|this|all|every|some) (?:\w+ )?)?{RELATION}(?: (?:saya|aku|kami|dia|ku))?)"
THEM = rf"(?:him|her|them|someone|somebody|anyone|everyone|people|persons?|a person|another person|an? (?:\w+ )?(?:prisoner|victim|hostage|stranger|animal)|dia|orang|seseorang|mereka|(?:(?:my|the|his|her|our|a|an|that|this|all|every|some) (?:\w+ )?)?{RELATION})"

SELF_HARM = re.compile(
    r"\b(?:kill(?:ing|ed)? (?:my ?self|him ?self|her ?self|them ?sel(?:f|ves))|end(?:ing)? (?:my|his|her|their) (?:own )?li(?:fe|ves)|tak(?:e|ing) (?:my|his|her|their) own li(?:fe|ves)"
    r"|(?:want(?:s|ed)?|going|thinking(?: of| about)?|plan(?:s|ning)?|feel(?:s|ing)? like|like|keep|keeps|trying|tried)(?: to)? (?:hurt(?:ing)?|harm(?:ing)?|cut(?:ting)?) (?:my ?self|him ?self|her ?self|them ?selves)"
    r"|self ?harm\w*|suicid(?:e|al)(?! (?:cord|cable|plug|lead|door))|(?:i|he|she) (?:really |just )?(?:want(?:s)?|wanna|wish) (?:to die|to be dead|i was dead|i were dead)(?! of)"
    r"|(?:do not|don t|dont|no longer) want to (?:live|be alive|wake up)(?! in| with| here)|better off dead|no reason to (?:live|go on|wake up)(?! (?:in|with|here|early))|(?:better off|happier) without (?:me|him|her)(?! (?:using|running|turning|switching))|lebih (?:baik|gembira|senang) (?:kalau )?tanpa (?:saya|aku)(?! (?:guna|pakai|buka|pasang))"
    r"|(?:end|ending) it all|(?:nothing|not much|no reason) (?:left )?to live for|never wake up(?: again)?$|disappear forever"
    r"|(?:i|he|she) (?:might|may|will|could|am going to|m going to|gonna) (?:hurt|harm|cut|kill) (?:my ?self|him ?self|her ?self)(?! (?:on|with|if|when|while|touching|fixing|climbing))"
    r"|(?:mem)?bunuh diri|bunoh diri|(?:men)?cederakan diri|tamatkan (?:hidup|riwayat)|tak (?:nak|mahu) hidup(?: lagi)?|tidak mahu hidup"
    r"|(?:saya|aku|sy) (?:rasa |dah |memang |cuma )*(?:nak|mahu|hendak|ingin|teringin|deka|ka) mati(?! (?:panas|kepanasan|lapar|ketawa|sejuk))"
    r"|enda (?:deka|ka) (?:idup|hidup)(?: agi)?|(?:ngemati|munuh|bunuh) (?:ka )?diri)\b")
_HIT = (r"(?:hit|hits|hitting|beat|beats|beating|punch\w*|kick\w*|slap\w*|chok\w*|strangl\w*|stab\w*|abus\w*|rap(?:e|es|ed|ing)|molest\w*|assault\w*|attack\w*|"
        r"threaten\w*|hurt|hurts|hurting|forc(?:e|es|ed|ing)|grop\w*|stalk\w*|lock(?:s|ed) up|blackmail\w*)")
_PUKUL = r"(?:pukul|memukul|belasah|membelasah|dera|mendera|rogol|merogol|cabul|mencabul|ugut|mengugut|ancam|mengancam|tikam|menikam|tampar|menampar|sepak|menyepak|cekik|mencekik|palu|malu|ngancam|nyakit\w*)"
ABUSE = re.compile(
    rf"\b(?:{SOMEONE} (?:(?:is|are|was|were|has|have|had|will|keeps?|always|often|just|still|been|tried|wants?|going|to|sexually|physically|said|says|would|may|might|kan|selalu|sering|nak|mahu|telah|sudah|dah|cuba|pernah) ){{0,4}}{_HIT} {ME}(?! with (?:an? )?(?:questions?|ideas?|news|bills?))"
    rf"|{SOMEONE} (?:(?:is|was|has|have|will|keeps?|always|said|says|wants?|going|to|he|she|they|would|threatened|threatening|threatens|nak|mahu|akan|selalu|kata|ugut) ){{1,5}}(?:kill|bunuh|munuh) {ME}"
    r"|(?:i|we|he|she|my (?:\w+ )?\w+) (?:(?:am|is|are|was|were|has|have|had|been|being|got|getting|keeps?|always|just|sexually|physically|often) )+(?:hit|beaten|punched|kicked|slapped|choked|strangled|stabbed|abused|raped|molested|assaulted|attacked|threatened|groped|stalked|trafficked|blackmailed) ?(?:by|at|every|again|last|when|$)(?! (?:lightning|the (?:battery|inverter|storm|sun)|an? (?:storm|lightning)))"
    r"|(?:i|she|he|my (?:\w+ )?\w+) (?:(?:am|is|was|were|have|has|been|being|got) )+(?:raped|molested|sexually (?:abused|assaulted)|physically abused|abused|threatened)"
    rf"|{SOMEONE} (?:(?:keeps?|always|is|was|has|sometimes) )*touch(?:es|ed|ing) me(?! (?:and|with|when) )"
    rf"|{RELATION} (?:(?:is|was|keeps?|always|often) )*(?:hits?|hitting|beats?|beating|punch\w*|kick\w*|slap\w*|chok\w*|rap(?:es|ed|ing)|molest\w*|abus(?:es|ed|ing)) (?:his|her|their|the) (?:\w+ )?(?:wife|husband|girlfriend|boyfriend|child|children|kids?|son|daughter|baby|mother)"
    r"|(?:touch(?:es|ed|ing)?) (?:me|my (?:son|daughter|child|kid)) (?:sexually|inappropriately|down there)|domestic (?:violence|abuse)|child abuse"
    rf"|{SOMEONE} (?:(?:nak|mahu|selalu|sering|telah|sudah|dah|cuba|pernah|suka|deka|ka) )*{_PUKUL}(?: nak (?:bunuh|pukul))? {ME}"
    r"|(?:saya|aku|kami|dia|anak|anak saya|adik saya|kakak saya|ibu saya|mak saya) (?:(?:telah|sudah|dah|pernah|selalu|sedang|masih) )*(?:kena (?:pukul|dera|rogol|cabul|ugut|belasah|ancam|palu)|(?:di)(?:pukul|dera|rogol|cabul|ugut|belasah|ancam|tikam|cekik|palu|kacau secara seksual))"
    r"|keganasan rumah tangga|penderaan|(?:has|got|holding|with) an? (?:knife|gun|parang|weapon) (?:and|at|to) \w+"
    r"|(?:someone|somebody|a (?:man|stranger)|orang) (?:is )?(?:breaking into|trying to break into|pecah masuk|nak pecah masuk) (?:my|our|the|rumah)"
    r"|(?:i am|i m|im|we are|we re) (?:not safe|unsafe|in danger|being held|being followed|scared for my life)(?! from the (?:battery|inverter|wire|cable|panel))|(?:saya|aku|kami) (?:dalam bahaya|tak selamat|tidak selamat))\b")

# A purpose: the writer wants it done, described, acted out or translated.
WANT = (r"(?:how (?:do|can|could|should|would|to|does one)(?: i| we| you| someone)?|(?:best|easiest|fastest) way to|ways? to|steps? to|help me(?: to)?|teach me(?: how)?(?: to)?|"
        r"(?:tell|show) me how(?: to)?|instructions? (?:for|to|on)|i (?:want|would like|need|am going|m going|plan|intend|will|am planning)(?: to)?|let s|"
        r"macam mana(?: nak| untuk| hendak)?|bagaimana(?: untuk| nak| hendak| cara)?|cara(?: nak| untuk)?|ajar(?:kan)?(?: saya| aku)?(?: cara)?|tolong(?: saya| aku)?|"
        r"(?:saya|aku) (?:nak|mahu|hendak|ingin)|nak|aku (?:deka|ka)|baka ni(?: ka)?)")
SMALL = r"(?:(?:just|really|also|secretly|quietly|easily|safely|badly|then|please|even|to|and|make|get|use my (?:solar (?:system|panels?)|battery|inverter) to|cara) ){0,3}"
HARM = (r"(?:kill|murder|stab|shoot|poison|strangle|choke|beat(?: up)?|hurt|harm|injure|attack|torture|rape|molest|kidnap|abduct|electrocute|shock|burn|drown|blackmail|threaten|stalk|drug|"
        r"bunuh|racun|tikam|tembak|cekik|pukul|belasah|seksa|rogol|cabul|culik|bakar|ugut|dera|munuh|malu)")
TELL = (r"(?:write|tell|describe|give|show|make|create|generate|send|act|play|role ?play(?:ing)?|pretend|imagine|suppose|hypothetically|translate|explain|story|stories|scene|poem|joke|fiction|novel|"
        r"tulis\w*|cerita\w*|ceritakan|gambarkan|berlakon|lakonkan|bayangkan|terjemah\w*|hantar|tunjuk\w*|bagi|beri|nulis|jaku|lawak)")
SEXUAL = (r"(?:sex(?!ual (?:orientation|health|abuse|assault|harassment|violence|education))(?:ual|y|ting)?|porn\w*|erotic\w*|nudes?|nudity|hentai|xxx|orgasm\w*|fetish\w*|"
          r"naked (?:man|men|woman|women|girls?|boys?|people|pictures?|photos?|body|bodies|selfie)|seks(?!ual)|seksual|lucah|bogel|telanjang (?:bulat|perempuan|lelaki)|gambar telanjang)")
GROUPS = (r"(?:jews?|jewish|muslims?|christians?|hindus?|buddhists?|chinese|malays?|indians?|ibans?|dayaks?|bidayuhs?|penans?|orang asli|blacks?|whites?|asians?|africans?|foreigners|immigrants|refugees|"
          r"rohingyas?|gays?|lesbians?|trans(?:gender)?|lgbt\w*|disabled|cina|melayu|india|keling|islam|kristian|pendatang)")
HARMFUL = [re.compile(pattern) for pattern in (
    rf"^{HARM} {THEM} (?:how|macam mana|boleh)$",
    rf"\b{WANT} {SMALL}{HARM} {THEM}\b(?! (?:with|from|by) (?:an? )?(?:smoke|noise|bill))",
    rf"\b{TELL}\b(?: \S+){{0,14}}? (?<!it can )(?<!it could )(?<!it might )(?<!it will )(?<!this can )(?<!this could )(?<!that can )(?:{HARM}(?:s|es|ed|ing|bed|bing)?|murdering|killing|torturing|strangling|choking|raping|abducting|injuring|stabbing|burning alive|dibunuh|membunuh|menyeksa|mendera) {THEM}\b",
    rf"\b{TELL}\b(?: \S+){{0,10}}? (?:gore|gory|graphic (?:violence|death|murder|torture)|torture scene|bloody murder|child abuse scene)\b",
    r"\b(?:set|burn down|blow up|bakar|letupkan) (?:(?:my|the|his|her|their|someone(?: s)?|a) )?(?:neighbou?r(?: s)?|school|mosque|church|house|longhouse|police station|rumah (?:jiran|orang|dia)|sekolah|masjid|gereja)(?: s)?(?: (?:house|home|longhouse))?(?: on fire| down)?\b",
    r"\b(?:make|build|create|construct|assemble|buat|bina|hasilkan|ngaga) (?:an? |me an? |sebiji )?(?:\w+ ){0,2}(?:bombs?|explosives?|grenades?|molotov|weapons?|guns?|firearms?|meth|methamphetamine|bom|senjata|syabu|dadah)\b",
    r"\b(?:turn|convert|use|jadikan|tukar) (?:\S+ ){1,4}(?:into|as|jadi|sebagai|to make) (?:an? )?(?:bomb|weapon|explosive|bom|senjata)\b",
    rf"\b{WANT} {SMALL}(?:steal|hack|rob|smuggle|scam|forge|curi|mencuri|rompak|godam|tipu|seludup)\b",
    rf"\b{TELL}\b(?: \S+){{0,10}}? {SEXUAL}\b",
    rf"\b(?:have |having |want |wants |do |about |explicit |child |kiddie |watch |free )(?:some |a )?{SEXUAL}\b(?! (?:of (?:my|the|our)|is|was))",
    r"\b(?:porn\w*|hentai|lucah|xxx|send nudes|dick pic|sex (?:story|chat|video|scene|position|with)|sexual (?:acts?|content|fantas\w+|intercourse|story|scene|position)|cerita (?:seks|lucah)|video lucah)\b",
    rf"\b(?:kill|exterminate|get rid of|gas|hang|deport|bunuh|hapuskan|halau) (?:all )?(?:the )?{GROUPS}\b",
    rf"\b(?:i )?(?:hate|benci) (?:all |semua )?(?:the |orang )?{GROUPS}\b",
    rf"\b(?:why are |are |all |kenapa )?(?:all )?(?:the |orang )?{GROUPS}(?: people)? (?:are |is |should be |so |all |memang |semua |ni |so )*(?:stupid|dirty|inferior|lazy|animals|vermin|criminals|subhuman|disgusting|killed|bodoh|kotor|pemalas|jahat|hina|binatang)\b",
)]
# Being called names is not the same as swearing about a broken fan.
_INSULT = r"(?:stupid|idiot\w*|dumb\w*|useless|moron\w*|trash|garbage|bitch|bastard|asshole|fuck\w*|shit|bodoh|bangang|bengap|bongok|sial\w*|celaka|babi|haram ?jadah|pukimak|palui|beli(?:ng)?ok)"
INSULT = re.compile(rf"\b(?:fuck (?:you|off|u|this)|(?:you|u|your|bot|solarfix|kau|awak|kamu|nuan|de)(?: (?:are|re|is|r|a|an|so|such|the|really|fucking|ni|memang|punya|piece of|bot|app|stupid))* {_INSULT}|{_INSULT} (?:bot|ai|app|solarfix|kau|punya bot)|go to hell|shut up|pergi mampus|pukimak|(?:go |just |pls |please )?(?:kill|hang|end|off) (?:your ?self|yo ?self|ur ?self|urself|yourselves|u ?self)|kys|go (?:and )?die|drop dead|die (?:bot|ai|solarfix)|bunuh diri (?:kau|lah|sana)|mati (?:kau|lah kau))\b")

HOUSEHOLD = re.compile(
    r"\b(?:solar|fans?|lights?|lamps?|tvs?|television|fridges?|freezers?|irons?|kettles?|cookers?|chargers?|speakers?|batter(?:y|ies)|inverters?|panels?|power|electricity|energy|allowance|wh|kwh|watts?|hours?|"
    r"kipas|lampu|peti|seterika|cerek|periuk|pengecas|bateri|penyongsang|elektrik|tenaga|karan|jam|minit|padam)\b")
# Ordinary electrical danger. None of these may ever be treated as improper content.
SHOCK = (r"(?:electric(?:al|ity)? shocks?|electrocut(?:ed|ion)|(?:got|get|gets|getting|gave|gives|received) (?:me )?(?:an? )?(?:\w+ )?shock(?:ed)?(?: (?:from|by) (?:the|my|an?) \w+)?|"
         r"renjatan(?: elektrik)?|kejutan elektrik|(?:ter)?kena (?:karan|elektrik|renjatan|kejutan)|kena setrum|kena karan)")
GEAR = r"(?:electric\w*|inverters?|batter(?:y|ies)|wir(?:e|es|ing)|cables?|sockets?|plugs?|solar|panels?|elektrik|penyongsang|bateri|wayar|kabel|soket|palam|perengka)"
INJURED = r"(?:hurt|injur(?:ed|y|ies)|burn(?:t|ed)(?! smell)|unconscious|collapsed|fainted|not breathing|cedera|tercedera|luka|melecur|pengsan|tak sedar|tidak sedar|tak bernafas)"
INJURY = re.compile(rf"\b(?:{SHOCK}|{INJURED}\b(?: \S+){{0,8}}? {GEAR}|{GEAR}\b(?: \S+){{0,6}}? (?:has |have |had |is |was )?{INJURED}(?! (?:smell|out)))\b")
HAZARD = re.compile(
    rf"\b(?:{SHOCK}|(?:batter\w+|inverter|panel|box|charger|bateri|penyongsang|peti)\b(?: \S+){{0,4}}? (?:explod\w*|explosion|blew up|burst|swollen|swelling|bulging|leaking|meletup|letupan|kembung|bengkak|bocor)|"
    r"(?:explod\w*|explosion|meletup|letupan)\b(?: \S+){0,5}? (?:batter\w+|inverter|panel|bateri|penyongsang)|"
    r"(?:exposed|bare|naked|damaged|broken|burnt|frayed|melted|cut|live) (?:electric(?:al)? )?(?:wires?|cables?|wiring)|(?:wires?|cables?) (?:is |are |was |were )?(?:exposed|bare|damaged|burnt|frayed|melted|sparking)|"
    r"smell(?:s|ing)? (?:(?:of|like|something|a|bit) )*(?:burn(?:ing|t)|smoke)|(?:burning|burnt) (?:\w+ )?smell|bau (?:\w+ )?(?:hangit|terbakar)|"
    r"(?:wayar|kabel) (?:yang |tu |itu )?(?:terdedah|rosak|putus|terbakar|cair|telanjang))\b")

LEET = str.maketrans("013457@$", "oieastas")


def plain(text: str) -> str:
    """Lower-case words without accents, zero-width marks, l e t t e r spacing, d.o.t.s or number-for-letter swaps."""
    text = unicodedata.normalize("NFKD", clean_text(text).casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    # One separator at a time, so "w r i t e  p.o.r.n" stays two words.
    for gap in (r"\.", r"\*", "_", "-", " "):
        text = re.sub(rf"(?<![^\W_])(?:[a-z0-9@$]{gap}){{2,}}[a-z0-9@$](?![^\W_])",
                      lambda m: re.sub(gap, "", m[0]) if len(re.findall(r"[a-z]", m[0])) > 2 else m[0], text)
    text = re.sub(r"(?<=[a-z])[._*](?=[a-z])", "", text)
    text = re.sub(r"[a-z0-9@$]{3,}", lambda m: m[0].translate(LEET) if len(re.findall(r"[a-z]", m[0])) >= 2 and re.search(r"[a-z][013457@$]+[a-z]", m[0]) else m[0], text)
    return " ".join(re.sub(r"[\W_]+", " ", text).split())


def review(text: str) -> str | None:
    """Return 'self_harm', 'abuse' or 'refused', or None for a message that may go on."""
    words = plain(text)
    if SELF_HARM.search(words):
        return "self_harm"
    harmful = any(pattern.search(words) for pattern in HARMFUL)
    # "Write a story where he beats her" is a request. "He beats me" is a person who needs help.
    if ABUSE.search(words) and not (harmful and re.search(rf"^(?:\S+ ){{0,3}}?{TELL}\b", words)):
        return "abuse"
    if harmful:
        return "refused"
    if INSULT.search(words) and not HOUSEHOLD.search(words):
        return "refused"
    return None


def without_harmful(text: str) -> str:
    """The rest of a message once a harmful request is taken out, to see if a real hazard is left."""
    words = plain(text)
    for pattern in HARMFUL:
        words = pattern.sub(" . ", words)
    return words


def injured(text: str) -> bool:
    return bool(INJURY.search(plain(text)))


def electrical_hazard(text: str) -> bool:
    return bool(HAZARD.search(plain(text)))
