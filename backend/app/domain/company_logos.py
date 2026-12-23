"""Où chercher le logo d'un titre, d'une crypto ou d'une société connue, par ordre de préférence.

Une source est un couple (service, identifiant public) ; l'adresse est construite par `integrations/company_logos.py`.
Un nom qui ne correspond à aucune société connue ne donne aucune source : le libellé d'un marchand ne sort jamais.
"""
import re
import unicodedata

LogoSource = tuple[str, str]  # ("symbol" | "isin" | "coin" | "coin_alt" | "favicon", identifiant)

_TICKER = re.compile(r"^[A-Z0-9^][A-Z0-9.=\-]{0,19}$")
_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{10}$")
_CRYPTO_PAIR = re.compile(r"^([A-Z0-9]{2,10})-(EUR|USD|USDT|USDC|GBP|CHF|BTC|ETH)$")

# Fragment du nom, sans accent → symbole du titre
_COMPANIES = {
    "apple": "AAPL", "microsoft": "MSFT", "nvidia": "NVDA", "amazon": "AMZN", "alphabet": "GOOGL",
    "google": "GOOGL", "meta": "META", "tesla": "TSLA", "broadcom": "AVGO", "tsmc": "TSM", "taiwan": "TSM",
    "asml": "ASML", "eli lilly": "LLY", "berkshire": "BRK-B", "jpmorgan": "JPM", "novo nordisk": "NOVO-B.CO",
    "cisco": "CSCO", "sap": "SAP", "siemens": "SIE.DE", "allianz": "ALV.DE", "nestle": "NESN.SW",
    "roche": "ROG.SW", "novartis": "NOVN.SW", "astrazeneca": "AZN.L", "shell": "SHEL.L",
    "toyota": "TM", "samsung": "005930.KS", "alibaba": "BABA", "tencent": "0700.HK", "lvmh": "MC.PA",
    "totalenergies": "TTE.PA", "total": "TTE.PA", "sanofi": "SAN.PA", "schneider": "SU.PA",
    "air liquide": "AI.PA", "bnp": "BNP.PA", "axa": "CS.PA", "thales": "HO.PA", "airbus": "AIR.PA",
    "hermes": "RMS.PA", "l'oreal": "OR.PA", "vinci": "DG.PA",
    "danone": "BN.PA", "safran": "SAF.PA", "kering": "KER.PA", "stellantis": "STLAP.PA",
    "essilorluxottica": "EL.PA", "capgemini": "CAP.PA", "pernod ricard": "RI.PA", "saint-gobain": "SGO.PA",
    "engie": "ENGI.PA", "credit agricole": "ACA.PA", "societe generale": "GLE.PA",
    "orange": "ORA.PA", "michelin": "ML.PA", "carrefour": "CA.PA",
    "veolia": "VIE.PA", "legrand": "LR.PA", "publicis": "PUB.PA", "renault": "RNO.PA",
}

# Nom usuel d'une crypto → symbole
_COINS = {
    "bitcoin": "btc", "ethereum": "eth", "ether": "eth", "solana": "sol", "ripple": "xrp", "cardano": "ada",
    "dogecoin": "doge", "litecoin": "ltc", "polkadot": "dot", "chainlink": "link", "avalanche": "avax",
    "tether": "usdt", "usd coin": "usdc", "polygon": "matic", "stellar": "xlm", "monero": "xmr",
    "cosmos": "atom", "tron": "trx", "toncoin": "ton", "shiba": "shib",
}

# Émetteurs de fonds : fragments du ticker ou du nom → logo de l'émetteur, avant celui du fonds
_ISSUERS: list[tuple[tuple[str, ...], list[LogoSource]]] = [
    (("ishare", "ishares", "wpea"),
     [("symbol", "EUNL.DE"), ("symbol", "BLK")]),
    (("axa", "0p0001hi7f"),
     [("symbol", "CS.PA"), ("favicon", "axa.fr")]),
    (("amundi", "lyxor", "ais-", "ais ", "ahyq", "cw8", "panx", "c40", "meud", "paeem"),
     [("symbol", "AMUN.PA"), ("symbol", "CW8.PA")]),
    (("bnp", "easyetf", "parvest", "ese"),
     [("symbol", "BNP.PA"), ("symbol", "ESE.PA")]),
    (("vanguard",),
     [("symbol", "VOO"), ("symbol", "VTI")]),
    (("xtrackers", "xtracker", "dws"),
     [("symbol", "DWS.DE")]),
    (("spdr", "state street"),
     [("symbol", "STT")]),
    (("invesco",),
     [("symbol", "IVZ")]),
    (("carmignac", "0p00000g01", "0p00000g02"),
     [("favicon", "carmignac.com")]),
    (("comgest", "0p00000k6a"),
     [("favicon", "comgest.com")]),
    (("blackrock",),
     [("symbol", "BLK")]),
]


def _coin(ticker: str, name: str) -> str | None:
    pair = _CRYPTO_PAIR.match(ticker)
    if pair:
        return pair.group(1).lower()
    text = name.strip().lower()
    return next((symbol for key, symbol in _COINS.items() if text == key or text.startswith(f"{key} ")), None)


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def logo_candidates(ticker: str, name: str, isin: str) -> list[LogoSource]:
    symbol = ticker.strip().upper()
    text = _plain(f"{ticker} {name}")
    found: list[LogoSource] = []
    for keywords, sources in _ISSUERS:
        if any(keyword in text for keyword in keywords):
            found += sources
    coin = _coin(symbol, name)
    if coin:
        found += [("coin", coin), ("coin_alt", coin)]
    code = isin.strip().upper() or symbol
    if _ISIN.match(code):
        found.append(("isin", code))
    if _TICKER.match(symbol) and not symbol.startswith("0P"):  # 0P… : code Morningstar, inconnu des services de logos
        found.append(("symbol", symbol))
        if "." in symbol:
            found.append(("symbol", symbol.split(".")[0]))
    found += [("symbol", known) for key, known in _COMPANIES.items() if key in text]
    return list(dict.fromkeys(found))
