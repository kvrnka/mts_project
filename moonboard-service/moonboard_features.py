def make_features(routes):
    result = []
    for route in routes:
        features = {}
        holds = set()
        for role in ("start", "middle", "end"):
            for hold in route[role]:
                hold = hold.strip().upper()
                # "start:J3 = 1" означает, что j3 - стартовая зацепка
                features[f"{role}:{hold}"] = 1
                holds.add(hold)

        # добавляем количество зацепок, ширину трассы и самый большой вертикальный промежуток
        columns = [ord(hold[0]) for hold in holds]
        heights = sorted({int(hold[1:]) for hold in holds})
        gaps = [high - low for low, high in zip(heights, heights[1:])]
        features["n_holds"] = len(holds)
        features["width"] = max(columns) - min(columns)
        features["max_vertical_gap"] = max(gaps, default=0)
        features["method"] = (route.get("method", "Feet follow hands") or "unknown").strip().lower()
        result.append(features)
    return result
