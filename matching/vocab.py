"""Catalan -> Spanish grocery vocabulary, so Catalan names (Bon Preu) match Spanish ones.

Keys and values are lowercase without accents. ``normalize`` stems both sides (drops a final
plural "s"), so a key covers its plural too. An empty value drops the word. A few Spanish
words map to a shared form as well (``tinto`` -> ``negro``: "vi negre" = "vino tinto").
"""

CA_ES: dict[str, str] = {
    # Dairy and eggs
    "llet": "leche", "formatge": "queso", "mantega": "mantequilla", "iogurt": "yogur",
    "ous": "huevos", "ou": "huevo", "nata": "nata", "ratllat": "rallado", "tendre": "tierno",
    "curat": "curado", "semicurat": "semicurado", "desnatat": "desnatado",
    "semidesnatat": "semidesnatado", "sencer": "entero", "sencera": "entera",
    # Meat and charcuterie
    "carn": "carne", "porc": "cerdo", "pollastre": "pollo", "vedella": "ternera", "xai": "cordero",
    "conill": "conejo", "dindi": "pavo", "gall": "", "pit": "pechuga", "cuixa": "muslo",
    "llom": "lomo", "costella": "costilla", "filet": "filete", "pernil": "jamon",
    "embotit": "embutido", "llonganissa": "longaniza", "botifarra": "butifarra",
    "salsitxa": "salchicha", "hamburguesa": "hamburguesa", "mandonguilla": "albondiga",
    "fetge": "higado", "llard": "manteca", "picada": "picada",
    # Fish and seafood
    "peix": "pescado", "tonyina": "atun", "salmo": "salmon", "lluc": "merluza",
    "bacalla": "bacalao", "gamba": "gamba", "llagosti": "langostino", "musclo": "mejillon",
    "calamar": "calamar", "sardina": "sardina", "anxova": "anchoa", "seito": "boqueron",
    "sepia": "sepia", "cloissa": "almeja",
    # Fruit and vegetables
    "poma": "manzana", "taronja": "naranja", "llimona": "limon", "platan": "platano",
    "maduixa": "fresa", "raim": "uva", "pressec": "melocoton", "cirera": "cereza",
    "pinya": "pina", "sindria": "sandia", "pruna": "ciruela", "figa": "higo", "nou": "nuez",
    "ametlla": "almendra", "avellana": "avellana", "pansa": "pasa", "fruit": "fruto",
    "sec": "seco", "tomaquet": "tomate", "patate": "patata", "ceba": "cebolla", "all": "ajo",
    "pastanaga": "zanahoria", "enciam": "lechuga", "pebrot": "pimiento", "carbasso": "calabacin",
    "carbassa": "calabaza", "alberginia": "berenjena", "espinac": "espinaca", "broquil": "brocoli",
    "cogombre": "pepino", "porro": "puerro", "api": "apio", "bolet": "seta",
    "xampinyo": "champinon", "mongeta": "judia", "amanida": "ensalada", "julivert": "perejil",
    "alfabrega": "albahaca", "olive": "aceituna", "blat": "maiz",
    "moro": "", "cigro": "garbanzo", "llentia": "lenteja", "llentie": "lenteja",
    "pesol": "guisante", "fins": "finos", "llegum": "legumbre",
    # Pantry
    "oli": "aceite", "verge": "virgen", "suau": "suave", "intens": "intenso", "gira": "girasol",
    "sucre": "azucar", "farina": "harina", "arros": "arroz", "fideu": "fideo",
    "macarro": "macarron", "pa": "pan", "motlle": "molde", "torrade": "tostada",
    "galete": "galleta", "magdalene": "magdalena", "farcit": "relleno", "farcide": "rellena",
    "mel": "miel", "melmelada": "mermelada", "cereal": "cereales", "maionesa": "mayonesa",
    "pebre": "pimienta", "canyella": "canela", "brou": "caldo", "xocolata": "chocolate",
    "cacau": "cacao", "llesque": "loncha", "rodanxe": "rodaja", "tros": "trozo",
    "trosso": "trozo", "dau": "taquito", "pol": "polvo", "tallat": "cortado",
    "congelat": "congelado", "gelat": "helado",
    # Drinks
    "aigua": "agua", "suc": "zumo", "cervesa": "cerveza", "refresc": "refresco",
    "beguda": "bebida", "vi": "vino", "escumo": "espumoso", "gasosa": "gaseosa",
    # Colours, flavours, cooking
    "negre": "negro", "tinto": "negro", "blanc": "blanco", "rosat": "rosado", "verd": "verde",
    "vermell": "rojo", "groc": "amarillo", "dolc": "dulce", "salat": "salado",
    "petit": "pequeno", "fresc": "fresco", "ecologic": "ecologico", "ecologica": "ecologica",
    "cuit": "cocido", "cuita": "cocida", "rostit": "asado", "fregit": "frito",
    "torrat": "tostado", "picant": "picante", "caixa": "caja",
    # Household and personal care
    "detergent": "detergente", "suavitzant": "suavizante", "rentaplat": "lavavajillas",
    "rentavaixelle": "lavavajillas", "paper": "papel", "higienic": "higienico",
    "cuina": "cocina", "tovallo": "servilleta", "tovallolete": "toallita", "xampu": "champu",
    "desodorant": "desodorante", "lleixiu": "lejia", "escombrarie": "basura",
    "netejador": "limpiador", "raspall": "cepillo",
}

# Mercadona's category data has no brand field, so its private labels stay in the name.
PRIVATE_LABELS = ["hacendado", "deliplus", "bosque verde", "compy"]

# Packaging and filler words in Catalan (the Spanish ones are in similarity._STOPWORDS).
CA_STOPWORDS = {"ampolla", "llauna", "bossa", "pot", "paquet", "cartro", "unitats", "km0", "peca"}
