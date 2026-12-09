-- одна строка — одна заявка пользователя на оценку трассы.
CREATE TABLE IF NOT EXISTS predictions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- start, middle, end и method
    route JSONB NOT NULL CHECK (jsonb_typeof(route) = 'object'),

    -- ждем обработки
    status TEXT NOT NULL DEFAULT 'queued',
    predicted_grade TEXT,
    error TEXT,

    CHECK (
        (status = 'queued' AND predicted_grade IS NULL AND error IS NULL) OR
        (status = 'done'   AND predicted_grade IS NOT NULL AND error IS NULL) OR
        (status = 'failed' AND predicted_grade IS NULL AND error IS NOT NULL)
    )
);