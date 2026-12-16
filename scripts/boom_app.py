# застосунок сервісу плюс тимчасовий /boom для перевірки обробника Exception наживо
# запуск: uv run uvicorn scripts.boom_app:app --port 8000
from app.main import app


@app.get("/boom", include_in_schema=False)
async def boom() -> None:
    raise ZeroDivisionError("division by zero у тимчасовому маршруті")
