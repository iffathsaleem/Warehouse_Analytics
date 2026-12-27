SELECT
    System.Timestamp() AS WindowEnd,
    category,
    COUNT(*) AS EventVolume,
    AVG(metric_value) AS AvgMetricValue,
    MAX(latency_ms) AS MaxLatencyMs
INTO [lakeout]
FROM [warehousein]
TIMESTAMP BY event_timestamp
GROUP BY
    category,
    TumblingWindow(second, 10)
