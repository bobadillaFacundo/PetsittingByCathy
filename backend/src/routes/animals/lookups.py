from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.database.session import get_db
from src.models.models import Species, VeterinaryProduct, LaboratoryCatalog, VaccineCatalog

router = APIRouter()


@router.get("/species")
def get_species(db: Session = Depends(get_db)):
    species = db.query(Species).all()
    return [{"id": s.id, "name": s.name} for s in species]


@router.get("/breeds")
def get_breeds(species_id: int = None, db: Session = Depends(get_db)):
    from src.models.models import Breed

    query = db.query(Breed)
    if species_id:
        query = query.filter(Breed.species_id == species_id)
    breeds = query.all()
    return [{"id": b.id, "name": b.name, "species_id": b.species_id} for b in breeds]


@router.get("/catalogs/laboratories")
def get_laboratory_catalog(db: Session = Depends(get_db)):
    return db.query(LaboratoryCatalog).all()


@router.get("/catalogs/products")
def get_product_catalog(db: Session = Depends(get_db)):
    return db.query(VeterinaryProduct).all()


@router.get("/catalogs/vaccines")
def get_vaccine_catalog(db: Session = Depends(get_db)):
    return db.query(VaccineCatalog).all()


@router.get("/veterinarians")
def get_veterinarians(db: Session = Depends(get_db)):
    from src.models.models import Veterinarian

    vets = db.query(Veterinarian).all()
    return [{"id": v.id, "name": v.name} for v in vets]