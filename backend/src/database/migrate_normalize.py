"""
Migración de normalización de la BDD.
Ejecutar una vez después de actualizar modelos:

    python -m src.database.migrate_normalize
"""

from sqlalchemy import inspect, text
from src.database.session import engine, SessionLocal, Base, iter_ddl_engines
from src.models import models
from src.services.tag_helpers import parse_csv_values, set_tag_variants, set_color_keywords, set_dictionary_synonyms

_ddl_engine = None


def run_ddl(sql: str) -> None:
    """DDL en conexión de sesión/directa. Si una URL falla, prueba la siguiente."""
    global _ddl_engine
    errors: list[str] = []
    engines = []
    if _ddl_engine is not None:
        engines.append(_ddl_engine)
    try:
        engines.extend(iter_ddl_engines())
    except Exception as exc:
        errors.append(str(exc))

    seen = set()
    for candidate in engines:
        ident = id(candidate)
        if ident in seen:
            continue
        seen.add(ident)
        try:
            with candidate.connect() as conn:
                conn.execute(text(sql))
            _ddl_engine = candidate
            return
        except Exception as exc:
            errors.append(str(exc))
            print(f"[DDL] falló {sql[:90]}: {exc}")

    try:
        with engine.begin() as conn:
            conn.execute(text(sql))
        return
    except Exception as exc:
        errors.append(str(exc))
    raise RuntimeError("DDL falló en todas las URLs: " + " | ".join(errors[-3:]))


def column_exists(inspector, table: str, column: str) -> bool:
    if table not in inspector.get_table_names():
        return False
    return column in {c["name"] for c in inspector.get_columns(table)}


def table_exists(inspector, table: str) -> bool:
    return table in inspector.get_table_names()


def _ensure_schema_migrations_table(inspector) -> None:
    if not table_exists(inspector, "schema_migrations"):
        run_ddl(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name VARCHAR(255) PRIMARY KEY, "
            "applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )


def _migration_applied(db, name: str) -> bool:
    row = db.execute(
        text("SELECT 1 FROM schema_migrations WHERE name = :name"),
        {"name": name},
    ).fetchone()
    return row is not None


def _mark_migration_applied(db, name: str) -> None:
    db.execute(
        text("INSERT INTO schema_migrations (name) VALUES (:name) ON CONFLICT (name) DO NOTHING"),
        {"name": name},
    )
    db.commit()


def _migrate_reservations_for_other_activities(db, inspector) -> None:
    """species_id + animal_id nullable para Otras actividades sin paciente."""
    if not table_exists(inspector, "reservations"):
        return

    _ensure_schema_migrations_table(inspector)
    inspector = inspect(engine)

    if not column_exists(inspector, "reservations", "species_id"):
        print("Agregando reservations.species_id...")
        run_ddl(
            "ALTER TABLE reservations "
            "ADD COLUMN IF NOT EXISTS species_id INTEGER REFERENCES species(id)"
        )
        print("  OK reservations.species_id")

    inspector = inspect(engine)
    nullable = False
    for col in inspector.get_columns("reservations"):
        if col["name"] == "animal_id":
            nullable = col.get("nullable", False)
            break

    if not nullable and not _migration_applied(db, "reservations_nullable_animal"):
        print("Permitiendo animal_id NULL en reservations...")
        run_ddl("ALTER TABLE reservations ALTER COLUMN animal_id DROP NOT NULL")
        _mark_migration_applied(db, "reservations_nullable_animal")
        print("  OK reservations.animal_id nullable")
    elif nullable and not _migration_applied(db, "reservations_nullable_animal"):
        _mark_migration_applied(db, "reservations_nullable_animal")


def _migrate_weight_records(db, inspector) -> None:
    if not table_exists(inspector, "weight_records"):
        print("Creando weight_records...")
        run_ddl(
            "CREATE TABLE IF NOT EXISTS weight_records ("
            "id SERIAL PRIMARY KEY, "
            "animal_id INTEGER NOT NULL REFERENCES animals(id), "
            "kg DOUBLE PRECISION NOT NULL, "
            "recorded_at TIMESTAMP NOT NULL, "
            "source VARCHAR DEFAULT 'ficha', "
            "report_id INTEGER REFERENCES reports(id)"
            ")"
        )
        run_ddl("CREATE INDEX IF NOT EXISTS ix_weight_records_animal_id ON weight_records (animal_id)")
        print("  OK weight_records")

    _ensure_schema_migrations_table(inspector)
    if _migration_applied(db, "weight_records_from_reports"):
        return

    from src.models.models import EventType, Report, ReportEvent
    from src.services.weight_helpers import record_weight

    peso_type = db.query(EventType).filter(EventType.name.ilike("peso")).first()
    if peso_type:
        events = (
            db.query(ReportEvent, Report)
            .join(Report, ReportEvent.report_id == Report.id)
            .filter(ReportEvent.event_type_id == peso_type.id)
            .order_by(Report.created_at.asc())
            .all()
        )
        for event, report in events:
            record_weight(
                db,
                report.animal_id,
                event.value,
                source="reporte",
                report_id=report.id,
                recorded_at=report.created_at,
            )
        db.commit()
    _mark_migration_applied(db, "weight_records_from_reports")
    print("  OK backfill weight_records")


def _migrate_animal_care_profile(inspector) -> None:
    """Tabla aparte animal_care_profiles: columnas + una fila por animal."""
    if not table_exists(inspector, "animals"):
        return
    if not table_exists(inspector, "animal_care_profiles"):
        print("animal_care_profiles aún no existe; se crea con metadata.create_all")
        return

    # create_all no agrega columnas nuevas a tablas ya existentes
    care_columns = {
        "is_escapist": "BOOLEAN DEFAULT FALSE NOT NULL",
        "has_attachment_issues": "BOOLEAN DEFAULT FALSE NOT NULL",
        "dog_sociability": "VARCHAR",
        "needs_medication": "BOOLEAN DEFAULT FALSE NOT NULL",
        "needs_diapers": "BOOLEAN DEFAULT FALSE NOT NULL",
        "needs_isolation": "BOOLEAN DEFAULT FALSE NOT NULL",
        "needs_muzzle": "BOOLEAN DEFAULT FALSE NOT NULL",
        "has_special_diet": "BOOLEAN DEFAULT FALSE NOT NULL",
        "care_notes": "TEXT",
        "housing_type": "VARCHAR",
        "aversive_to_people": "BOOLEAN DEFAULT FALSE NOT NULL",
        "aversive_to_dogs": "BOOLEAN DEFAULT FALSE NOT NULL",
        "has_bitten_people": "BOOLEAN DEFAULT FALSE NOT NULL",
        "has_bitten_dogs": "BOOLEAN DEFAULT FALSE NOT NULL",
        "bites_often": "BOOLEAN DEFAULT FALSE NOT NULL",
        "lives_with_dogs": "BOOLEAN DEFAULT FALSE NOT NULL",
        "lives_with_dogs_count": "INTEGER",
        "plays_with_dogs": "BOOLEAN DEFAULT FALSE NOT NULL",
        "familiar_with_animals": "VARCHAR",
        "fears": "TEXT",
        "destroys_things": "BOOLEAN DEFAULT FALSE NOT NULL",
        "destroys_what": "VARCHAR",
        "likes_water": "BOOLEAN DEFAULT FALSE NOT NULL",
        "likes_pool": "BOOLEAN DEFAULT FALSE NOT NULL",
        "food_brand": "VARCHAR",
        "food_amount": "VARCHAR",
        "food_times_per_day": "VARCHAR",
        "special_diet_details": "TEXT",
        "intake_vaccines": "TEXT",
        "intake_dewormed_internal": "BOOLEAN DEFAULT FALSE NOT NULL",
        "intake_dewormed_external": "BOOLEAN DEFAULT FALSE NOT NULL",
        "intake_medication": "TEXT",
        "allergies": "TEXT",
        "health_issues": "TEXT",
        "walks_outside_neighborhood": "BOOLEAN DEFAULT FALSE NOT NULL",
        "contact_name": "VARCHAR",
        "contact_phone": "VARCHAR",
        "contact_email": "VARCHAR",
        "contact_notes": "TEXT",
    }
    for col_name, col_type in care_columns.items():
        inspector = inspect(engine)
        if not column_exists(inspector, "animal_care_profiles", col_name):
            print(f"Agregando animal_care_profiles.{col_name}...")
            run_ddl(
                f"ALTER TABLE animal_care_profiles ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
            )

    bool_cols = (
        "is_escapist", "has_attachment_issues", "needs_medication", "needs_diapers",
        "needs_isolation", "needs_muzzle", "has_special_diet", "aversive_to_people",
        "aversive_to_dogs", "has_bitten_people", "has_bitten_dogs", "bites_often",
        "lives_with_dogs", "plays_with_dogs", "destroys_things", "likes_water",
        "likes_pool", "intake_dewormed_internal", "intake_dewormed_external",
        "walks_outside_neighborhood",
    )
    col_list = "animal_id, " + ", ".join(bool_cols)
    false_list = ", ".join(["FALSE"] * len(bool_cols))
    run_ddl(
        f"INSERT INTO animal_care_profiles ({col_list}) "
        f"SELECT a.id, {false_list} FROM animals a "
        "WHERE NOT EXISTS ("
        "  SELECT 1 FROM animal_care_profiles p WHERE p.animal_id = a.id"
        ")"
    )
    print("  OK animal_care_profiles (columnas + filas por animal)")


def _migrate_medication_start_date(inspector) -> None:
    """Ancla el tratamiento al día de carga (día 1), no a 'hoy' al ver el calendario."""
    if not table_exists(inspector, "animal_medications"):
        return
    if column_exists(inspector, "animal_medications", "start_date"):
        return
    print("Agregando animal_medications.start_date...")
    run_ddl("ALTER TABLE animal_medications ADD COLUMN IF NOT EXISTS start_date DATE")
    # Existentes: anclar a hoy para no regenerar ventanas que se corren cada día
    run_ddl(
        "UPDATE animal_medications "
        "SET start_date = CURRENT_DATE "
        "WHERE start_date IS NULL"
    )
    print("  OK animal_medications.start_date")


def _migrate_reservation_recurrence(inspector) -> None:
    if not table_exists(inspector, "reservations"):
        return
    if not column_exists(inspector, "reservations", "recurrence"):
        print("Agregando reservations.recurrence...")
        run_ddl("ALTER TABLE reservations ADD COLUMN IF NOT EXISTS recurrence VARCHAR DEFAULT 'none'")
        print("  OK reservations.recurrence")
    inspector = inspect(engine)
    if not column_exists(inspector, "reservations", "recurrence_until"):
        print("Agregando reservations.recurrence_until...")
        run_ddl("ALTER TABLE reservations ADD COLUMN IF NOT EXISTS recurrence_until DATE")
        print("  OK reservations.recurrence_until")
    inspector = inspect(engine)
    if not column_exists(inspector, "reservations", "series_id"):
        print("Agregando reservations.series_id...")
        run_ddl("ALTER TABLE reservations ADD COLUMN IF NOT EXISTS series_id VARCHAR")
        run_ddl("CREATE INDEX IF NOT EXISTS ix_reservations_series_id ON reservations (series_id)")
        print("  OK reservations.series_id")


def migrate():
    print("Creando tablas nuevas si no existen...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    inspector = inspect(engine)

    try:
        # --- 1. TagSet variants CSV -> tag_variants ---
        if column_exists(inspector, "tag_sets", "variants"):
            print("Migrando tag_sets.variants -> tag_variants...")
            rows = db.execute(text("SELECT id, variants FROM tag_sets WHERE variants IS NOT NULL")).fetchall()
            for row_id, variants_csv in rows:
                tag = db.query(models.TagSet).filter(models.TagSet.id == row_id).first()
                if tag and not tag.variants_rel:
                    set_tag_variants(db, tag, parse_csv_values(variants_csv))
            db.commit()
            db.execute(text("ALTER TABLE tag_sets DROP COLUMN IF EXISTS variants"))
            db.commit()
            print("  OK tag_variants")

        # --- 2. ColorRule keywords CSV -> color_rule_keywords ---
        if column_exists(inspector, "color_rules", "keywords"):
            print("Migrando color_rules.keywords -> color_rule_keywords...")
            rows = db.execute(text("SELECT id, keywords FROM color_rules WHERE keywords IS NOT NULL")).fetchall()
            for row_id, keywords_csv in rows:
                rule = db.query(models.ColorRule).filter(models.ColorRule.id == row_id).first()
                if rule and not rule.keywords_rel:
                    set_color_keywords(db, rule, parse_csv_values(keywords_csv))
            db.commit()
            db.execute(text("ALTER TABLE color_rules DROP COLUMN IF EXISTS keywords"))
            db.commit()
            print("  OK color_rule_keywords")

        # --- 3. DataDictionary synonyms CSV -> data_dictionary_synonyms ---
        if column_exists(inspector, "data_dictionary", "synonyms"):
            print("Migrando data_dictionary.synonyms -> data_dictionary_synonyms...")
            rows = db.execute(text("SELECT id, synonyms FROM data_dictionary WHERE synonyms IS NOT NULL")).fetchall()
            for row_id, synonyms_csv in rows:
                entry = db.query(models.DataDictionary).filter(models.DataDictionary.id == row_id).first()
                if entry and not entry.synonyms_rel:
                    set_dictionary_synonyms(db, entry, parse_csv_values(synonyms_csv))
            db.commit()
            db.execute(text("ALTER TABLE data_dictionary DROP COLUMN IF EXISTS synonyms"))
            db.commit()
            print("  OK data_dictionary_synonyms")

        # --- 4. Unificar desparasitaciones ---
        if table_exists(inspector, "dewormings"):
            count = db.query(models.Deworming).count()
            if count == 0:
                if table_exists(inspector, "internal_dewormings"):
                    print("Migrando internal_dewormings -> dewormings...")
                    rows = db.execute(text(
                        "SELECT animal_id, product_id, date, next_due_date FROM internal_dewormings"
                    )).fetchall()
                    for animal_id, product_id, date, next_due in rows:
                        db.add(models.Deworming(
                            animal_id=animal_id, product_id=product_id,
                            date=date, next_due_date=next_due,
                        ))
                    db.commit()
                if table_exists(inspector, "external_dewormings"):
                    print("Migrando external_dewormings -> dewormings...")
                    rows = db.execute(text(
                        "SELECT animal_id, product_id, date, next_due_date FROM external_dewormings"
                    )).fetchall()
                    for animal_id, product_id, date, next_due in rows:
                        db.add(models.Deworming(
                            animal_id=animal_id, product_id=product_id,
                            date=date, next_due_date=next_due,
                        ))
                    db.commit()
                if table_exists(inspector, "internal_dewormings"):
                    db.execute(text("DROP TABLE IF EXISTS internal_dewormings CASCADE"))
                if table_exists(inspector, "external_dewormings"):
                    db.execute(text("DROP TABLE IF EXISTS external_dewormings CASCADE"))
                db.commit()
                print("  OK dewormings")

        # --- 5. Vaccines veterinarian_name -> veterinarian_id ---
        if column_exists(inspector, "vaccines", "veterinarian_name"):
            print("Migrando vaccines.veterinarian_name -> veterinarian_id...")
            rows = db.execute(text(
                "SELECT id, veterinarian_name FROM vaccines WHERE veterinarian_name IS NOT NULL AND veterinarian_name != ''"
            )).fetchall()
            for vac_id, vet_name in rows:
                vet = db.query(models.Veterinarian).filter(models.Veterinarian.name == vet_name).first()
                if not vet:
                    vet = models.Veterinarian(name=vet_name)
                    db.add(vet)
                    db.flush()
                db.execute(text(
                    "UPDATE vaccines SET veterinarian_id = :vid WHERE id = :id"
                ), {"vid": vet.id, "id": vac_id})
            db.commit()
            db.execute(text("ALTER TABLE vaccines DROP COLUMN IF EXISTS veterinarian_name"))
            db.commit()
            print("  OK vaccines.veterinarian_id")
        elif not column_exists(inspector, "vaccines", "veterinarian_id"):
            db.execute(text("ALTER TABLE vaccines ADD COLUMN IF NOT EXISTS veterinarian_id INTEGER REFERENCES veterinarians(id)"))
            db.commit()

        # --- 6. CriticalAlert: quitar message redundante ---
        if column_exists(inspector, "critical_alerts", "message"):
            print("Eliminando critical_alerts.message (redundante)...")
            db.execute(text("ALTER TABLE critical_alerts DROP COLUMN IF EXISTS message"))
            db.commit()
            print("  OK critical_alerts")

        # --- 7. Deduplicar antes de constraints UNIQUE ---
        print("Deduplicando report_events (report_id + event_type_id)...")
        dupes = db.execute(text("""
            SELECT report_id, event_type_id, MIN(id) as keep_id
            FROM report_events
            GROUP BY report_id, event_type_id
            HAVING COUNT(*) > 1
        """)).fetchall()
        for report_id, event_type_id, keep_id in dupes:
            db.execute(text("""
                DELETE FROM report_events
                WHERE report_id = :rid AND event_type_id = :etid AND id != :keep
            """), {"rid": report_id, "etid": event_type_id, "keep": keep_id})
        db.commit()

        # --- 8. Seed color rules si vacío ---
        if db.query(models.ColorRule).count() == 0:
            print("Sembrando reglas de color por defecto...")
            defaults = [
                ("red", "exact", ["no", "nada", "ninguno"]),
                ("red", "partial", ["sangre", "líquido", "diarrea", "vomito"]),
                ("yellow", "exact", ["poco", "un poco", "mitad", "regular", "blanda"]),
                ("yellow", "partial", ["observación", "observacion"]),
            ]
            for color, match_type, keywords in defaults:
                rule = models.ColorRule(color=color, match_type=match_type)
                db.add(rule)
                db.flush()
                set_color_keywords(db, rule, keywords)
            db.commit()

        # --- is_daycare en animals ---
        inspector = inspect(engine)
        if table_exists(inspector, "animals") and not column_exists(inspector, "animals", "is_daycare"):
            print("Agregando animals.is_daycare...")
            db.execute(text("ALTER TABLE animals ADD COLUMN is_daycare BOOLEAN DEFAULT TRUE NOT NULL"))
            db.commit()
            print("  OK animals.is_daycare (existentes = guardería)")

        # --- Perfil físico / rescate / características ---
        inspector = inspect(engine)
        if table_exists(inspector, "animals"):
            animal_cols = {
                "coat_color": "VARCHAR",
                "is_rescue": "BOOLEAN DEFAULT FALSE NOT NULL",
                "age_years": "DOUBLE PRECISION",
                "age_estimate_min": "DOUBLE PRECISION",
                "age_estimate_max": "DOUBLE PRECISION",
                "is_simil_breed": "BOOLEAN DEFAULT FALSE NOT NULL",
                "is_blind": "BOOLEAN DEFAULT FALSE NOT NULL",
                "is_deaf": "BOOLEAN DEFAULT FALSE NOT NULL",
                "no_smell": "BOOLEAN DEFAULT FALSE NOT NULL",
                "has_neurological": "BOOLEAN DEFAULT FALSE NOT NULL",
                "has_involuntary_movements": "BOOLEAN DEFAULT FALSE NOT NULL",
            }
            added = []
            for col, ddl in animal_cols.items():
                if not column_exists(inspector, "animals", col):
                    db.execute(text(f"ALTER TABLE animals ADD COLUMN {col} {ddl}"))
                    added.append(col)
            if added:
                db.commit()
                print(f"  OK animals perfil: {', '.join(added)}")

        # --- Observaciones: report_id, user_id en animal_observations ---
        inspector = inspect(engine)
        if table_exists(inspector, "animal_observations"):
            obs_cols = {
                "report_id": "INTEGER REFERENCES reports(id) ON DELETE CASCADE",
                "user_id": "INTEGER REFERENCES users(id)",
            }
            added_obs = []
            for col, ddl in obs_cols.items():
                if not column_exists(inspector, "animal_observations", col):
                    db.execute(text(f"ALTER TABLE animal_observations ADD COLUMN {col} {ddl}"))
                    added_obs.append(col)
            if added_obs:
                db.commit()
                print(f"  OK animal_observations: {', '.join(added_obs)}")

        # --- Attachments: observation_id (entidad débil de observación) ---
        inspector = inspect(engine)
        if table_exists(inspector, "attachments") and not column_exists(inspector, "attachments", "observation_id"):
            print("Agregando attachments.observation_id...")
            db.execute(text(
                "ALTER TABLE attachments ADD COLUMN observation_id INTEGER "
                "REFERENCES animal_observations(id) ON DELETE CASCADE"
            ))
            db.commit()
            print("  OK attachments.observation_id")

        # --- Reservas: corregir fechas guardadas como UTC naive (una sola vez) ---
        inspector = inspect(engine)
        if table_exists(inspector, "reservations"):
            if not table_exists(inspector, "schema_migrations"):
                db.execute(text(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "name VARCHAR(255) PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
                ))
                db.commit()
            already = db.execute(text(
                "SELECT 1 FROM schema_migrations WHERE name = 'reservations_utc_to_ar'"
            )).fetchone()
            if not already:
                print("Corrigiendo reservations: UTC naive -> hora Argentina...")
                db.execute(text("""
                    UPDATE reservations
                    SET start_date = (start_date AT TIME ZONE 'UTC') AT TIME ZONE 'America/Argentina/Buenos_Aires',
                        end_date = (end_date AT TIME ZONE 'UTC') AT TIME ZONE 'America/Argentina/Buenos_Aires'
                    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
                """))
                db.execute(text(
                    "INSERT INTO schema_migrations (name) VALUES ('reservations_utc_to_ar')"
                ))
                db.commit()
                print("  OK reservations timezone")

        # --- Reservas: species_id y animal_id opcional (Otras actividades) ---
        inspector = inspect(engine)
        _migrate_reservations_for_other_activities(db, inspector)

        # --- Reservas: recurrencia (diaria / semanal / mensual / anual) ---
        inspector = inspect(engine)
        _migrate_reservation_recurrence(inspector)

        # --- Animales: peso en kg ---
        inspector = inspect(engine)
        if table_exists(inspector, "animals") and not column_exists(inspector, "animals", "weight_kg"):
            print("Agregando animals.weight_kg...")
            run_ddl("ALTER TABLE animals ADD COLUMN IF NOT EXISTS weight_kg DOUBLE PRECISION")
            print("  OK animals.weight_kg")

        inspector = inspect(engine)
        _migrate_weight_records(db, inspector)

        inspector = inspect(engine)
        _migrate_animal_care_profile(inspector)

        inspector = inspect(engine)
        _migrate_medication_start_date(inspector)

        # --- Consumo IA: latencia por llamada (STT/NLP) ---
        inspector = inspect(engine)
        if table_exists(inspector, "ai_usage_logs") and not column_exists(
            inspector, "ai_usage_logs", "duration_ms"
        ):
            print("Agregando ai_usage_logs.duration_ms...")
            run_ddl("ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS duration_ms INTEGER")
            print("  OK ai_usage_logs.duration_ms")

        # --- Vacunas: foto/certificado asociado ---
        inspector = inspect(engine)
        if table_exists(inspector, "vaccines") and not column_exists(inspector, "vaccines", "document_url"):
            print("Agregando vaccines.document_url...")
            run_ddl("ALTER TABLE vaccines ADD COLUMN IF NOT EXISTS document_url VARCHAR")
            print("  OK vaccines.document_url")

        # --- Portal dueño (guardería): token + nota pública ---
        inspector = inspect(engine)
        if table_exists(inspector, "animals"):
            if not column_exists(inspector, "animals", "owner_share_token"):
                print("Agregando animals.owner_share_token...")
                run_ddl("ALTER TABLE animals ADD COLUMN IF NOT EXISTS owner_share_token VARCHAR")
                run_ddl(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_animals_owner_share_token "
                    "ON animals (owner_share_token)"
                )
                print("  OK animals.owner_share_token")
            if not column_exists(inspector, "animals", "owner_public_note"):
                print("Agregando animals.owner_public_note...")
                run_ddl("ALTER TABLE animals ADD COLUMN IF NOT EXISTS owner_public_note TEXT")
                print("  OK animals.owner_public_note")

        # --- Mensajes portal dueño: foto temporal del chat ---
        inspector = inspect(engine)
        if table_exists(inspector, "owner_share_messages"):
            if not column_exists(inspector, "owner_share_messages", "image_url"):
                print("Agregando owner_share_messages.image_url...")
                run_ddl("ALTER TABLE owner_share_messages ADD COLUMN IF NOT EXISTS image_url VARCHAR")
                print("  OK owner_share_messages.image_url")
            if not column_exists(inspector, "owner_share_messages", "media_type"):
                print("Agregando owner_share_messages.media_type...")
                run_ddl("ALTER TABLE owner_share_messages ADD COLUMN IF NOT EXISTS media_type VARCHAR")
                print("  OK owner_share_messages.media_type")
            # body puede ser null si el mensaje es solo media
            try:
                run_ddl("ALTER TABLE owner_share_messages ALTER COLUMN body DROP NOT NULL")
            except Exception:
                pass

        from src.services.tag_helpers import ensure_optional_tag_sets
        print("Verificando conjuntos opcionales (Peso)...")
        ensure_optional_tag_sets(db)
        print("  OK conjuntos opcionales")

        # --- Usuario Cathy: rotación de contraseña (una sola vez) ---
        if table_exists(inspector, "users"):
            if not table_exists(inspector, "schema_migrations"):
                db.execute(text(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "name VARCHAR(255) PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
                ))
                db.commit()
            already = db.execute(text(
                "SELECT 1 FROM schema_migrations WHERE name = 'cathy_password_reset_20261113'"
            )).fetchone()
            if not already:
                print("Actualizando contraseña del usuario Cathy...")
                # Hash bcrypt de la nueva clave (no se guarda la clave en texto plano)
                new_hash = "$2a$10$dBS0jWSF8Y2tRpyb0s1bTOor4OkJHKfiHWP6c00.1Xschx1QCowX."
                updated = db.execute(
                    text(
                        "UPDATE users SET password_hash = :ph "
                        "WHERE lower(name) = 'cathy'"
                    ),
                    {"ph": new_hash},
                )
                db.execute(text(
                    "INSERT INTO schema_migrations (name) VALUES ('cathy_password_reset_20261113')"
                ))
                db.commit()
                print(f"  OK Cathy password reset ({updated.rowcount} fila/s)")

        print("\nMigración completada. Reinicia el backend.")
    except Exception as e:
        db.rollback()
        print(f"ERROR en migración: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
