import asyncio

async def trigger_alarm(task_instance_id: str, reason: str) -> None:
    """
    Replace this with your real integration (HTTP, MQTT, Home Assistant, etc.).
    """
    # Example placeholder behavior:
    print(f"[ALARM] task={task_instance_id} reason={reason}")
    await asyncio.sleep(0)  # keep it async-friendly
