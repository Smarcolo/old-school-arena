"""Carte stampate per la prima volta in Arabian Nights (per City in a Bottle). Elenco preso dal database Scryfall il
2026-10-29: set «arn» e mai in Alpha, Beta o Unlimited (la Mountain di Arabian Nights quindi non c'è)."""
import unicodedata

NOMI = {
    "Abu Ja'far", "Aladdin", "Aladdin's Lamp", "Aladdin's Ring", "Ali Baba", "Ali from Cairo", "Army of Allah",
    "Bazaar of Baghdad", "Bird Maiden", "Bottle of Suleiman", "Brass Man", "Camel", "City in a Bottle",
    "City of Brass", "Cuombajj Witches", "Cyclone", "Dancing Scimitar", "Dandân", "Desert", "Desert Nomads",
    "Desert Twister", "Diamond Valley", "Drop of Honey", "Ebony Horse", "El-Hajjâj", "Elephant Graveyard",
    "Erg Raiders", "Erhnam Djinn", "Eye for an Eye", "Fishliver Oil", "Flying Carpet", "Flying Men", "Ghazbán Ogre",
    "Giant Tortoise", "Guardian Beast", "Hasran Ogress", "Hurr Jackal", "Ifh-Bíff Efreet", "Island Fish Jasconius",
    "Island of Wak-Wak", "Jandor's Ring", "Jandor's Saddlebags", "Jeweled Bird", "Jihad", "Junún Efreet",
    "Juzám Djinn", "Khabál Ghoul", "King Suleiman", "Kird Ape", "Library of Alexandria", "Magnetic Mountain",
    "Merchant Ship", "Metamorphosis", "Mijae Djinn", "Moorish Cavalry", "Nafs Asp", "Oasis", "Old Man of the Sea",
    "Oubliette", "Piety", "Pyramids", "Repentant Blacksmith", "Ring of Ma'rûf", "Rukh Egg", "Sandals of Abdallah",
    "Sandstorm", "Serendib Djinn", "Serendib Efreet", "Shahrazad", "Sindbad", "Singing Tree", "Sorceress Queen",
    "Stone-Throwing Devils", "Unstable Mutation", "War Elephant", "Wyluli Wolf", "Ydwen Efreet",
}


def _semplice(nome: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c)).lower()


_SEMPLICI = {_semplice(n) for n in NOMI}


def di_arabian_nights(nome: str) -> bool:
    """Anche con il nome senza accenti («Juzam Djinn»)."""
    return _semplice(nome) in _SEMPLICI
