import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.dependencies.auth import CurrentUser
from app.schemas.common import ApiResponse
from app.schemas.quotation import QuotationRequest, QuotationTotals
from app.services.quotation_service import calculate_quotation, create_quotation_pdf

router = APIRouter(
    prefix="/quotations",
    tags=["Quotations"],
)


# "actor: CurrentUser" makes both endpoints require a logged-in user.


@router.post("/calculate", response_model=ApiResponse[QuotationTotals])
def calculate(payload: QuotationRequest, actor: CurrentUser):
    """Work out line amounts, discount, tax and total for a quotation."""
    try:
        totals = calculate_quotation(payload.model_dump())
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))
    return ApiResponse[QuotationTotals](
        message="Quotation calculated successfully",
        data=QuotationTotals(**totals),
    )


@router.post("/pdf")
def download_pdf(payload: QuotationRequest, actor: CurrentUser):
    """Return the quotation as a PDF file."""
    try:
        pdf = create_quotation_pdf(payload.model_dump())
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))
    safe_number = re.sub(r"[^A-Za-z0-9_-]", "_", payload.quotation_number)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="quotation_{safe_number}.pdf"'},
    )
