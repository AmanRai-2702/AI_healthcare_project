from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError


def commit(db):
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, "Database operation unavailable; please retry.")
