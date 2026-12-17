import os

import pandas as pd
import requests
import streamlit as st


API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
STATUS_NAMES = {"queued": "В очереди", "done": "Готово", "failed": "Ошибка"}

st.set_page_config(page_title="MoonBoard", layout="wide")
st.title("Оценка трасс MoonBoard 2019")

# кнопка открывает документацию api в новой вкладке
st.link_button("Документация API (Swagger)", "http://localhost:8000/docs")

st.caption("Вводи зацепки через пробел или запятую, например J3 E4.")


def parse_holds(text):
    # превращаем строку из поля ввода в список координат
    return text.replace(",", " ").upper().split()


def get_json(path, params=None):
    try:
        response = requests.get(
            f"{API_URL}{path}", params=params, timeout=(3, 10)
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        st.error("Не удалось получить данные. Попробуй обновить результаты.")
        return None


with st.form("route"):
    start = st.text_input("Стартовые зацепки", "J3 E4")
    middle = st.text_input("Промежуточные зацепки", "K7 K12 G8 F12 D11 A5")
    end = st.text_input("Финишные зацепки", "B18")
    method = st.text_input("Правило для ног", "Feet follow hands")
    submitted = st.form_submit_button("Оценить трассу")

if submitted:
    st.session_state.pop("prediction_id", None)

    route = {
        "start": parse_holds(start),
        "middle": parse_holds(middle),
        "end": parse_holds(end),
        "method": method.strip() or "Feet follow hands",
    }

    try:
        response = requests.post(
            f"{API_URL}/predictions", json=route, timeout=(3, 30)
        )
        data = response.json()

        if response.status_code == 202:
            st.session_state["prediction_id"] = data["id"]

        elif response.status_code == 503 and isinstance(data.get("detail"), dict):
            # при ошибке отправки в очередь заявка уже могла сохраниться
            st.session_state["prediction_id"] = data["detail"].get("id")
            st.warning("При отправке заявки возникла ошибка. Проверь её статус ниже.")

        elif response.status_code == 422:
            st.error("Допустимы зацепки A1–K18. Старт и финиш должны быть заполнены.")

        else:
            response.raise_for_status()

    except (requests.RequestException, ValueError):
        st.error("Не удалось завершить отправку. Проверь историю перед повторной попыткой.")


# кнопка перезапускает страницу и обновляет GET-запросы
st.button("Обновить результаты")

prediction_id = st.session_state.get("prediction_id")

if prediction_id is not None:
    st.subheader(f"Заявка № {prediction_id}")
    prediction = get_json(f"/predictions/{prediction_id}")

    if prediction is not None:
        if prediction["status"] == "done":
            st.metric("Предсказанная категория", prediction["predicted_grade"])

        elif prediction["status"] == "failed":
            st.error(prediction["error"])

        else:
            st.info("Трасса ждёт обработки. Нажми «Обновить результаты» через секунду.")


st.header("История заявок")
history = get_json("/predictions", params={"limit": 100})

if history == []:
    st.info("Пока нет заявок. Отправь первую трассу через форму выше.")

elif history is not None:
    table = pd.DataFrame(history)
    table["status"] = table["status"].map(STATUS_NAMES)

    # переводим время создания заявок в московский часовой пояс
    table["created_at"] = (
        pd.to_datetime(table["created_at"], utc=True, format="ISO8601")
        .dt.tz_convert("Europe/Moscow")
        .dt.strftime("%d.%m.%Y %H:%M:%S")
    )

    # показываем зацепки в отдельных столбцах таблицы.
    for role in ("start", "middle", "end"):
        table[role] = table["route"].apply(
            lambda route: " ".join(route.get(role, []))
        )

    table["method"] = table["route"].apply(
        lambda route: route.get("method", "")
    )

    st.caption(
        f"Показаны последние {len(table)} заявок, максимум 100. Время московское."
    )

    # график показывает статусы всей загруженной истории
    st.subheader("Статусы последних заявок")
    counts = (
        table["status"]
        .value_counts()
        .reindex(STATUS_NAMES.values(), fill_value=0)
    )
    st.bar_chart(counts.rename("Количество заявок"))

    selected_status = st.selectbox(
        "Статус в таблице",
        ["Все"] + list(STATUS_NAMES.values()),
    )

    if selected_status != "Все":
        table = table[table["status"] == selected_status]

    columns = {
        "id": "№",
        "created_at": "Создана (МСК)",
        "start": "Старт",
        "middle": "Промежуточные",
        "end": "Финиш",
        "method": "Правило для ног",
        "status": "Статус",
        "predicted_grade": "Категория",
        "error": "Ошибка",
    }

    st.dataframe(
        table[list(columns)].rename(columns=columns),
        hide_index=True,
        use_container_width=True,
    )