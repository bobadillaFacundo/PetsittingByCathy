"""Parser e importación de formularios de Google a fichas de Guardería."""

import io

import pytest

from src.models.models import Animal, AnimalCareProfile, Species
from src.services.intake_form_import import (
    parse_age_years,
    parse_contact,
    parse_google_form_csv,
)


def _csv(headers, rows):
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


DOG_HEADERS = [
    "Marca temporal",
    "Nombre del perro",
    "Sexo",
    "Raza",
    "Edad",
    "Castrado o no?",
    "Datos de contacto I (en caso de necesitar comunicarnos con vos usaremos esta info). Mail, celu y nombre!",
    "Tu perro vive en departamento o casa?",
    "Es aversivo a la gente?",
    "Es aversivo a los perros?",
    "Mordio alguna vez? Personas o perros? Suele hacerlo seguido?",
    "Convive con perros? Con cuántos?",
    "Juega con otros perros?",
    "Está familiarizado a estar con otros animales? Gatos, conejos, tortugas, erizos, loros, cobayos. Cuáles?",
    "Tiene alguna tendencia a escaparse? Lo hizo alguna vez?",
    "Tiene algún miedo?",
    "Suele romper cosas? Cuáles?",
    "Le gusta el agua? Y meterse a la pile?",
    "Qué alimento come?",
    "Qué cantidad y cuántas veces al día?",
    "Alguna dieta especial?",
    "Qué vacunas tiene?",
    "Está desparasitado?",
    "Cuenta con desparasitación externa? PIPETA / PASTILLA ANTIPULGAS / OTRO",
    "Toma algún remedio? Cuál?",
    "Es alérgico a algo?",
    "Tiene algún problema de salud?",
    "Contanos todo lo que consideres que tengamos que saber sobre tu perrito.",
    "En cuanto a los paseos diarios estás de acuerdo en que paseen por los alrededores?",
]

DOG_CSV = _csv(
    DOG_HEADERS,
    [
        [
            "2024/01/12 2:38:28 p. m. GMT-3",
            "Rambo",
            "Macho",
            "Mestizo",
            "8",
            "Castrado",
            "Sebas 1158357797 sebastianmartinbreuer@outlook.com",
            "Departamento",
            "Si es aversivo a la gente",
            "Si es aversivo a los perros",
            "No",
            "No",
            "Si",
            "Gatos",
            "Se ha escapado por miedo",
            "A los fuegos artificiales",
            "Pelotas de tennis",
            "Le gusta el agua y la pile",
            "Excellent Formula",
            "Una taza a la mañana y una a la tarde",
            "No",
            "Todas",
            "No",
            "Si",
            "No",
            "No",
            "No",
            "Es juguetón",
            "Si puede pasear fuera del barrio",
        ],
        [
            "2025/01/01 1:00:00 p. m. GMT-3",
            "Rambo",
            "Macho",
            "Mestizo",
            "9",
            "Castrado",
            "Sebas 1158357797",
            "Casa",
            "No es aversivo a la gente",
            "No es aversivo a los perros",
            "No",
            "2",
            "Si",
            "Gatos",
            "Nunca",
            "Truenos",
            "No",
            "No",
            "Excellent",
            "2 tazas",
            "No",
            "Todas",
            "Si",
            "Pipeta",
            "No",
            "No",
            "No",
            "Actualizado",
            "No prefiero que no salga del barrio",
        ],
    ],
)

CAT_HEADERS = [
    "Marca temporal",
    "Nombre",
    "Sexo",
    "Raza",
    "Edad",
    "Castrado o no?",
    "Datos de contacto I (en caso de necesitar comunicarnos con vos usaremos esta info). Mail, celu y nombre!",
    "Tu gato vive en departamento o casa?",
    "Es aversivo a la gente?",
    "Es aversivo a los gatos?",
    "Atacó alguna vez? Personas perros gatos? Suele hacerlo seguido?",
    "Convive con perros o gatos? Con cuántos?",
    "Juega con otros gatos?",
    "Está familiarizado a estar con otros animales? Gatos perros conejos",
    "Tiene alguna tendencia a escaparse?",
    "Tiene algún miedo?",
    "Suele romper cosas? Cuáles?",
    "Qué alimento come?",
    "Qué cantidad y cuántas veces al día?",
    "Alguna dieta especial?",
    "Qué vacunas tiene?",
    "Test VIF",
    "Test VILEF",
    "Está desparasitado?",
    "Cuenta con desparasitación externa?",
    "Toma algún remedio? Cuál?",
    "Es alérgico a algo?",
    "Tiene algún problema de salud?",
    "Contanos todo lo que consideres que tengamos que saber sobre tu gatito.",
]

CAT_CSV = _csv(
    CAT_HEADERS,
    [
        [
            "2026/05/09 12:28:00 a. m. GMT-3",
            "Reini",
            "Hembra",
            "Mestiza",
            "10 meses",
            "Castrado",
            "Tel: 1134072652- marianasbeato@gmail.com / Mariana Beato",
            "Casa",
            "No es aversivo a la gente",
            "No es aversivo a los gatos",
            "No",
            "No",
            "No lo sé",
            "No",
            "Nunca",
            "A otros gatos",
            "No",
            "Balanceado Seco",
            "A demanda",
            "No",
            "Triple - Rabia",
            "No testeado",
            "Negativo",
            "Si",
            "Pipeta",
            "No",
            "No",
            "No",
            "Es curiosa",
        ]
    ],
)


@pytest.mark.unit
class TestIntakeParser:
    def test_age_months_and_years(self):
        assert parse_age_years("8") == 8
        assert parse_age_years("10 meses") == 0.83
        assert parse_age_years("2 años y 10 meses") == 2.83

    def test_contact_extracts_phone_email_name(self):
        data = parse_contact("Tel: 1134072652- marianasbeato@gmail.com / Mariana Beato")
        assert data["contact_phone"] == "1134072652"
        assert data["contact_email"] == "marianasbeato@gmail.com"
        assert "Mariana" in (data["contact_name"] or "")

    def test_dog_csv_keeps_latest_and_maps_ficha_fields(self):
        rows = parse_google_form_csv("PERROS.csv", DOG_CSV.encode("utf-8"))
        assert len(rows) == 1
        fields = rows[0]["fields"]
        assert rows[0]["display_name"] == "Rambo"
        assert fields["age_years"] == 9
        assert fields["housing_type"] == "house"
        assert fields["aversive_to_people"] is False
        assert fields["lives_with_dogs"] is True
        assert fields["lives_with_dogs_count"] == 2
        assert fields["fears"] == "Truenos"
        assert fields["intake_dewormed_internal"] is True
        assert fields["walks_outside_neighborhood"] is False
        assert fields["food_brand"] == "Excellent"

    def test_cat_csv_maps_existing_ficha_fields(self):
        rows = parse_google_form_csv("GATOS.csv", CAT_CSV.encode("utf-8"))
        assert len(rows) == 1
        fields = rows[0]["fields"]
        assert rows[0]["species_kind"] == "cat"
        assert fields["sex"] == "F"
        assert fields["age_years"] == 0.83
        assert fields["housing_type"] == "house"
        assert "Triple" in fields["intake_vaccines"]
        assert fields["intake_dewormed_external"] is True
        assert fields["food_times_per_day"] == "libre"


@pytest.mark.api
class TestIntakeImportApi:
    def _guarderia_animal(self, db, seed, name="Rambo"):
        animal = Animal(
            name=name,
            species_id=seed["species"].id,
            is_active=True,
            is_daycare=False,
        )
        db.add(animal)
        db.flush()
        db.add(AnimalCareProfile(animal_id=animal.id))
        db.commit()
        db.refresh(animal)
        return animal

    def test_preview_matches_guarderia_name(self, client, db, seed, auth_headers):
        animal = self._guarderia_animal(db, seed, "Rambo")
        res = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["matched"] == 1
        row = data["rows"][0]
        assert row["animal_id"] == animal.id
        assert row["fields"]["fears"] == "Truenos"

    def test_apply_fills_existing_ficha_fields(self, client, db, seed, auth_headers):
        animal = self._guarderia_animal(db, seed, "Rambo")
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        ).json()
        row = preview["rows"][0]
        res = client.post(
            "/intake-import/apply",
            json={
                "overwrite": False,
                "items": [{"row_key": row["row_key"], "animal_id": animal.id, "fields": row["fields"]}],
            },
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text
        saved = client.get(f"/animals/{animal.id}", headers=auth_headers).json()
        assert saved["fears"] == "Truenos"
        assert saved["food_brand"] == "Excellent"
        assert saved["housing_type"] == "house"
        assert saved["contact_phone"]
        assert saved["is_daycare"] is False

    def test_does_not_fill_mascotas_daycare_true(self, client, db, seed, auth_headers):
        mascota = Animal(
            name="Rambo",
            species_id=seed["species"].id,
            is_active=True,
            is_daycare=True,
        )
        db.add(mascota)
        db.flush()
        db.add(AnimalCareProfile(animal_id=mascota.id, fears="No tocar"))
        db.commit()
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        )
        assert preview.status_code == 200
        row = preview.json()["rows"][0]
        assert row["status"] == "unmatched"
        assert row["animal_id"] is None
        res = client.post(
            "/intake-import/apply",
            json={
                "overwrite": True,
                "items": [{"row_key": row["row_key"], "animal_id": mascota.id, "fields": row["fields"]}],
            },
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["failed"] == 1
        saved = client.get(f"/animals/{mascota.id}", headers=auth_headers).json()
        assert saved["is_daycare"] is True
        assert saved["fears"] == "No tocar"

    def test_duplicate_name_matches_by_phone(self, client, db, seed, auth_headers):
        first = self._guarderia_animal(db, seed, "Rambo")
        second = self._guarderia_animal(db, seed, "Rambo")
        first.care_profile.contact_phone = "1199999999"
        second.care_profile.contact_phone = "1158357797"
        db.commit()
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        ).json()
        row = preview["rows"][0]
        assert row["status"] == "matched"
        assert row["animal_id"] == second.id
        assert "teléfono" in (row.get("match_reason") or "")

    def test_same_name_other_species_goes_to_its_category(self, client, db, seed, auth_headers):
        cat = Species(name="Gatos")
        db.add(cat)
        db.flush()
        dog = self._guarderia_animal(db, seed, "Reini")
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("GATOS.csv", io.BytesIO(CAT_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        ).json()
        row = preview["rows"][0]
        assert row["display_name"] == "Reini"
        assert row["status"] == "unmatched"
        assert row["species_id"] == cat.id
        assert dog.id != row["animal_id"]

    def test_apply_creates_missing_guarderia_animal(self, client, db, seed, auth_headers):
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        ).json()
        row = preview["rows"][0]
        assert row["status"] == "unmatched"
        res = client.post(
            "/intake-import/apply",
            json={
                "overwrite": False,
                "items": [
                    {
                        "row_key": row["row_key"],
                        "create": True,
                        "name": row["display_name"],
                        "species_id": row["species_id"],
                        "fields": row["fields"],
                    }
                ],
            },
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["created"] == 1
        animal_id = data["results"][0]["animal_id"]
        saved = client.get(f"/animals/{animal_id}", headers=auth_headers).json()
        assert saved["name"] == "Rambo"
        assert saved["is_daycare"] is False
        assert saved["fears"] == "Truenos"
        assert saved["food_brand"] == "Excellent"
        assert "Residencia" in data["results"][0]["missing"]
        assert "Peso" in data["results"][0]["missing"]

    def test_reimport_overwrites_changed_vaccines(self, client, db, seed, auth_headers):
        animal = self._guarderia_animal(db, seed, "Rambo")
        animal.care_profile.intake_vaccines = "Séxtuple · Antirrábica"
        db.commit()
        newer = DOG_CSV.replace(",Todas,", ",ninguna,")
        preview = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(newer.encode("utf-8")), "text/csv")},
            headers=auth_headers,
        ).json()
        row = preview["rows"][0]
        assert row["fields"]["intake_vaccines"] == "ninguna"
        res = client.post(
            "/intake-import/apply",
            json={
                "overwrite": True,
                "items": [{"row_key": row["row_key"], "animal_id": animal.id, "fields": row["fields"]}],
            },
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text
        saved = client.get(f"/animals/{animal.id}", headers=auth_headers).json()
        assert saved["intake_vaccines"] == "ninguna"

    def test_user_cannot_import(self, client, user_headers):
        res = client.post(
            "/intake-import/preview",
            files={"files": ("PERROS.csv", io.BytesIO(DOG_CSV.encode("utf-8")), "text/csv")},
            headers=user_headers,
        )
        assert res.status_code in (401, 403)
