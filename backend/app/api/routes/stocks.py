from fastapi import APIRouter, Response
from app.services.stocks_analytics_service import get_stocks_dashboard_data

router = APIRouter(prefix="/stocks", tags=["Stocks Volume & Heavyweights"])


@router.get("/dashboard")
async def get_stocks_dashboard(response: Response):
    """Return Top 7 NIFTY 50 Heavyweights and Banking Sector Leaders from one shared market store."""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return await get_stocks_dashboard_data()
