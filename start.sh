# запуск на безкоштовному Render: там немає pre-deploy і окремого робітника, тому все в одному контейнері
export DATABASE_URL=$(echo "$DATABASE_URL" | sed -E 's#^postgres(ql)?://#postgresql+asyncpg://#')
alembic upgrade head || exit 1
dramatiq app.worker --processes 1 --threads 2 &
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-lame-duck 2 --timeout-graceful-shutdown 5
