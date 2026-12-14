LANGUAGES = {
    "en": ("English", "AVAST Toyota Wave Yacht Tower LAYOUT VALLEY Typography Type kerning water favour victory yellow above coffee towel AWAY TAVERN WAY TRAVEL Fly Lyon Pyramid Ravine River Yvonne Joy Kayak Volvo WAVY Lava"),
    "de": ("German", "Wasser Vater Vogel Tür Würfel Tafel Typ Kraftwerk Wolke Wörter Jahr Jäger Zwölf Fahrt Pferd LAUTWERK VOLKSWAGEN Täter Verkehr Kiefer Fräulein Wäsche"),
    "fr": ("French", "Voyage Toujours Avoir Vélo Tâche Yaourt Wagon Façade Château Œuvre Fête Rêve Lèvre VÉRITÉ TRAVAIL AVANT Fleuve Vautour Yvette"),
    "es": ("Spanish", "Árbol Vaca Tú Yate Año Avión Llave Joya Fuego Viaje Ñandú TRAVESÍA VOLAR AYUDA Peña Cañón"),
    "nl": ("Dutch", "Water Vrouw Tijd Wij Vijf IJsland Jaar Fiets Twee Avond Tafel Vogel VERKEER TWAALF"),
    "pl": ("Polish", "Łódź Żółw Wąż Twój Ćma Źródło Wyjazd Kawa Tygodnik Łyżka Język ŻYWY ŁAWKA"),
    "cs": ("Czech", "Řeka Žába Věž Tvůj Ďábel Ťuk Kůň Výlet Yvona Čtyři ŘÍJEN ŽIVOT"),
    "tr": ("Turkish", "İstanbul Ağaç Şehir Yağmur Kuş Göl Çay Ilık Türkçe Vatan YAĞ ŞAVK"),
    "el": ("Greek", "καλημέρα θάλασσα ουρανός νερό σπίτι άνθρωπος χρόνος λόγος γλώσσα πόλη ΑΥΓΟ ΤΑΥΤΟΤΗΤΑ ΑΛΦΑΒΗΤΟ"),
    "ru": ("Russian", "привет город вода книга дом время человек работа слово жизнь ТАВРИЯ ГАЗЕТА ЛАВКА"),
    "ar": ("Arabic", "كتاب مدرسة بيت سلام شمس قمر ماء مدينة عالم لغة حرف خط"),
    "he": ("Hebrew", "שלום בית ספר מים עולם אהבה שמש ירח עיר שפה"),
}


def words(language: str) -> list:
    entry = LANGUAGES.get(language)
    return entry[1].split() if entry else []


def with_pair(left: str, right: str, language: str = "", limit: int = 30) -> list:
    pair = left + right
    langs = [language] if language in LANGUAGES else list(LANGUAGES)
    found = []
    for code in langs:
        for w in words(code):
            if pair in w or pair.lower() in w.lower():
                found.append(w)
    if left and right:
        found.extend([pair * 2, "H%sH" % pair if left.isupper() or right.isupper() else "n%sn" % pair])
    seen, out = set(), []
    for w in found:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out[:limit]
