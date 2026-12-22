"""Importación de formularios de bienvenida de Google (CSV de perros y gatos)."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from datetime import date, datetime
from typing import Any, Iterable, Optional

from src.dtos.animal_dto import CARE_PROFILE_FIELDS, merge_care_profile

MAX_FILE_BYTES = 6 * 1024 * 1024

ANIMAL_FIELDS = (
    "sex",
    "is_castrated",
    "breed_id",
    "age_years",
    "birth_date",
    "species_id",
)

IMPORTABLE_FIELDS = tuple(dict.fromkeys([*ANIMAL_FIELDS, *CARE_PROFILE_FIELDS]))

BOOL_FIELDS = {
    "is_castrated",
    "is_escapist",
    "has_attachment_issues",
    "needs_medication",
    "needs_diapers",
    "needs_isolation",
    "needs_muzzle",
    "has_special_diet",
    "aversive_to_people",
    "aversive_to_dogs",
    "has_bitten_people",
    "has_bitten_dogs",
    "bites_often",
    "lives_with_dogs",
    "plays_with_dogs",
    "destroys_things",
    "likes_water",
    "likes_pool",
    "intake_dewormed_internal",
    "intake_dewormed_external",
    "walks_outside_neighborhood",
}

FIELD_LABELS = {
    "sex": "Sexo",
    "is_castrated": "Castrado",
    "breed_id": "Raza",
    "age_years": "Edad (años)",
    "birth_date": "Cumpleaños",
    "species_id": "Especie",
    "housing_type": "Vive en",
    "aversive_to_people": "Aversivo a la gente",
    "aversive_to_dogs": "Aversivo a los perros",
    "has_bitten_people": "Mordió personas",
    "has_bitten_dogs": "Mordió perros",
    "bites_often": "Muerde seguido",
    "lives_with_dogs": "Convive con perros",
    "lives_with_dogs_count": "Cantidad de perros",
    "plays_with_dogs": "Juega con otros perros",
    "familiar_with_animals": "Familiarizado con",
    "is_escapist": "Escapista",
    "fears": "Miedos",
    "destroys_things": "Rompe cosas",
    "destroys_what": "Qué rompe",
    "likes_water": "Le gusta el agua",
    "likes_pool": "Pileta",
    "food_brand": "Alimento",
    "food_amount": "Cantidad",
    "food_times_per_day": "Veces al día",
    "has_special_diet": "Dieta especial",
    "special_diet_details": "Detalle de dieta",
    "intake_vaccines": "Vacunas",
    "intake_dewormed_internal": "Desparasitado interno",
    "intake_dewormed_external": "Desparasitación externa",
    "needs_medication": "Requiere medicación",
    "intake_medication": "Remedio",
    "allergies": "Alergias",
    "health_issues": "Problema de salud",
    "walks_outside_neighborhood": "Paseo fuera del barrio",
    "contact_name": "Contacto",
    "contact_phone": "Teléfono",
    "contact_email": "Email",
    "contact_notes": "Notas de contacto",
    "care_notes": "Otras notas",
    "dog_sociability": "Sociabilidad con perros",
}

FAMILIAR_KEYS = {
    "gatos": ("gato", "gatos", "gata", "gatas"),
    "conejos": ("conejo", "conejos", "coneja", "conejas"),
    "tortugas": ("tortuga", "tortugas"),
    "erizos": ("erizo", "erizos"),
    "loros": ("loro", "loros"),
    "cobayos": ("cobayo", "cobayos", "cuyo", "cuyos"),
}

SPECIES_WORDS = {
    "cat": ("gato", "gata", "gatos", "gatas"),
    "rabbit": ("conejo", "coneja", "conejos", "conejas"),
    "dog": ("perro", "perra", "perros", "perras"),
}


def strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_text(value: Any) -> str:
    text = strip_accents(str(value or "")).lower()
    text = text.replace("\u202f", " ").replace("\xa0", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _header_key(header: str) -> str:
    key = normalize_text(header)
    key = re.sub(r"\s+puntuacion$", "", key)
    key = re.sub(r"\s+comentarios$", "", key)
    return key


def _is_score_header(header: str) -> bool:
    h = header or ""
    return "[Puntuación]" in h or "[Comentarios]" in h or h.strip().startswith("Puntuación")


def _cell(row: dict[str, str], *needles: str) -> str:
    needles_n = [normalize_text(n) for n in needles]
    for key, value in row.items():
        hk = _header_key(key)
        if any(n and n in hk for n in needles_n):
            return (value or "").strip()
    return ""


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _is_negative(value: str) -> bool:
    n = normalize_text(value)
    if not n:
        return True
    negatives = (
        "no",
        "nop",
        "nono",
        "nunca",
        "nada",
        "ninguno",
        "ninguna",
        "no testeado",
        "no testeada",
        "no lo se",
        "no sabria",
        "no sabemos",
        "no aun",
        "ningun",
    )
    if n in negatives:
        return True
    if n.startswith("no ") or n.startswith("no,") or n.startswith("nada "):
        # "no pero potencialmente si" is not a hard no
        if re.search(r"\b(si|puede|potencial|escap|miedo)\b", n) and "no es aversivo" not in n:
            if "no es aversivo" in n:
                return True
            if re.search(r"\b(si|puede ser|potencialmente|intentara|escap)\b", n):
                return False
        return True
    if n.startswith("no es aversivo"):
        return True
    return False


def _is_affirmative(value: str) -> bool:
    n = normalize_text(value)
    if not n or _is_negative(value):
        return False
    if n in {"si", "s", "yes", "true"}:
        return True
    if n.startswith("si ") or n.startswith("si,") or n.startswith("si."):
        return True
    if "si es aversivo" in n or n.startswith("si, es aversivo"):
        return True
    return False


def parse_age_years(raw: str) -> Optional[float]:
    text = (raw or "").strip()
    if not text:
        return None
    n = normalize_text(text)
    years = 0.0
    months = 0.0
    found = False
    ym = re.search(r"(\d+(?:[.,]\d+)?)\s*anos?", n)
    if ym:
        years = float(ym.group(1).replace(",", "."))
        found = True
    mm = re.search(r"(\d+(?:[.,]\d+)?)\s*mes", n)
    if mm:
        months = float(mm.group(1).replace(",", "."))
        found = True
    if found:
        total = years + (months / 12.0)
        return round(total, 2) if total > 0 else None
    just = re.fullmatch(r"(\d+(?:[.,]\d+)?)", n)
    if just:
        return float(just.group(1).replace(",", "."))
    return None


def parse_birth_date(raw: str) -> Optional[str]:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_timestamp(raw: str) -> datetime:
    text = (raw or "").replace("\u202f", " ").replace("\xa0", " ").strip()
    text = re.sub(r"\s+", " ", text)
    m = re.search(
        r"(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap])\.?\s*m",
        text,
        flags=re.I,
    )
    if m:
        year, month, day, hour, minute, second, ampm = m.groups()
        hour_i = int(hour) % 12
        if ampm.lower() == "p":
            hour_i += 12
        return datetime(int(year), int(month), int(day), hour_i, int(minute), int(second or 0))
    m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?", text)
    if m:
        year, month, day, hour, minute, second = m.groups()
        return datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0))
    return datetime.min


def parse_contact(raw: str) -> dict[str, Optional[str]]:
    text = (raw or "").strip()
    email = None
    em = re.search(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", text, flags=re.I)
    if em:
        email = em.group(0).strip()
    phone = None
    phones = re.findall(r"(?:\+?\d[\d\s\-().]{7,}\d)", text)
    if phones:
        digits = re.sub(r"\D+", "", phones[0])
        phone = digits or phones[0].strip()
    leftover = text
    if email:
        leftover = leftover.replace(email, " ")
    leftover = re.sub(r"(?:\+?\d[\d\s\-().]{7,}\d)", " ", leftover)
    leftover = re.sub(r"\b(tel|celu|celular|mail|email|whatsapp)\b[:.]?", " ", leftover, flags=re.I)
    leftover = re.sub(r"[\/|,;:\-]+", " ", leftover)
    leftover = re.sub(r"\s+", " ", leftover).strip()
    name = leftover or None
    return {
        "contact_name": name,
        "contact_phone": phone,
        "contact_email": email,
        "contact_notes": text if text and (not name or not phone or not email) else None,
    }


def detect_form_kind(headers: Iterable[str], filename: str = "") -> str:
    blob = normalize_text(" ".join(headers) + " " + filename)
    if "nombre del perro" in blob or "tu perro vive" in blob or "perros csv" in blob:
        return "dog"
    if "tu gato vive" in blob or "gatos csv" in blob or "tu gatito" in blob:
        return "cat"
    if "perro" in normalize_text(filename):
        return "dog"
    if "gato" in normalize_text(filename):
        return "cat"
    return "dog"


def infer_species_kind(name: str, form_kind: str) -> str:
    n = normalize_text(name)
    for kind, words in SPECIES_WORDS.items():
        if any(re.search(rf"\b{w}\b", n) for w in words):
            return kind
    return "cat" if form_kind == "cat" else "dog"


def display_name(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(
        r"\s*[\(\[]\s*(gato|gata|gatos|conejo|coneja|perro|perra)\s*[\)\]]\s*",
        " ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\s*[-–]\s*(gato|gata|gatos|conejo|coneja|perro|perra)\s*$",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\s+(gato|gata|conejo|coneja)\s*$",
        "",
        text,
        flags=re.I,
    )
    return re.sub(r"\s+", " ", text).strip() or (raw or "").strip()


def name_aliases(raw: str) -> set[str]:
    aliases: set[str] = set()
    original = (raw or "").strip()
    if not original:
        return aliases
    aliases.add(normalize_text(original))
    cleaned = display_name(original)
    aliases.add(normalize_text(cleaned))
    for inner in re.findall(r"\(([^)]+)\)", original):
        inner_n = normalize_text(inner)
        if inner_n and inner_n not in {"gato", "gata", "conejo", "coneja", "perro"}:
            aliases.add(inner_n)
    no_paren = re.sub(r"\([^)]*\)", " ", original)
    aliases.add(normalize_text(display_name(no_paren)))
    return {a for a in aliases if a}


def _split_food_amount(raw: str) -> tuple[Optional[str], Optional[str]]:
    text = (raw or "").strip()
    if not text:
        return None, None
    times = None
    n = normalize_text(text)
    if re.search(r"\b(dos|2)\s+veces\b", n) or "manana y" in n or "manana y noche" in n:
        times = "2"
    elif re.search(r"\b(tres|3)\s+veces\b", n):
        times = "3"
    elif re.search(r"\b(una|1)\s+vez\b", n) or "una vez" in n:
        times = "1"
    elif "libre" in n or "demanda" in n or "siempre disponible" in n:
        times = "libre"
    return text, times


def _parse_lives_with_dogs(raw: str) -> tuple[bool, Optional[int]]:
    text = (raw or "").strip()
    if not text or _is_negative(text):
        n = normalize_text(text)
        if "perro" in n and not n.startswith("no"):
            pass
        else:
            return False, None
    n = normalize_text(text)
    if "no convive" in n or n in {"no", "nop"}:
        return False, None
    count = None
    m = re.search(r"\b(\d+)\b", n)
    if m:
        count = int(m.group(1))
    lives = True
    if "gato" in n and "perro" not in n and "perros" not in n:
        lives = False
        count = None
    if n.isdigit():
        lives = True
        count = int(n)
    return lives, count


def _parse_familiar(raw: str) -> Optional[str]:
    if not raw or _is_negative(raw):
        # still scan for animal names
        pass
    n = normalize_text(raw)
    found = []
    for key, words in FAMILIAR_KEYS.items():
        if any(re.search(rf"\b{w}\b", n) for w in words):
            found.append(key)
    if found:
        return ",".join(found)
    if raw and not _is_negative(raw) and n not in {"si", "no"}:
        return None
    return None


def _parse_escape(raw: str) -> bool:
    if not raw:
        return False
    n = normalize_text(raw)
    if n in {"no", "nunca", "no aun", "nop"}:
        return False
    if n.startswith("no") and not re.search(r"\b(si|puede|potencial|escap|libertad)\b", n):
        return False
    return True


def _parse_destroy(raw: str) -> tuple[bool, Optional[str]]:
    if not raw or _is_negative(raw):
        return False, None
    return True, raw.strip()


def _parse_optional_text(raw: str) -> Optional[str]:
    text = (raw or "").strip()
    if not text:
        return None
    n = normalize_text(text)
    if n in {"no", "nop", "nono", "nada", "ninguno", "ninguna", "nunca", "no testeado"}:
        return None
    if n.startswith("no ") and len(n) <= 18:
        return None
    return text


def _answered_text(raw: str) -> Optional[str]:
    """Si el formulario contestó, devuelve el texto nuevo (incluye 'No'/'ninguna')."""
    text = (raw or "").strip()
    if not text:
        return None
    parsed = _parse_optional_text(text)
    return parsed if parsed is not None else text


def _parse_diet(raw: str) -> tuple[bool, Optional[str]]:
    if not raw or _is_negative(raw):
        return False, None
    return True, raw.strip()


def _parse_medication(raw: str) -> tuple[bool, Optional[str]]:
    if not raw or _is_negative(raw):
        return False, None
    return True, raw.strip()


def _parse_deworm_internal(raw: str) -> bool:
    if not raw:
        return False
    n = normalize_text(raw)
    if n.startswith("no") or n in {"nono"}:
        return False
    if "voy a" in n or "tratamiento" in n:
        return False
    return bool(re.search(r"\b(si|desparasit)\b", n) or "pastilla" in n or "cada" in n)


def _parse_deworm_external(raw: str) -> bool:
    if not raw:
        return False
    n = normalize_text(raw)
    if n in {"no", "nop"} or n.startswith("no "):
        return False
    return True


def _parse_bites(raw: str, form_kind: str) -> dict[str, bool]:
    result = {
        "has_bitten_people": False,
        "has_bitten_dogs": False,
        "bites_often": False,
    }
    if not raw or _is_negative(raw):
        n = normalize_text(raw)
        if raw and not _is_negative(raw):
            pass
        elif n in {"no", "nop", ""}:
            return result
        elif _is_negative(raw) and n in {"no", "nop", "nono"}:
            return result
        elif _is_negative(raw):
            # "es un poco arisca" is not a bite
            if not re.search(r"\b(mord|atac|pelea|agres)\b", n):
                return result
    n = normalize_text(raw)
    if not n or n in {"no", "nop"}:
        return result
    people = bool(re.search(r"\b(persona|personas|gente|humano|humanos)\b", n))
    dogs = bool(re.search(r"\b(perro|perros|gato|gatos)\b", n))
    generic_yes = _is_affirmative(raw) or bool(re.search(r"\b(mord|atac|pelea)\b", n))
    if people:
        result["has_bitten_people"] = True
    if dogs or (generic_yes and not people):
        result["has_bitten_dogs"] = True
    if re.search(r"\b(seguido|siempre|habitual|frecuente)\b", n):
        result["bites_often"] = True
    if form_kind == "cat" and generic_yes and not people and not dogs:
        result["has_bitten_dogs"] = True
    return result


def _parse_water(raw: str) -> tuple[bool, bool]:
    if not raw:
        return False, False
    n = normalize_text(raw)
    if n in {"no", "nop"}:
        return False, False
    likes_water = "agua" in n or _is_affirmative(raw)
    likes_pool = "pile" in n or "piscina" in n
    if "no le gusta" in n and "agua" in n:
        likes_water = False
    if "no" in n and "pile" in n and "aprendiendo" not in n:
        if re.search(r"no.{0,20}pile", n):
            likes_pool = False
    return likes_water, likes_pool


def _parse_housing(raw: str) -> Optional[str]:
    n = normalize_text(raw)
    if "departamento" in n and "casa" in n:
        return "house"
    if "departamento" in n:
        return "apartment"
    if "casa" in n:
        return "house"
    return None


def _parse_sociability(plays_raw: str, aversive_dogs: bool) -> Optional[str]:
    if aversive_dogs:
        return "poor"
    n = normalize_text(plays_raw)
    if not n:
        return None
    if _is_affirmative(plays_raw) or n in {"si"}:
        return "good"
    if "depende" in n or "select" in n or "a veces" in n:
        return "selective"
    if _is_negative(plays_raw) or n.startswith("no"):
        return "selective" if "no lo se" in n or "no sabria" in n else "poor"
    return None


def _parse_walks(raw: str) -> Optional[bool]:
    if not raw:
        return None
    n = normalize_text(raw)
    if n.startswith("si"):
        return True
    if n.startswith("no"):
        return False
    return None


def map_form_row(row: dict[str, str], form_kind: str) -> dict[str, Any]:
    raw_name = _cell(row, "nombre del perro", "nombre")
    species_kind = infer_species_kind(raw_name, form_kind)
    fields: dict[str, Any] = {}
    notes: list[str] = []

    sex_raw = _cell(row, "sexo")
    sex_n = normalize_text(sex_raw)
    if sex_n.startswith("macho"):
        fields["sex"] = "M"
    elif sex_n.startswith("hembra"):
        fields["sex"] = "F"

    castrated = _cell(row, "castrado")
    if castrated:
        fields["is_castrated"] = normalize_text(castrated).startswith("castrado") and not normalize_text(
            castrated
        ).startswith("no")

    age = parse_age_years(_cell(row, "edad"))
    if age is not None:
        fields["age_years"] = age

    birthday = parse_birth_date(
        _cell(row, "fecha de cumpleanos", "cumpleanos", "festejamos el cumpleanos")
    )
    if birthday:
        fields["birth_date"] = birthday

    breed_raw = _cell(row, "raza")
    housing = _parse_housing(_cell(row, "vive en departamento o casa", "departamento o casa"))
    if housing:
        fields["housing_type"] = housing

    aversive_people_raw = _cell(row, "aversivo a la gente")
    if aversive_people_raw:
        fields["aversive_to_people"] = _is_affirmative(aversive_people_raw) or (
            "si" in normalize_text(aversive_people_raw) and "no es aversivo" not in normalize_text(aversive_people_raw)
        )
        if "no es aversivo" in normalize_text(aversive_people_raw):
            fields["aversive_to_people"] = False

    aversive_dogs_raw = _cell(row, "aversivo a los perros")
    aversive_cats_raw = _cell(row, "aversivo a los gatos")
    if aversive_dogs_raw:
        fields["aversive_to_dogs"] = "si" in normalize_text(aversive_dogs_raw) and "no es aversivo" not in normalize_text(
            aversive_dogs_raw
        )
    elif aversive_cats_raw:
        notes.append(f"Aversivo a los gatos: {aversive_cats_raw}")

    bite_raw = _cell(row, "mordio alguna vez", "ataco alguna vez")
    if bite_raw:
        fields.update(_parse_bites(bite_raw, form_kind if species_kind != "cat" else "cat"))

    lives_raw = _cell(row, "convive con perros", "convive con perros o gatos")
    if lives_raw:
        lives, count = _parse_lives_with_dogs(lives_raw)
        fields["lives_with_dogs"] = lives
        fields["lives_with_dogs_count"] = count
        if not lives and not _is_negative(lives_raw):
            notes.append(f"Convivencia: {lives_raw}")

    plays_raw = _cell(row, "juega con otros perros", "juega con otros gatos")
    if species_kind == "dog" and plays_raw:
        fields["plays_with_dogs"] = _is_affirmative(plays_raw) or normalize_text(plays_raw) == "si"
        sociability = _parse_sociability(plays_raw, bool(fields.get("aversive_to_dogs")))
        if sociability:
            fields["dog_sociability"] = sociability
    elif plays_raw:
        notes.append(f"Juega con otros: {plays_raw}")

    familiar_raw = _cell(row, "familiarizado")
    familiar = _parse_familiar(familiar_raw)
    if familiar:
        fields["familiar_with_animals"] = familiar
    elif familiar_raw:
        fields["familiar_with_animals"] = ""
        if not _is_negative(familiar_raw):
            notes.append(f"Familiarizado: {familiar_raw}")

    escape_raw = _cell(row, "tendencia a escaparse")
    if escape_raw:
        fields["is_escapist"] = _parse_escape(escape_raw)
        if fields["is_escapist"] and not _is_affirmative(escape_raw):
            notes.append(f"Escape: {escape_raw}")

    fears_raw = _cell(row, "tiene algun miedo")
    fears = _answered_text(fears_raw)
    if fears is not None:
        fields["fears"] = fears

    destroy_raw = _cell(row, "suele romper cosas")
    if destroy_raw:
        destroys, what = _parse_destroy(destroy_raw)
        fields["destroys_things"] = destroys
        fields["destroys_what"] = what or ""

    water_raw = _cell(row, "le gusta el agua")
    if water_raw:
        likes_water, likes_pool = _parse_water(water_raw)
        fields["likes_water"] = likes_water
        fields["likes_pool"] = likes_pool

    food_raw = _cell(row, "que alimento come")
    if food_raw:
        fields["food_brand"] = food_raw

    amount_raw = _cell(row, "que cantidad y cuantas veces")
    amount, times = _split_food_amount(amount_raw)
    if amount:
        fields["food_amount"] = amount
    if times:
        fields["food_times_per_day"] = times

    diet_raw = _cell(row, "alguna dieta especial")
    if diet_raw:
        has_diet, diet_details = _parse_diet(diet_raw)
        fields["has_special_diet"] = has_diet
        fields["special_diet_details"] = diet_details or ""

    vaccines = _cell(row, "que vacunas tiene")
    vif = _cell(row, "test vif")
    vilef = _cell(row, "test vilef")
    vaccine_bits = [v for v in [vaccines, f"VIF: {vif}" if vif else "", f"VILEF: {vilef}" if vilef else ""] if v]
    if vaccine_bits:
        fields["intake_vaccines"] = " · ".join(vaccine_bits)

    deworm_int = _cell(row, "esta desparasitado")
    if deworm_int:
        fields["intake_dewormed_internal"] = _parse_deworm_internal(deworm_int)
        if deworm_int and not fields["intake_dewormed_internal"] and not _is_negative(deworm_int):
            notes.append(f"Desparasitación interna: {deworm_int}")

    deworm_ext = _cell(row, "desparasitacion externa")
    if deworm_ext:
        fields["intake_dewormed_external"] = _parse_deworm_external(deworm_ext)
        if fields["intake_dewormed_external"] and normalize_text(deworm_ext) not in {"si"}:
            notes.append(f"Desparasitación externa: {deworm_ext}")

    med_raw = _cell(row, "toma algun remedio")
    if med_raw:
        needs_med, med = _parse_medication(med_raw)
        fields["needs_medication"] = needs_med
        fields["intake_medication"] = med or ""

    allergies_raw = _cell(row, "es alergico a algo")
    allergies = _answered_text(allergies_raw)
    if allergies is not None:
        fields["allergies"] = allergies
    health_raw = _cell(row, "tiene algun problema de salud")
    health = _answered_text(health_raw)
    if health is not None:
        fields["health_issues"] = health

    walks = _parse_walks(_cell(row, "paseos diarios", "pasear"))
    if walks is not None:
        fields["walks_outside_neighborhood"] = walks

    contact = parse_contact(_cell(row, "datos de contacto"))
    for key, value in contact.items():
        if value:
            fields[key] = value

    extra = _cell(row, "contanos todo lo que consideres")
    if extra and not _is_negative(extra):
        notes.append(extra)

    if notes:
        fields["care_notes"] = "\n".join(notes)

    return {
        "raw_name": raw_name.strip(),
        "display_name": display_name(raw_name),
        "aliases": sorted(name_aliases(raw_name)),
        "form_kind": form_kind,
        "species_kind": species_kind,
        "breed_raw": breed_raw or None,
        "submitted_at": _cell(row, "marca temporal") or None,
        "fields": {
            k: v
            for k, v in fields.items()
            if k in BOOL_FIELDS or v is not None
        },
    }


def _decode_csv_bytes(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def extract_csv_payloads(filename: str, content: bytes) -> list[tuple[str, bytes]]:
    name = filename or "form.csv"
    lower = name.lower()
    if lower.endswith(".zip"):
        out = []
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                inner = info.filename.split("/")[-1]
                if inner.lower().endswith(".csv"):
                    out.append((inner, zf.read(info)))
        if not out:
            raise ValueError(f"El ZIP {name} no tiene ningún CSV")
        return out
    if lower.endswith(".csv") or not lower:
        return [(name, content)]
    raise ValueError(f"Formato no soportado: {name}. Subí CSV o ZIP de Google Forms.")


def parse_google_form_csv(filename: str, content: bytes) -> list[dict[str, Any]]:
    if len(content) > MAX_FILE_BYTES:
        raise ValueError(f"{filename} supera el tamaño máximo")
    text = _decode_csv_bytes(content)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError(f"{filename} no tiene encabezados")
    headers = [h for h in reader.fieldnames if h and not _is_score_header(h)]
    form_kind = detect_form_kind(reader.fieldnames, filename)
    parsed = []
    for raw in reader:
        row = {k: (v or "") for k, v in raw.items() if k and not _is_score_header(k)}
        mapped = map_form_row(row, form_kind)
        if not mapped["raw_name"]:
            continue
        mapped["source_file"] = filename
        parsed.append(mapped)
    # keep latest submission per cleaned name + species
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for item in parsed:
        key = (normalize_text(item["display_name"]), item["species_kind"])
        prev = latest.get(key)
        if prev is None or parse_timestamp(item.get("submitted_at") or "") >= parse_timestamp(
            prev.get("submitted_at") or ""
        ):
            latest[key] = item
    return list(latest.values())


def species_kind_from_name(species_name: Optional[str]) -> Optional[str]:
    n = normalize_text(species_name or "")
    if n.startswith("perr"):
        return "dog"
    if n.startswith("gat"):
        return "cat"
    if n.startswith("conej"):
        return "rabbit"
    return None


def match_breed_id(breed_raw: Optional[str], breeds: list[Any], species_id: Optional[int]) -> Optional[int]:
    if not breed_raw or not species_id:
        return None
    target = normalize_text(breed_raw)
    if not target or target in {"mestiza", "mestizo", "de la calle", "comun europeo", "comun", "srd", "mestizo"}:
        return None
    candidates = [b for b in breeds if getattr(b, "species_id", None) == species_id]
    for breed in candidates:
        if normalize_text(breed.name) == target:
            return breed.id
    for breed in candidates:
        bn = normalize_text(breed.name)
        if bn and (bn in target or target in bn):
            return breed.id
    return None


def _animal_aliases(animal: Any) -> set[str]:
    return name_aliases(getattr(animal, "name", "") or "")


def phone_digits(value: Any) -> str:
    digits = re.sub(r"\D+", "", str(value or ""))
    if digits.startswith("54") and len(digits) > 10:
        digits = digits[2:]
    if digits.startswith("9") and len(digits) > 10:
        digits = digits[1:]
    return digits[-10:] if len(digits) >= 8 else digits


def _profile_value(animal: Any, key: str) -> Any:
    profile = getattr(animal, "care_profile", None)
    if profile is not None and hasattr(profile, key):
        value = getattr(profile, key)
        if value not in (None, ""):
            return value
    return getattr(animal, key, None)


def score_name_candidate(animal: Any, row: dict[str, Any]) -> tuple[int, list[str]]:
    fields = row.get("fields") or {}
    score = 0
    reasons: list[str] = []

    phone_in = phone_digits(fields.get("contact_phone"))
    phone_cur = phone_digits(_profile_value(animal, "contact_phone"))
    if phone_in and phone_cur:
        if phone_in == phone_cur or phone_in.endswith(phone_cur) or phone_cur.endswith(phone_in):
            score += 60
            reasons.append("teléfono")
        else:
            score -= 25

    email_in = normalize_text(fields.get("contact_email"))
    email_cur = normalize_text(_profile_value(animal, "contact_email"))
    if email_in and email_cur:
        if email_in == email_cur:
            score += 45
            reasons.append("email")
        else:
            score -= 15

    contact_in = normalize_text(fields.get("contact_name"))
    contact_cur = normalize_text(_profile_value(animal, "contact_name"))
    if contact_in and contact_cur and (contact_in in contact_cur or contact_cur in contact_in):
        score += 20
        reasons.append("contacto")

    sex_in = fields.get("sex")
    sex_cur = getattr(animal, "sex", None)
    if sex_in and sex_cur:
        if sex_in == sex_cur:
            score += 12
            reasons.append("sexo")
        else:
            score -= 18

    age_in = fields.get("age_years")
    age_cur = getattr(animal, "age_years", None)
    if age_in is not None and age_cur is not None:
        try:
            if abs(float(age_in) - float(age_cur)) <= 0.6:
                score += 10
                reasons.append("edad")
        except (TypeError, ValueError):
            pass

    breed_in = normalize_text(row.get("breed_raw"))
    breed_cur = normalize_text(getattr(getattr(animal, "breed", None), "name", None))
    if breed_in and breed_cur and (breed_in in breed_cur or breed_cur in breed_in):
        score += 8
        reasons.append("raza")

    food_in = normalize_text(fields.get("food_brand"))
    food_cur = normalize_text(_profile_value(animal, "food_brand"))
    if food_in and food_cur and (food_in in food_cur or food_cur in food_in):
        score += 8
        reasons.append("alimento")

    if getattr(animal, "is_active", True):
        score += 3
    return score, reasons


def match_animals_for_row(row: dict[str, Any], animals: list[Any]) -> list[Any]:
    chosen, candidates, _reason = resolve_animal_match(row, animals)
    if chosen is not None:
        return [chosen]
    return candidates


def resolve_animal_match(row: dict[str, Any], animals: list[Any]) -> tuple[Optional[Any], list[Any], Optional[str]]:
    aliases = set(row.get("aliases") or [])
    aliases.add(normalize_text(row.get("display_name") or ""))
    hits = [
        animal
        for animal in animals
        if getattr(animal, "is_daycare", True) is False and aliases & _animal_aliases(animal)
    ]
    if not hits:
        return None, [], None

    species_kind = row.get("species_kind")
    species_hits = [
        animal
        for animal in hits
        if species_kind_from_name(getattr(getattr(animal, "species", None), "name", None)) == species_kind
    ]
    # Si hay homónimos de otra especie, no se mezclan: cada uno va a su categoría.
    pool = species_hits
    if not pool:
        return None, [], None

    if len(pool) == 1:
        return pool[0], pool, "nombre"

    ranked = []
    for animal in pool:
        score, reasons = score_name_candidate(animal, row)
        ranked.append((score, reasons, animal))
    ranked.sort(key=lambda item: item[0], reverse=True)
    best_score, best_reasons, best = ranked[0]
    second = ranked[1][0]
    distinguishing = [r for r in best_reasons if r in {"teléfono", "email", "contacto", "sexo", "edad", "raza", "alimento"}]
    if distinguishing and best_score >= 20 and best_score - second >= 15:
        return best, [item[2] for item in ranked], " + ".join(distinguishing)
    return None, [item[2] for item in ranked], None


def current_animal_fields(animal: Any) -> dict[str, Any]:
    payload = merge_care_profile(animal)
    out = {}
    for key in IMPORTABLE_FIELDS:
        value = payload.get(key)
        if isinstance(value, date) and not isinstance(value, datetime):
            value = value.isoformat()
        out[key] = value
    out["breed_name"] = payload.get("breed_name")
    out["species_name"] = payload.get("species_name")
    return out


def preview_changes(current: dict[str, Any], incoming: dict[str, Any], overwrite: bool) -> list[dict[str, Any]]:
    changes = []
    for key, new in incoming.items():
        if key not in IMPORTABLE_FIELDS:
            continue
        old = current.get(key)
        if isinstance(old, date) and not isinstance(old, datetime):
            old = old.isoformat()
        if key in BOOL_FIELDS:
            will_apply = bool(overwrite) or old in (None, False, "")
            if old is True and new is False and not overwrite:
                will_apply = False
        else:
            empty = old is None or old == ""
            will_apply = overwrite or empty
        if old == new:
            will_apply = False
        changes.append(
            {
                "field": key,
                "label": FIELD_LABELS.get(key, key),
                "current": old,
                "incoming": new,
                "will_apply": will_apply,
            }
        )
    return changes


def sanitize_import_fields(fields: dict[str, Any]) -> dict[str, Any]:
    clean = {}
    for key, value in (fields or {}).items():
        if key not in IMPORTABLE_FIELDS:
            continue
        if key in BOOL_FIELDS:
            clean[key] = bool(value)
        elif key in {"breed_id", "species_id"}:
            if value in (None, ""):
                continue
            clean[key] = int(value)
        elif key == "lives_with_dogs_count":
            if value in (None, ""):
                clean[key] = None
            else:
                clean[key] = int(value)
        elif key == "age_years":
            if value in (None, ""):
                continue
            clean[key] = float(value)
        elif key == "birth_date":
            parsed = parse_birth_date(str(value)) if value else None
            if parsed:
                clean[key] = parsed
        else:
            if value is None:
                continue
            clean[key] = str(value).strip() if not isinstance(value, (int, float, bool)) else value
    return clean
