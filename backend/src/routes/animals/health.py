import asyncio
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_user, get_current_admin
from src.database.session import get_db
from src.models.models import (
    LabResult,
    HealthRecord,
    Vaccine,
    VeterinaryProduct,
    VaccineCatalog,
    Deworming,
    Veterinarian,
    Animal,
)
from src.timezone_ar import today_ar

from .common import (
    logger,
    _parse_optional_int,
    _parse_date,
    _serialize_lab,
    _serialize_vaccine,
    _serialize_deworming,
)

router = APIRouter()


def _get_or_create_health_record(animal_id: int, db: Session) -> HealthRecord:
    record = db.query(HealthRecord).filter(HealthRecord.animal_id == animal_id).first()
    if not record:
        record = HealthRecord(animal_id=animal_id, creation_date=today_ar())
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


def _resolve_veterinarian_id(data: dict, db: Session) -> Optional[int]:
    vet_id = _parse_optional_int(data.get("veterinarian_id"))
    if not vet_id and data.get("veterinarian_name"):
        vet_name = str(data["veterinarian_name"]).strip()
        if vet_name:
            vet = db.query(Veterinarian).filter(Veterinarian.name == vet_name).first()
            if not vet:
                vet = Veterinarian(name=vet_name)
                db.add(vet)
                db.flush()
            vet_id = vet.id
    return vet_id


def _enrich_scan_vaccines(result: dict, catalog_list: list[dict]) -> dict:
    from src.services.vision_service import match_vaccine_catalog_id

    vaccines = result.get("vaccines")
    if not isinstance(vaccines, list) or not vaccines:
        single = {
            "vaccine_name": result.get("vaccine_name"),
            "lot_number": result.get("lot_number"),
            "date_administered": result.get("date_administered"),
            "next_due_date": result.get("next_due_date"),
            "veterinarian_name": result.get("veterinarian_name"),
        }
        if any(single.values()):
            vaccines = [single]
        else:
            vaccines = []

    enriched = []
    for item in vaccines:
        row = dict(item)
        row["vaccine_id"] = match_vaccine_catalog_id(row.get("vaccine_name"), catalog_list)
        enriched.append(row)

    result["vaccines"] = enriched
    result["count"] = len(enriched)
    if enriched:
        result.update(enriched[0])
    return result


def _build_vaccine(record_id: int, item: dict, db: Session, document_url: str = None) -> Vaccine:
    vaccine_id = _parse_optional_int(item.get("vaccine_id"))
    if not vaccine_id:
        raise HTTPException(status_code=400, detail="vaccine_id es obligatorio en cada vacuna")

    vet_id = _resolve_veterinarian_id(item, db)
    doc_url = document_url or item.get("document_url") or None

    return Vaccine(
        health_record_id=record_id,
        vaccine_id=vaccine_id,
        date_administered=_parse_date(item.get("date_administered"), today_ar()),
        next_due_date=_parse_date(item.get("next_due_date"), None),
        lot_number=(item.get("lot_number") or None),
        veterinarian_id=vet_id,
        document_url=doc_url,
    )


def _enrich_scan_deworming(result: dict, catalog_list: list[dict]) -> dict:
    from src.services.vision_service import match_product_catalog_id

    products = result.get("products")
    if not isinstance(products, list) or not products:
        single = {
            "product_name": result.get("product_name"),
            "product_type": result.get("product_type"),
            "date": result.get("date"),
            "next_due_date": result.get("next_due_date"),
            "lot_number": result.get("lot_number"),
        }
        if any(single.values()):
            products = [single]
        else:
            products = []

    enriched = []
    for item in products:
        row = dict(item)
        row["product_id"] = match_product_catalog_id(
            row.get("product_name"),
            catalog_list,
            preferred_type=row.get("product_type"),
        )
        enriched.append(row)

    result["products"] = enriched
    result["count"] = len(enriched)
    if enriched:
        result.update(enriched[0])
    return result


def _get_dewormings_by_type(animal_id: int, product_type: str, db: Session):
    return db.query(Deworming).join(VeterinaryProduct).options(
        joinedload(Deworming.product)
    ).filter(
        Deworming.animal_id == animal_id,
        VeterinaryProduct.type == product_type,
    ).order_by(Deworming.date.desc()).all()


@router.get("/{animal_id}/health_record")
def get_health_record(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(HealthRecord).filter(HealthRecord.animal_id == animal_id).first()
    if not record:
        record = HealthRecord(animal_id=animal_id, creation_date=today_ar())
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


@router.get("/{animal_id}/vaccines")
def get_vaccines(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(HealthRecord).filter(HealthRecord.animal_id == animal_id).first()
    if not record:
        return []
    items = db.query(Vaccine).options(
        joinedload(Vaccine.vaccine_catalog),
        joinedload(Vaccine.veterinarian),
    ).filter(Vaccine.health_record_id == record.id).order_by(Vaccine.date_administered.desc()).all()
    return [{
        "id": v.id,
        "vaccine_id": v.vaccine_id,
        "date_administered": v.date_administered.isoformat() if v.date_administered else None,
        "next_due_date": v.next_due_date.isoformat() if v.next_due_date else None,
        "lot_number": v.lot_number,
        "veterinarian_id": v.veterinarian_id,
        "veterinarian_name": v.veterinarian.name if v.veterinarian else None,
        "document_url": v.document_url,
        "vaccine_catalog": {"id": v.vaccine_catalog.id, "name": v.vaccine_catalog.name} if v.vaccine_catalog else None,
    } for v in items]


@router.post("/{animal_id}/vaccines")
def add_vaccine(animal_id: int, data: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = _get_or_create_health_record(animal_id, db)

    vaccine_id = _parse_optional_int(data.get("vaccine_id"))
    if not vaccine_id:
        raise HTTPException(status_code=400, detail="vaccine_id es obligatorio")

    vet_id = _resolve_veterinarian_id(data, db)

    vaccine = Vaccine(
        health_record_id=record.id,
        vaccine_id=vaccine_id,
        date_administered=_parse_date(data.get("date_administered"), today_ar()),
        next_due_date=_parse_date(data.get("next_due_date"), None),
        lot_number=(data.get("lot_number") or None),
        veterinarian_id=vet_id,
        document_url=(data.get("document_url") or None),
    )
    db.add(vaccine)
    db.commit()
    db.refresh(vaccine)
    vaccine = db.query(Vaccine).options(
        joinedload(Vaccine.vaccine_catalog),
        joinedload(Vaccine.veterinarian),
    ).filter(Vaccine.id == vaccine.id).first()
    return _serialize_vaccine(vaccine)


@router.post("/{animal_id}/vaccines/scan")
async def scan_vaccine_certificate(
    animal_id: int,
    file: UploadFile = File(...),
    engine: str = "auto",
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Escanea una imagen de vacuna y devuelve campos detectados (sin guardar)."""
    from src.services.vision_service import (
        scan_vaccine_image,
        ScanImageError,
        GroqUnavailableError,
        GroqRateLimitError,
    )

    animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")

    catalog = db.query(VaccineCatalog).all()
    catalog_list = [{"id": c.id, "name": c.name} for c in catalog]
    catalog_names = [c.name for c in catalog]

    try:
        result = await asyncio.to_thread(
            scan_vaccine_image,
            content,
            filename=file.filename or "vaccine.jpg",
            engine=engine,
            catalog_names=catalog_names,
        )
    except ScanImageError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except GroqRateLimitError as e:
        logger.warning("Escaneo vacuna rate limit sin fallback: %s", e)
        raise HTTPException(status_code=502, detail="scan_failed")
    except GroqUnavailableError as e:
        logger.warning("Escaneo vacuna Groq no disponible: %s", e)
        raise HTTPException(status_code=502, detail="scan_failed")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        if str(e) == "scan_failed":
            raise HTTPException(status_code=502, detail="scan_failed")
        raise HTTPException(status_code=502, detail="scan_failed")
    except Exception:
        logger.exception("Escaneo vacuna error inesperado")
        raise HTTPException(status_code=502, detail="scan_failed")

    return _enrich_scan_vaccines(result, catalog_list)


@router.post("/{animal_id}/dewormings/scan")
async def scan_deworming_product(
    animal_id: int,
    file: UploadFile = File(...),
    engine: str = "auto",
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Escanea una imagen de antiparasitario y devuelve campos detectados (sin guardar)."""
    from src.services.vision_service import (
        scan_deworming_image,
        ScanImageError,
        GroqUnavailableError,
        GroqRateLimitError,
    )

    animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")

    catalog = db.query(VeterinaryProduct).all()
    catalog_list = [{"id": c.id, "name": c.name, "type": c.type} for c in catalog]

    try:
        result = await asyncio.to_thread(
            scan_deworming_image,
            content,
            filename=file.filename or "deworming.jpg",
            engine=engine,
            catalog=catalog_list,
        )
    except ScanImageError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except GroqRateLimitError as e:
        logger.warning("Escaneo desparasitación rate limit sin fallback: %s", e)
        raise HTTPException(status_code=502, detail="scan_failed")
    except GroqUnavailableError as e:
        logger.warning("Escaneo desparasitación Groq no disponible: %s", e)
        raise HTTPException(status_code=502, detail="scan_failed")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        if str(e) == "scan_failed":
            raise HTTPException(status_code=502, detail="scan_failed")
        raise HTTPException(status_code=502, detail="scan_failed")
    except Exception:
        logger.exception("Escaneo desparasitación error inesperado")
        raise HTTPException(status_code=502, detail="scan_failed")

    return _enrich_scan_deworming(result, catalog_list)


@router.post("/{animal_id}/vaccines/bulk")
def add_vaccines_bulk(animal_id: int, data: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Registra varias vacunas a la vez (mismo documento opcional)."""
    items = data.get("vaccines") or []
    if not items:
        raise HTTPException(status_code=400, detail="Debes enviar al menos una vacuna")

    record = _get_or_create_health_record(animal_id, db)
    document_url = data.get("document_url") or None
    created_ids = []

    try:
        for item in items:
            vaccine = _build_vaccine(record.id, item, db, document_url=document_url)
            db.add(vaccine)
            db.flush()
            created_ids.append(vaccine.id)
    except HTTPException:
        db.rollback()
        raise

    db.commit()
    vaccines = db.query(Vaccine).options(
        joinedload(Vaccine.vaccine_catalog),
        joinedload(Vaccine.veterinarian),
    ).filter(Vaccine.id.in_(created_ids)).order_by(Vaccine.id.asc()).all()
    return {
        "created": [_serialize_vaccine(v) for v in vaccines],
        "count": len(vaccines),
    }


@router.post("/{animal_id}/vaccines/bulk-with-document")
async def add_vaccines_bulk_with_document(
    animal_id: int,
    file: UploadFile = File(...),
    vaccines: str = Form(...),
    db: Session = Depends(get_db),
):
    """Sube un certificado/libreta y registra varias vacunas con el mismo document_url."""
    import json as json_lib
    from src.services.storage_service import upload_bytes

    try:
        items = json_lib.loads(vaccines)
    except json_lib.JSONDecodeError:
        raise HTTPException(status_code=400, detail="vaccines debe ser un JSON válido")

    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="Debes enviar al menos una vacuna")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")

    from src.services.vision_service import prepare_file_for_storage
    storage_bytes, storage_name, storage_type = prepare_file_for_storage(
        content, file.filename or "cert.jpg", file.content_type
    )
    document_url = upload_bytes(
        storage_bytes,
        folder="vaccines",
        original_filename=storage_name,
        content_type=storage_type,
    )

    record = _get_or_create_health_record(animal_id, db)
    created_ids = []
    try:
        for item in items:
            vaccine = _build_vaccine(record.id, item, db, document_url=document_url)
            db.add(vaccine)
            db.flush()
            created_ids.append(vaccine.id)
    except HTTPException:
        db.rollback()
        raise

    db.commit()
    saved = db.query(Vaccine).options(
        joinedload(Vaccine.vaccine_catalog),
        joinedload(Vaccine.veterinarian),
    ).filter(Vaccine.id.in_(created_ids)).order_by(Vaccine.id.asc()).all()
    return {
        "created": [_serialize_vaccine(v) for v in saved],
        "count": len(saved),
        "document_url": document_url,
    }


@router.post("/{animal_id}/vaccines/with-document")
async def add_vaccine_with_document(
    animal_id: int,
    file: UploadFile = File(...),
    vaccine_id: int = Form(...),
    date_administered: str = Form(None),
    next_due_date: str = Form(None),
    lot_number: str = Form(None),
    veterinarian_id: str = Form(None),
    veterinarian_name: str = Form(None),
    db: Session = Depends(get_db),
):
    """Sube la foto del certificado a Storage y registra la vacuna con document_url."""
    from src.services.storage_service import upload_bytes

    if not vaccine_id:
        raise HTTPException(status_code=400, detail="vaccine_id es obligatorio")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")

    from src.services.vision_service import prepare_file_for_storage
    storage_bytes, storage_name, storage_type = prepare_file_for_storage(
        content, file.filename or "cert.jpg", file.content_type
    )
    document_url = upload_bytes(
        storage_bytes,
        folder="vaccines",
        original_filename=storage_name,
        content_type=storage_type,
    )

    record = _get_or_create_health_record(animal_id, db)
    data = {
        "veterinarian_id": veterinarian_id,
        "veterinarian_name": veterinarian_name,
    }
    vet_id = _resolve_veterinarian_id(data, db)

    vaccine = Vaccine(
        health_record_id=record.id,
        vaccine_id=int(vaccine_id),
        date_administered=_parse_date(date_administered, today_ar()),
        next_due_date=_parse_date(next_due_date, None),
        lot_number=(lot_number or None),
        veterinarian_id=vet_id,
        document_url=document_url,
    )
    db.add(vaccine)
    db.commit()
    db.refresh(vaccine)
    vaccine = db.query(Vaccine).options(
        joinedload(Vaccine.vaccine_catalog),
        joinedload(Vaccine.veterinarian),
    ).filter(Vaccine.id == vaccine.id).first()
    return _serialize_vaccine(vaccine)


@router.delete("/{animal_id}/vaccines/{vaccine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vaccine(animal_id: int, vaccine_id: int, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    record = db.query(HealthRecord).filter(HealthRecord.animal_id == animal_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Vacuna no encontrada")

    vaccine = db.query(Vaccine).filter(
        Vaccine.id == vaccine_id,
        Vaccine.health_record_id == record.id,
    ).first()
    if not vaccine:
        raise HTTPException(status_code=404, detail="Vacuna no encontrada")

    if vaccine.document_url:
        from src.services.storage_service import delete_by_url

        delete_by_url(vaccine.document_url)

    db.delete(vaccine)
    db.commit()
    return None


@router.get("/{animal_id}/internal_dewormings")
def get_internal_dewormings(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    items = _get_dewormings_by_type(animal_id, "INTERNAL", db)
    return [_serialize_deworming(i) for i in items]


@router.post("/{animal_id}/internal_dewormings")
def add_internal_deworming(animal_id: int, data: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    product_id = _parse_optional_int(data.get("product_id"))
    if not product_id:
        raise HTTPException(status_code=400, detail="product_id es obligatorio")
    item = Deworming(
        animal_id=animal_id,
        date=_parse_date(data.get("date"), today_ar()),
        product_id=product_id,
        next_due_date=_parse_date(data.get("next_due_date"), None),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    item = db.query(Deworming).options(joinedload(Deworming.product)).filter(Deworming.id == item.id).first()
    return _serialize_deworming(item)


@router.delete("/{animal_id}/internal_dewormings/{deworming_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_internal_deworming(
    animal_id: int,
    deworming_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    item = (
        db.query(Deworming)
        .join(VeterinaryProduct)
        .filter(
            Deworming.id == deworming_id,
            Deworming.animal_id == animal_id,
            VeterinaryProduct.type == "INTERNAL",
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Desparasitación interna no encontrada")
    db.delete(item)
    db.commit()
    return None


@router.get("/{animal_id}/external_dewormings")
def get_external_dewormings(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    items = _get_dewormings_by_type(animal_id, "EXTERNAL", db)
    return [_serialize_deworming(i) for i in items]


@router.post("/{animal_id}/external_dewormings")
def add_external_deworming(animal_id: int, data: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    product_id = _parse_optional_int(data.get("product_id"))
    if not product_id:
        raise HTTPException(status_code=400, detail="product_id es obligatorio")
    item = Deworming(
        animal_id=animal_id,
        date=_parse_date(data.get("date"), today_ar()),
        product_id=product_id,
        next_due_date=_parse_date(data.get("next_due_date"), None),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    item = db.query(Deworming).options(joinedload(Deworming.product)).filter(Deworming.id == item.id).first()
    return _serialize_deworming(item)


@router.delete("/{animal_id}/external_dewormings/{deworming_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_external_deworming(
    animal_id: int,
    deworming_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    item = (
        db.query(Deworming)
        .join(VeterinaryProduct)
        .filter(
            Deworming.id == deworming_id,
            Deworming.animal_id == animal_id,
            VeterinaryProduct.type == "EXTERNAL",
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Desparasitación externa no encontrada")
    db.delete(item)
    db.commit()
    return None


@router.get("/{animal_id}/lab_results")
def get_lab_results(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    items = db.query(LabResult).options(joinedload(LabResult.laboratory)).filter(LabResult.animal_id == animal_id).order_by(LabResult.date.desc()).all()
    return [_serialize_lab(i) for i in items]


@router.post("/{animal_id}/lab_results")
def add_lab_result(animal_id: int, data: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    laboratory_id = _parse_optional_int(data.get("laboratory_id"))
    if not laboratory_id:
        raise HTTPException(status_code=400, detail="laboratory_id es obligatorio")
    if not data.get("document_url"):
        raise HTTPException(status_code=400, detail="document_url es obligatorio")
    item = LabResult(
        animal_id=animal_id,
        date=_parse_date(data.get("date"), today_ar()),
        laboratory_id=laboratory_id,
        document_url=data["document_url"],
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    item = db.query(LabResult).options(joinedload(LabResult.laboratory)).filter(LabResult.id == item.id).first()
    return _serialize_lab(item)


@router.delete("/{animal_id}/lab_results/{lab_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lab_result(animal_id: int, lab_id: int, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    db_lab = db.query(LabResult).filter(LabResult.id == lab_id, LabResult.animal_id == animal_id).first()
    if not db_lab:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")

    from src.services.storage_service import delete_by_url

    delete_by_url(db_lab.document_url)

    db.delete(db_lab)
    db.commit()
    return None


@router.post("/{animal_id}/lab_results/upload")
async def upload_lab_result(
    animal_id: int,
    laboratory_id: int,
    files: List[UploadFile] = File(...),
    date: str = None,
    db: Session = Depends(get_db),
):
    """Sube uno o varios archivos de laboratorio (mismo tipo/fecha)."""
    from src.services.storage_service import upload_bytes

    if not files:
        raise HTTPException(status_code=400, detail="Debes seleccionar al menos un archivo")

    created = []
    errors = []
    lab_date = _parse_date(date, today_ar())

    for file in files:
        try:
            content = await file.read()
            if not content:
                errors.append(f"{file.filename or 'archivo'}: vacío")
                continue
            document_url = upload_bytes(
                content,
                folder="labs",
                original_filename=file.filename,
                content_type=file.content_type,
            )
            item = LabResult(
                animal_id=animal_id,
                date=lab_date,
                laboratory_id=laboratory_id,
                document_url=document_url,
            )
            db.add(item)
            db.flush()
            created.append(item.id)
        except Exception as e:
            errors.append(f"{file.filename or 'archivo'}: {e}")

    if not created:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo subir ningún archivo. {'; '.join(errors)}")

    db.commit()
    items = (
        db.query(LabResult)
        .options(joinedload(LabResult.laboratory))
        .filter(LabResult.id.in_(created))
        .order_by(LabResult.id.desc())
        .all()
    )
    return {
        "uploaded": [_serialize_lab(i) for i in items],
        "count": len(items),
        "errors": errors,
    }