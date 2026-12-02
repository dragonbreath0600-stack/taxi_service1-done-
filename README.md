# Сервис такси

FastAPI + SQLAlchemy (SQLite) + SSE, фронтенд на чистом JS.

Запуск:

    pip install -r requirements.txt
    uvicorn main:app --reload

Откройте http://127.0.0.1:8000

Тесты:

    pip install -r requirements-dev.txt
    pytest -v

Тесты используют чистую in-memory БД и случайные данные (пользователи, заказы, отклики создаются автоматически).
