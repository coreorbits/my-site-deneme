"""Kaynaklar, ülkeler, aktarım matrisi, olay sözlüğü. Davranışı değiştirmek için önce buraya bak."""

FOCUS = {"TR": "Türkiye", "US": "ABD"}

DOMAINS = {
    "fx": "Kur ve enflasyon",
    "markets": "Finansal piyasalar",
    "geo": "Jeopolitik ve güvenlik",
    "pol": "İç siyaset",
    "energy": "Enerji ve emtia",
    "trade": "Ticaret ve yaptırımlar",
    "disaster": "Doğal afet ve sağlık",
    "cyber": "Siber ve altyapı",
}

# Bileşen ağırlıkları: V yapısal kırılganlık, P biriken baskı, M gözlenen stres, E doğrulanmış olay
WEIGHTS = {"V": 0.30, "P": 0.35, "M": 0.20, "E": 0.15}
WEIGHTS_SHOCK = {"V": 0.15, "P": 0.20, "M": 0.20, "E": 0.45}
SHOCK_DOMAINS = {"geo", "pol", "disaster", "cyber"}
COMPONENT_NAMES = {"V": "Yapısal kırılganlık", "P": "Biriken baskı", "M": "Gözlenen stres", "E": "Doğrulanmış olay"}

# (giriş, çıkış) eşikleri
LEVELS = [("izle", 35, 27), ("uyari", 55, 45), ("kritik", 75, 63)]
LEVEL_NAMES = {"sakin": "Sakin", "izle": "İzle", "uyari": "Uyarı", "kritik": "Kritik"}

# ---------------------------------------------------------------- piyasalar (Yahoo grafik ucu)
TICKERS = {
    "USDTRY": ("USDTRY=X", "Dolar/TL"), "EURTRY": ("EURTRY=X", "Euro/TL"),
    "XU100": ("XU100.IS", "BIST 100"), "XBANK": ("XBANK.IS", "BIST Banka"),
    "TUR": ("TUR", "Türkiye ETF (ABD)"), "EEM": ("EEM", "Gelişen piyasalar ETF"),
    "SPX": ("^GSPC", "S&P 500"), "NDX": ("^IXIC", "Nasdaq"), "KRE": ("KRE", "ABD bölgesel bankalar"),
    "SPY": ("SPY", "S&P 500 ETF"), "VIX": ("^VIX", "VIX korku endeksi"), "VIX3M": ("^VIX3M", "VIX 3 ay"),
    "MOVE": ("^MOVE", "MOVE tahvil oynaklığı"), "OVX": ("^OVX", "Petrol oynaklığı"),
    "DXY": ("DX-Y.NYB", "Dolar endeksi"), "US10Y": ("^TNX", "ABD 10 yıllık faiz"),
    "HYG": ("HYG", "ABD yüksek getirili tahvil"), "IEF": ("IEF", "ABD 7-10 yıl tahvil"),
    "BRENT": ("BZ=F", "Brent petrol"), "TTF": ("TTF=F", "Avrupa doğal gaz"), "NATGAS": ("NG=F", "ABD doğal gaz"),
    "GOLD": ("GC=F", "Altın"), "COPPER": ("HG=F", "Bakır"), "WHEAT": ("ZW=F", "Buğday"),
    "USDCNY": ("CNY=X", "Dolar/Yuan"), "USDJPY": ("JPY=X", "Dolar/Yen"), "BTC": ("BTC-USD", "Bitcoin"),
}
BOARD = ["USDTRY", "EURTRY", "XU100", "TUR", "SPX", "NDX", "VIX", "US10Y", "DXY", "BRENT", "TTF", "GOLD", "BTC", "USDCNY"]

FRED = {
    "T10Y3M": "10 yıl - 3 ay faiz farkı", "T10YIE": "10 yıllık enflasyon beklentisi", "ICSA": "Haftalık işsizlik başvuruları",
    "NFCI": "Chicago Fed finansal koşullar", "STLFSI4": "St. Louis finansal stres", "SAHMREALTIME": "Sahm kuralı",
    "CPIAUCSL": "ABD tüketici fiyatları", "USEPUINDXD": "ABD politika belirsizliği", "EPUTRADE": "Ticaret politikası belirsizliği",
    "TURLOLITOAASTSAM": "Türkiye öncü gösterge (OECD)", "TRESEGTRM052N": "Türkiye rezervleri (altın hariç)",
}

# ---------------------------------------------------------------- haber
# (kimlik, ad, url, varsayılan ülke, resmî mi)
FEEDS = [
    ("aa", "Anadolu Ajansı", "https://www.aa.com.tr/tr/rss/default?cat=guncel", "TR", False),
    ("aa_eko", "AA Ekonomi", "https://www.aa.com.tr/tr/rss/default?cat=ekonomi", "TR", False),
    ("aa_dunya", "AA Dünya", "https://www.aa.com.tr/tr/rss/default?cat=dunya", None, False),
    ("trt", "TRT Haber", "https://www.trthaber.com/sondakika.rss", "TR", False),
    ("ntv", "NTV", "https://www.ntv.com.tr/son-dakika.rss", "TR", False),
    ("ntv_eko", "NTV Ekonomi", "https://www.ntv.com.tr/ekonomi.rss", "TR", False),
    ("bht", "Bloomberg HT", "https://www.bloomberght.com/rss", "TR", False),
    ("sozcu", "Sözcü", "https://www.sozcu.com.tr/feeds-son-dakika", "TR", False),
    ("cumhuriyet", "Cumhuriyet", "https://www.cumhuriyet.com.tr/rss/son_dakika.xml", "TR", False),
    ("sabah_en", "Daily Sabah", "https://www.dailysabah.com/rssFeed/10", None, False),
    ("bbc_tr", "BBC Türkçe", "https://feeds.bbci.co.uk/turkce/rss.xml", None, False),
    ("dw_tr", "DW Türkçe", "https://rss.dw.com/xml/rss-tur-all", None, False),
    ("bbc", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", None, False),
    ("guardian", "The Guardian", "https://www.theguardian.com/world/rss", None, False),
    ("nyt", "New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", None, False),
    ("npr", "NPR", "https://feeds.npr.org/1001/rss.xml", "US", False),
    ("politico", "Politico", "https://rss.politico.com/politics-news.xml", "US", False),
    ("cnbc", "CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "US", False),
    ("cnbc_eco", "CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "US", False),
    ("mw", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "US", False),
    ("aljazeera", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", None, False),
    ("iranintl", "Iran International", "https://www.iranintl.com/en/feed", "IR", False),
    ("scmp", "South China Morning Post", "https://www.scmp.com/rss/91/feed", None, False),
    ("oilprice", "OilPrice", "https://oilprice.com/rss/main", None, False),
    ("crisisgroup", "Crisis Group", "https://www.crisisgroup.org/rss.xml", None, False),
    ("fed", "Fed", "https://www.federalreserve.gov/feeds/press_all.xml", "US", True),
    ("ecb", "Avrupa Merkez Bankası", "https://www.ecb.europa.eu/rss/press.html", "EU", True),
    ("tcmb", "TCMB", "https://www.tcmb.gov.tr/wps/wcm/connect/tr/tcmb+tr/bottom+menu/diger/rss/basin+duyurulari", "TR", True),
    ("whitehouse", "Beyaz Saray", "https://www.whitehouse.gov/presidential-actions/feed/", "US", True),
    ("wardept", "ABD Savunma", "https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?max=10&ContentType=1&Site=945", "US", True),
]

# Google News taramaları: (dil, sorgu)
GNEWS = [
    ("tr", "dolar OR lira OR \"Merkez Bankası\" OR enflasyon"), ("tr", "borsa OR BIST OR banka OR iflas OR temerrüt"),
    ("tr", "yaptırım OR \"gümrük vergisi\" OR ihracat yasağı"), ("tr", "füze OR saldırı OR sınır OR operasyon Türkiye"),
    ("tr", "\"erken seçim\" OR kayyum OR gözaltı OR istifa OR protesto"), ("tr", "siber saldırı OR elektrik kesintisi OR erişim sorunu"),
    ("tr", "doğalgaz OR petrol OR akaryakıt OR \"boru hattı\""), ("tr", "sel OR yangın OR fırtına OR salgın Türkiye"),
    ("en", "Turkey lira OR Turkey economy OR Turkish central bank"), ("en", "Turkey Syria OR Turkey Israel OR Turkey Greece OR Turkey Russia"),
    ("en", "Federal Reserve OR Treasury yields OR recession"), ("en", "stocks selloff OR bank failure OR credit downgrade OR default"),
    ("en", "tariffs OR sanctions OR export controls"), ("en", "Iran OR Hormuz OR \"Red Sea\" missile OR strike OR attack"),
    ("en", "Russia Ukraine escalation OR NATO"), ("en", "Taiwan OR \"South China Sea\" military"),
    ("en", "government shutdown OR impeachment OR \"state of emergency\" United States"), ("en", "cyberattack OR outage OR blackout"),
    ("en", "OPEC OR \"oil prices\" OR pipeline OR LNG"), ("en", "hurricane OR wildfire OR outbreak OR flood emergency"),
    ("en", "troops deployed OR mobilization OR embassy evacuation OR airspace closed"), ("en", "North Korea OR Venezuela military"),
]

COUNTRIES = {
    "TR": ("Türkiye", r"türkiye|turkey|turkish|türk\b|\btürk |ankara|istanbul|erdoğan|erdogan|\btcmb\b|\bbist\b|\btl\b|\blira"),
    "US": ("ABD", r"\babd\b|\bu\.?s\.?\b(?! open)|united states|amerika|american|washington|white house|beyaz saray|trump|pentagon|\bfed\b|federal reserve|wall street|congress|senate"),
    "RU": ("Rusya", r"rusya|\brus\b|russia|kremlin|moskova|moscow|putin"),
    "UA": ("Ukrayna", r"ukrayna|ukraine|ukrainian|kiev|kyiv|zelenski|zelensky"),
    "IR": ("İran", r"\biran|tahran|tehran|hürmüz|hormuz|\birgc\b"),
    "IL": ("İsrail", r"israil|israel|netanyahu|gazze|gaza|tel aviv"),
    "SY": ("Suriye", r"suriye|syria|şam\b|damascus|halep|aleppo"),
    "IQ": ("Irak", r"\birak|\biraq|bağdat|baghdad|erbil|kerkük"),
    "LB": ("Lübnan", r"lübnan|lebanon|hizbullah|hezbollah|beyrut|beirut"),
    "YE": ("Yemen", r"yemen|husi|houthi|kızıldeniz|red sea"),
    "GR": ("Yunanistan/Kıbrıs", r"yunanistan|greece|greek|atina|athens|kıbrıs|cyprus|\bege\b|aegean"),
    "EU": ("AB/Almanya", r"\bavrupa|\beurope(an)?\b|\bab\b|\beu\b|european union|almanya|germany|berlin|\becb\b|euro ?zone|fransa|france|brüksel|brussels"),
    "GB": ("Birleşik Krallık", r"ingiltere|britain|\buk\b|london|londra"),
    "CN": ("Çin", r"\bçin\b|çin'|china|chinese|beijing|pekin|xi jinping"),
    "TW": ("Tayvan", r"tayvan|taiwan|taipei"),
    "JP": ("Japonya", r"japonya|japan|tokyo|\bboj\b"),
    "KP": ("Kuzey Kore", r"kuzey kore|north korea|pyongyang|kim jong"),
    "GULF": ("Körfez/OPEC", r"suudi|saudi|\bbae\b|\buae\b|katar|qatar|\bopec|kuveyt|kuwait|riyad|riyadh"),
    "AZ": ("Azerbaycan", r"azerbaycan|azerbaijan|bakü|baku"),
    "AM": ("Ermenistan", r"ermenistan|armenia|erivan|yerevan"),
    "MX": ("Meksika", r"meksika|mexico"), "CA": ("Kanada", r"kanada|canada|canadian"),
    "CU": ("Küba", r"\bküba|\bcuba|havana"), "PK": ("Pakistan/Hindistan", r"pakistan|hindistan|\bindia\b|\bindian\b|new delhi|islamabad"),
    "AF": ("Afganistan", r"afganistan|afghan|taliban"), "EG": ("Mısır", r"\bmısır'|\bmısır\b(?! (?:un|yağ|ekmek))|egypt|cairo|kahire"), "KR": ("Güney Kore", r"güney kore|south korea|seoul"),
    "VE": ("Venezuela", r"venezuela|maduro|caracas"), "LY": ("Libya", r"libya|trablus|tripoli"),
    # Listede ayrı izlenmeyen ülkeler: olay kaynağın ülkesine yazılmasın diye tanınır, maruziyeti "uzak" kabul edilir
    "XX": ("Diğer ülkeler", r"belçika|belgium|belgian|hollanda|netherlands|dutch|ispanya|spain|spanish|portekiz|portugal|italya|ital(y|ian)|polonya|poland|polish|romanya|romania|macaristan|hungar|"
           r"bulgaristan|bulgaria|sırbistan|serbia|kosova|kosovo|bosna|bosnia|avusturya\b|austria\b|isviçre|switzerland|swiss|isveç|swed(en|ish)|norveç|norw(ay|egian)|finlandiya|finland|danimarka|denmark|"
           r"brezilya|brazil|arjantin|argentin|kolombiya|colombia|\bşili\b|\bchile|\bperu|ekvador|ecuador|bolivya|bolivia|haiti|panama|avustralya|australia|yeni zelanda|new zealand|endonezya|indonesia|"
           r"filipinler|philippin|vietnam|tayland|thailand|malezya|malaysia|myanmar|bangladeş|bangladesh|sri lanka|nepal|nijerya|nigeria|\bmali\b(?= (?:army|ordusu|junta))|\bnijer\b|\bniger\b|sudan|somali|etiyopya|ethiopia|"
           r"kenya|kongo|congo|güney afrika|south africa|cezayir|algeria|tunus|tunisia|\bfas\b|morocco|ürdün|jordan|kazakistan|kazakh|özbekistan|uzbek|gürcistan|tbilisi|moldova|belarus|irlanda|ireland|iskoçya|scotland"),
}

# Aktarım matrisi: olay yaşanan ülke -> odak ülkenin alanı -> maruziyet (1 doğrudan, .75 ana kanal, .4 ikincil, .15 uzak)
EXPOSURE = {
    "TR": {
        "US": dict(markets=.75, fx=.75, trade=.75, geo=.4, energy=.4, pol=.15, cyber=.4), "RU": dict(energy=.75, geo=.75, trade=.4, cyber=.4, fx=.4),
        "UA": dict(geo=.4, energy=.4), "IR": dict(geo=.75, energy=.75, trade=.4, fx=.4, markets=.4), "IQ": dict(geo=.75, energy=.4, trade=.4),
        "SY": dict(geo=.75), "IL": dict(geo=.75, trade=.15, energy=.4), "LB": dict(geo=.4), "YE": dict(geo=.15, energy=.4, trade=.4),
        "GR": dict(geo=.75), "EU": dict(trade=.75, fx=.4, markets=.4, pol=.15), "GB": dict(trade=.4, markets=.4), "CN": dict(trade=.4, markets=.4),
        "GULF": dict(energy=.75, fx=.4, markets=.4, geo=.4), "AZ": dict(energy=.75, geo=.4), "AM": dict(geo=.4), "LY": dict(geo=.4, energy=.15), "JP": dict(markets=.4),
    },
    "US": {
        "CN": dict(trade=.75, geo=.75, markets=.75, cyber=.75), "TW": dict(geo=.75, markets=.75, trade=.75), "RU": dict(geo=.75, energy=.4, cyber=.75),
        "UA": dict(geo=.4, energy=.15), "IR": dict(geo=.75, energy=.75, cyber=.4, markets=.4), "IL": dict(geo=.75), "GULF": dict(energy=.75, geo=.4, markets=.4),
        "YE": dict(geo=.4, energy=.4, trade=.4), "MX": dict(trade=.75, geo=.15), "CA": dict(trade=.75, energy=.4), "JP": dict(markets=.75, fx=.4, trade=.4),
        "EU": dict(trade=.75, markets=.4, fx=.4), "GB": dict(markets=.4, trade=.4), "VE": dict(energy=.4, geo=.4), "CU": dict(geo=.75, pol=.4), "KR": dict(geo=.4, markets=.4), "PK": dict(geo=.4), "KP": dict(geo=.75, cyber=.4),
        "TR": dict(geo=.4, markets=.15, trade=.15), "SY": dict(geo=.4), "IQ": dict(geo=.4, energy=.4), "LB": dict(geo=.4),
    },
}
REMOTE = 0.15

# Olay sözlüğü: kimlik, ad, alanlar, etki, yarı ömür (saat), bileşen (E olay / P öncü baskı), desen
EVENT_TYPES = [
    ("war", "Savaş / işgal başlangıcı", ["geo"], 1.0, 72, "E", r"declares? war|declaration of war|savaş ilan|full-scale invasion|invasion (begins|of)|işgal (başla|girişim)|kara harekat[ıi] başla|ground (invasion|offensive) (begins|launched)"),
    ("strike", "Askerî saldırı", ["geo"], .75, 72, "E", r"air ?strikes?|missile (attack|strike|barrage)|ballistic missile|drone (attack|strike)s?|(launch|carr)\w* (strikes|attack)|strikes? (on|in|against|target)|bombard|füze (saldır|fırlat|ateşle)|hava saldırı|(iha|siha|dron\w*) saldırı|bombala(dı|nd|mas|yar|mak)|vurdu\b.*(üs|füze|hedef)"),
    ("buildup", "Askerî yığınak / tehdit", ["geo"], .45, 72, "P", r"troops? (deploy|mass|to)|deploys? (troops|warship|carrier|forces)|aircraft carrier|mobili[sz]ation|ultimatum|embassy (evacuat|clos)|evacuat\w+ (embassy|citizens|staff)|airspace clos|threaten\w* (to )?(attack|strike|retaliat)|retaliat|yığınak|seferberlik|ültimatom|büyükelçili\w+ (tahliye|kapat)|hava sahası\w* kapat|misilleme|sınıra (asker|tank)|teyakkuz|alarm seviyesi|nuclear (test|threat)|nükleer tehdit"),
    ("terror", "Terör saldırısı", ["geo"], .75, 48, "E", r"terror(ist)? attack|suicide bomb|mass shooting|car bomb|terör saldırı|bombalı saldırı|intihar saldırı|canlı bomba"),
    ("sanction", "Yaptırım / gümrük vergisi", ["trade"], .45, 336, "E", r"(new|impos\w*|announc\w*|expand\w*|slap\w*|rais\w*|hik\w*|threaten\w*|additional|fresh) (\w+ ){0,3}(sanctions?|tariffs?)|tariffs? (hike|increase|take effect|on)|export (controls?|ban|curbs)|trade war|embargo|yeni yaptırım|yaptırım (karar|uygula|listesi|paketi|tehdi)|ek gümrük vergi|gümrük vergisi\w* (art|yüksel|getir)|ihracat (yasa|kısıt)|ticaret savaş|ambargo"),
    ("cb", "Merkez bankası sürprizi", ["fx", "markets"], .6, 72, "E", r"emergency (rate|meeting)|surprise (rate|hike|cut)|unexpected(ly)? (rais|hik|cut|hold)\w*|fx intervention|currency intervention|olağanüstü (toplantı|ppk)|sürpriz faiz|(merkez bankası|tcmb) (başkanı )?(görevden|istifa)|döviz(e)? müdahale|zorunlu karşılık\w* (art|yüksel)"),
    ("fxstress", "Kur baskısı", ["fx"], .6, 48, "E", r"(lira|currency) (\w+ ){0,3}(plung|crash|tumbl|record low|slump|all-time low)|devaluation|capital controls?|currency crisis|(lira|tl)\w* (\w+ ){0,3}(sert düş|değer kayb|tarihi dip)|devalüasyon|kur (şoku|krizi|atağı)|(?<!milyar )(?<!milyon )(?<!bin )(dolar|euro)(/tl|\w* kur\w*|'\w+|)( \w+){0,2} (rekor|tarihi zirve)|sermaye kontrol"),
    ("inflation", "Enflasyon baskısı", ["fx"], .35, 96, "P", r"inflation (surg|jump|accelerat|hotter|spik|unexpectedly ris|heats)|hot(ter)? (cpi|inflation)|enflasyon\w*( \w+){0,2} (sıçra|beklentilerin üzerinde|hızlan|yeniden yüksel)|(elektrik|doğal ?gaz|akaryakıt|benzin|motorin)\w*( \w+){0,2} zam\b"),
    ("bank", "Banka / kredi stresi", ["markets"], .75, 96, "E", r"bank (run|failure|collapse)|(sovereign|debt|loan) default|defaults on|bankruptcy filings|credit (crunch|crisis)|liquidity crisis|temerrüt|bankaya el kon|tmsf\w* (devr|el koy)|likidite krizi|kredi krizi"),
    ("rating", "Kredi notu / görünüm düşüşü", ["markets", "fx"], .45, 168, "E", r"(moody'?s|fitch|s&p|dbrs)\b.*(downgrad|cuts?|negative outlook)|downgrad\w+ .*(credit rating|sovereign)|kredi notu\w* (düş|indir)|not(u|unu) (düşür|indir)"),
    ("crash", "Sert piyasa düşüşü", ["markets"], .6, 48, "E", r"(stocks?|shares|markets?|wall street|nasdaq|dow|s&p 500)\b.{0,40}(plung|crash|tumbl|sell-?off|rout|worst day)|circuit breaker|market meltdown|devre kesici|borsa\w*( \w+){0,3} (çakıl|sert düş|çök)|bist\w*( \w+){0,3} (sert düş|çakıl)"),
    ("jobs", "İşsizlik / durgunluk sinyali", ["markets"], .35, 120, "P", r"mass layoffs|recession (fears|risk|warning|looms|odds)|slides? into recession|jobless claims (jump|surg)|payrolls (shrink|plunge|unexpectedly)|resesyon (risk|endişe|korku|uyarı)|toplu işten çıkar"),
    ("polcrisis", "Siyasi kriz", ["pol"], .75, 96, "E", r"\bcoup\b|martial law|state of emergency|(president|trump) impeached|articles of impeachment|impeachment (trial|vote)|assassinat\w+ (attempt|of)|government (collapses|falls)|constitutional crisis|insurrection act|darbe girişim|olağanüstü hal ilan|sıkıyönetim|suikast|kayy[uı]m ata|hükümet düş"),
    ("polpress", "Siyasi gerilim", ["pol"], .4, 96, "P", r"impeachment|snap election|early election|no-confidence|(government|federal) shutdown|debt ceiling|resign(s|ation)\b|fires? (the )?(fed|secretary|director|chair)|erken seçim|gensoru|(belediye|genel) başkan\w*( \w+){0,3} (gözaltı|tutuklan)|parti\w* kapatma|bakan\w*( \w+){0,2} istifa|görevden al"),
    ("unrest", "Protesto / grev", ["pol"], .4, 72, "E", r"mass protests?|riots?\b|protests? (erupt|spread|turn|sweep)|general strike|national guard|kitlesel (protesto|eylem)|protesto\w* (yayıl|büyü|müdahale)|genel grev|polis müdahale"),
    ("energy", "Enerji arz kesintisi", ["energy"], .75, 96, "E", r"(pipeline|refinery|oil (field|tanker|terminal)|gas (field|plant)|lng)\b.{0,40}(explo|attack|fire|halt|shut|hit|disrupt|seiz)|(strait of )?hormuz.{0,40}(clos|block|shut|attack|seiz)|(clos|block)\w*.{0,20}hormuz|(boru hattı|rafineri|petrol tanker|doğalgaz tesis)\w*.{0,40}(patla|saldır|yangın|durdu|kapat|vurul)|hürmüz.{0,30}(kapat|kapan|saldır)|gas supply cut|gaz akışı\w* (dur|kes)"),
    ("oil", "Petrol / emtia baskısı", ["energy"], .4, 72, "P", r"oil (prices? )?(surg|jump|soar|spike|ralli)\w*|opec\+?.{0,30}(cut|slash|curb)|crude (surg|jump|soar)|petrol\w*( fiyat\w*)?( \w+){0,2} (fırla|sıçra|sert yüksel)|opec.{0,30}(kısıntı|kesinti)|energy crisis|enerji krizi"),
    ("cyber", "Siber saldırı", ["cyber"], .55, 72, "E", r"cyber ?-?attack|ransomware|(massive|major) (data )?breach|hack(ed|ers) .{0,40}(grid|bank|hospital|government|agency|infrastructure)|siber saldırı|fidye yazılım|veri(ler)? sızd|veri sızıntı"),
    ("outage", "Altyapı kesintisi", ["cyber"], .5, 24, "E", r"(massive|major|widespread|nationwide|global) (\w+ )?(outage|blackout)|power grid (fail|collapse|emergency)|internet (shutdown|outage)|ülke genelinde elektrik kesinti|elektrik\w* kesil\w* (il|ülke)|bant genişliği|erişim engeli getiril|(cloudflare|aws|azure) (outage|down)"),
    ("hazard", "Sel / yangın / fırtına", ["disaster"], .45, 48, "E", r"(major|deadly|catastrophic|devastating) (flood|wildfire|storm|hurricane|tornado)\w*|(flood|wildfire|hurricane|tornado)\w* (kill|emergency)|hurricane \w+ (makes landfall|strengthens)|sel felaket|sel\w* (can ald|vurdu)|orman yangın\w*( \w+){0,3} (sürüyor|büyü|tahliye|kontrol)|kırmızı (kod|alarm)|afet bölgesi"),
    ("health", "Salgın", ["disaster"], .55, 168, "E", r"(new|deadly|major) outbreak|pandemic (fears|threat|declar)|public health emergency|human-to-human|salgın (uyarı|ilan|alarm|başla)|karantina"),
]

RELIEF = r"avert\w* .{0,30}shutdown|shutdown (averted|ends)|shutdown avert|ceasefire (deal|agree|begins|holds|reached)|peace (deal|agreement) (reached|signed)|truce (reached|begins|agreed)|sanctions? (lifted|relief|eased)|de-?escalat|tariffs? (cut|paus|suspend|lower)|ateşkes (sağlan|yürürlü|ilan|anlaş)|barış anlaşma\w* imzala|yaptırım\w* (kaldır|hafiflet)|kredi notu\w* (yüksel|artır)|rating upgrade|upgrad\w+ .*(rating|turkey)"
EXCLUDE = r"\bgrip\b|\brsv\b|flu season|bitcoin|kripto|(workers?|unions?|teachers?|nurses|pilots?|rail|port|dock\w*|doctors?|writers?|actors?)\b.{0,25}\bstrikes?|strike (ballot|vote|pay)|lightning strike|sigorta süreci|tazminat|\bfilm|movie|\bdizi|season|episode|sezon|futbol|football|soccer|\bnfl\b|\bnba\b|\bmaç|\bgol\b|süper lig|galatasaray|fenerbahçe|beşiktaş|trabzonspor|premier league|chess|satranç|yıl ?dönüm|anniversary|years? (ago|after|since)|yıl önce|anma tören|commemorat|remember(ing|s)|tarihte bugün|history of|obituary|video game|\boyun\b|novel\b|museum|müze|horoscope|burç|tatbikat|drill\b|exercise|simulation|hearthstone|review:|recipe|yemek tarif|\btarifi\b|quiz|crossword|podcast|heart attack|kalp krizi|panic attack|köpek saldırı|dog attack|shark attack|bıçaklı saldırı"
HEDGE = r"iddia|öne sürül|reportedly|allegedly|rumou?r|could\b|\bmay\b|might\b|\bif\b|olabilir|\?|bekliyor|raporu:|gün:|analiz|analysis|opinion|yorum|explain|what (to|we) know|why |how |nedir|warns? of|fears? of|köşe yazısı|says he would|editorial"

# Seyahat uyarıları (ABD Dışişleri) -> komşu çevrenin yapısal güvenlik kırılganlığı
NEIGHBOR_WEIGHT = {
    "TR": {"Syria": 1, "Iraq": 1, "Iran": 1, "Greece": .7, "Bulgaria": .4, "Georgia": .5, "Armenia": .5, "Azerbaijan": .5, "Russia": .9, "Ukraine": .8, "Israel": .8, "Lebanon": .6},
    "US": {"Mexico": 1, "Canada": 1, "Russia": .7, "China": .8, "Taiwan": .7, "Iran": .7, "Israel": .6, "Ukraine": .5, "Venezuela": .6, "Haiti": .3, "Cuba": .3, "North Korea": .5},
}

# Manifold (oyun paralı tahmin topluluğu) aramaları
MANIFOLD_TERMS = ["Turkey", "Erdogan", "US recession", "Federal Reserve", "Iran", "Taiwan", "Russia Ukraine ceasefire", "NATO", "Israel", "tariffs", "oil price", "government shutdown"]
