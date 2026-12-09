import json
import os

import joblib
import pika
import psycopg
from psycopg.rows import dict_row


# загружаем обученную модель
model = joblib.load("model.joblib")
print("Модель загружена")


def process_prediction(prediction_id):
    with psycopg.connect(connect_timeout=5, row_factory=dict_row) as db:
        prediction = db.execute(
            "SELECT route, status FROM predictions WHERE id = %s FOR UPDATE",
            (prediction_id,),
        ).fetchone()

        if prediction is None:
            return f"Заявка {prediction_id} не найдена"

        if prediction["status"] != "queued":
            return f"Заявка {prediction_id} уже обработана — пропускаем"

        try:
            grade = str(model.predict([prediction["route"]])[0])
            status = "done"
            error = None
        except Exception as exc:
            grade = None
            status = "failed"
            error = str(exc) or type(exc).__name__

        # сохраняем результат или ошибку
        db.execute(
            "UPDATE predictions "
            "SET status = %s, predicted_grade = %s, error = %s WHERE id = %s",
            (status, grade, error, prediction_id),
        )

    return f"Заявка {prediction_id}: {status}, категория={grade}, ошибка={error}"


def on_message(channel, method, properties, body):
    try:
        prediction_id = json.loads(body)["id"]

        if type(prediction_id) is not int or not 0 < prediction_id < 2**63:
            raise ValueError("Некорректный id")

    except (ValueError, KeyError, TypeError):
        print("Пропущено некорректное сообщение из очереди")
        channel.basic_reject(
            delivery_tag=method.delivery_tag,
            requeue=False,
        )
        return

    result = process_prediction(prediction_id)
    print(result)

    channel.basic_ack(delivery_tag=method.delivery_tag)


def main():
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])
    parameters.socket_timeout = 5
    parameters.stack_timeout = 10
    parameters.blocked_connection_timeout = 10

    with pika.BlockingConnection(parameters) as connection:
        channel = connection.channel()

        channel.queue_declare(
            queue="predictions",
            durable=True,
            arguments={"x-queue-type": "classic"},
        )

        channel.basic_qos(prefetch_count=1)

        channel.basic_consume(
            queue="predictions",
            on_message_callback=on_message,
            auto_ack=False,
        )

        print("Worker запущен. Жду заявки...")
        channel.start_consuming()


if __name__ == "__main__":
    main()