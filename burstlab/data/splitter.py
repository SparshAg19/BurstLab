def split(data):
    # Keep requests from the same minute together even after redistribution.
    minutes = data.arrival // 60
    first = minutes.iloc[len(data) // 2]
    second = minutes.iloc[66 * len(data) // 100]
    parts = (data[minutes < first], data[(minutes >= first) & (minutes < second)],
             data[minutes >= second])
    if any(part.empty for part in parts):
        raise ValueError("Need separate minutes for development, validation and test")
    return parts
