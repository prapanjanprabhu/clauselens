from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import limits
from ..database import get_db
from ..models import Block
from ..schemas import ClauseSide, CompareIn, CompareOut
from ..security import session_owner
from ..services.citations import occurrence_for_blocks
from ..services.clauses import split_clauses
from ..services.comparison import compare, summarize
from .documents import owned_document, ready_blocks

router = APIRouter(prefix="/api", tags=["comparison"])

MAX_CLAUSES = 1500


def _side(clause, parts: list[dict], blocks: dict[int, Block]) -> ClauseSide | None:
    if clause is None:
        return None
    return ClauseSide(
        number=clause.number,
        title=clause.title,
        parts=parts,
        location=occurrence_for_blocks([blocks[o] for o in clause.blocks]),
    )


@router.post("/compare", response_model=CompareOut)
def compare_documents(
    body: CompareIn,
    request: Request,
    owner: str = Depends(session_owner),
    db: Session = Depends(get_db),
):
    limits.check("compare_address", limits.client_address(request))
    if body.old_id == body.new_id:
        raise HTTPException(422, "Choose two different documents.")
    documents = [owned_document(i, owner, db) for i in (body.old_id, body.new_id)]
    old_blocks, new_blocks = (ready_blocks(d, db) for d in documents)
    old, new = split_clauses(old_blocks), split_clauses(new_blocks)
    if max(len(old), len(new)) > MAX_CLAUSES:
        raise HTTPException(422, "These documents have too many clauses to compare.")
    changes, unchanged = compare(old, new)
    by_old, by_new = ({b.ordinal: b for b in blocks} for blocks in (old_blocks, new_blocks))
    return CompareOut(
        unchanged=unchanged,
        summary=summarize(changes),
        warnings=[
            f"{d.filename}: {len(d.unreadable_pages)} image-only page(s) were not compared."
            for d in documents
            if d.unreadable_pages
        ],
        changes=[
            {
                "type": c["type"],
                "significance": c["significance"],
                "reasons": c["reasons"],
                "old": _side(c["old"], c["old_parts"], by_old),
                "new": _side(c["new"], c["new_parts"], by_new),
            }
            for c in changes
        ],
    )
