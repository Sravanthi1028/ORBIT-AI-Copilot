
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta

from memory.audit_store import get_recent_audit_logs


def get_performance_data(limit=1000):

    logs = get_recent_audit_logs(limit=limit)

    total = len(logs)

    successful = sum(
        1 for log in logs
        if log.get("status") == "SUCCESS"
    )

    failed = sum(
        1 for log in logs
        if log.get("status") == "FAILED"
    )

    success_rate = (
        successful / total * 100
        if total else 0
    )

    average_time = (
        sum(
            float(log.get("execution_time", 0) or 0)
            for log in logs
        ) / total
        if total else 0
    )

    tool_counter = Counter()
    tool_times = defaultdict(list)
    tool_success = defaultdict(int)
    tool_failures = defaultdict(int)
    source_counter = Counter()
    daily_counter = Counter()

    for log in logs:

        tool_name = log.get("tool_name", "Unknown")
        status = log.get("status", "UNKNOWN")
        source = log.get("source", "manual")

        execution_time = float(
            log.get("execution_time", 0) or 0
        )

        tool_counter[tool_name] += 1
        tool_times[tool_name].append(execution_time)
        source_counter[source] += 1

        if status == "SUCCESS":
            tool_success[tool_name] += 1

        elif status == "FAILED":
            tool_failures[tool_name] += 1

        timestamp = log.get("timestamp")

        if timestamp:
            try:
                date_value = datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )
                daily_counter[
                    date_value.date().isoformat()
                ] += 1

            except (ValueError, TypeError):
                pass

    tool_performance = []

    for tool_name, count in tool_counter.items():

        times = tool_times[tool_name]

        tool_performance.append({
            "tool": tool_name,
            "executions": count,
            "successful": tool_success[tool_name],
            "failed": tool_failures[tool_name],
            "average_time": (
                sum(times) / len(times)
                if times else 0
            )
        })

    tool_performance.sort(
        key=lambda item: item["executions"],
        reverse=True
    )

    today = datetime.now(timezone.utc).date()

    trend_dates = [
        (today - timedelta(days=i)).isoformat()
        for i in range(6, -1, -1)
    ]

    execution_trend = [
        {
            "date": date,
            "executions": daily_counter.get(date, 0)
        }
        for date in trend_dates
    ]

    return {
        "total": total,
        "successful": successful,
        "failed": failed,
        "success_rate": success_rate,
        "average_time": average_time,
        "agent_executions": source_counter.get("agent", 0),
        "manual_executions": source_counter.get("manual", 0),
        "tool_performance": tool_performance,
        "execution_trend": execution_trend
    }
