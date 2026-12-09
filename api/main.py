import json
import logging
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
import pika
import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field


app = FastAPI(title="MoonBoard — заявки на оценку трасс")
logger = logging.getLogger("uvicorn.error")

# допустимые координаты зацепок — A1–K18
Hold = Annotated[str, Field(pattern=r"^[A-K]([1-9]|1[0-8])$")]


class Route(BaseModel):
    start: list[Hold] = Field(min_length=1)
    middle: list[Hold]
    end: list[Hold] = Field(min_length=1)
    method: str = "Feet follow hands"


def open_db():
    return psycopg.connect(connect_timeout=5, row_factory=dict_row)


def send_job(prediction_id):
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])
    parameters.socket_timeout = 5
    parameters.stack_timeout = 10
    parameters.blocked_connection_timeout = 10

    # для каждой отправки открываем отдельное соединение
    with pika.BlockingConnection(parameters) as connection:
        channel = connection.channel()
        channel.queue_declare(
            queue="predictions", durable=True,
            arguments={"x-queue-type": "classic"},
        )

        # ждём подтверждения от RabbitMQ, что сообщение принято
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key="predictions",
            body=json.dumps({"id": prediction_id}),
            properties=pika.BasicProperties(delivery_mode=2),
            mandatory=True,
        )


@app.post("/predictions", status_code=202)
def create_prediction(route: Route):
    with open_db() as db:
        result = db.execute(
            "INSERT INTO predictions (route) VALUES (%s) RETURNING id",
            (Jsonb(route.model_dump()),),
        ).fetchone()
    prediction_id = result["id"]

    # передаём обработчику номер уже сохранённой заявки
    try:
        send_job(prediction_id)
    except (pika.exceptions.AMQPError, OSError) as exc:
        logger.exception("Ошибка отправки заявки %s", prediction_id)

        with open_db() as db:
            db.execute(
                "UPDATE predictions SET status = 'failed', error = %s "
                "WHERE id = %s AND status = 'queued'",
                ("Не удалось подтвердить отправку в очередь", prediction_id),
            )

        raise HTTPException(
            status_code=503,
            detail={"id": prediction_id, "message": "Ошибка отправки в очередь"},
        ) from exc

    return {"id": prediction_id, "status": "queued"}


@app.get("/predictions/{prediction_id}")
def get_prediction(prediction_id: int):
    # читаем текущий статус и результат из базы
    with open_db() as db:
        result = db.execute(
            "SELECT * FROM predictions WHERE id = %s", (prediction_id,),
        ).fetchone()

    if result is None:
        raise HTTPException(status_code=404, detail="Заявка не найдена")

    return result


@app.get("/predictions")
def list_predictions(limit: int = Query(default=100, ge=1, le=1000)):
    with open_db() as db:
        return db.execute(
            "SELECT * FROM predictions ORDER BY id DESC LIMIT %s",
            (limit,),
        ).fetchall()