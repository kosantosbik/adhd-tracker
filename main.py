from __future__ import annotations

import asyncio
import os
from datetime import datetime, date, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

import pytz

from storage import TaskStore, TaskInstance
from tasks import load_daily_tasks, instantiate_for_day
from alarm import trigger_alarm


BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Set BOT_TOKEN env var.")

# Your personal chat id (user id). You can hardcode or load it.
CHAT_ID = int(os.environ.get("CHAT_ID", "0"))
if CHAT_ID == 0:
    raise RuntimeError("Set CHAT_ID env var (your Telegram user id).")

TASK_FILE = os.environ.get("TASK_FILE", "tasks.json")


store = TaskStore()
dp = Dispatcher()


def task_keyboard(instance_id: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Done", callback_data=f"done:{instance_id}")
    kb.button(text="⏰ Not yet", callback_data=f"notyet:{instance_id}")
    kb.adjust(2)
    return kb.as_markup()


async def send_task_check(bot: Bot, instance_id: str) -> None:
    t = store.get(instance_id)
    if not t:
        return

    # If already done, do nothing
    if t.done:
        return

    text = (
        f"Task: {t.title}\n"
        f"Start: {t.start_dt.strftime('%Y-%m-%d %H:%M %Z')}\n"
        f"Deadline: {t.deadline_dt.strftime('%Y-%m-%d %H:%M %Z')}\n\n"
        f"Have you completed it?"
    )
    await bot.send_message(chat_id=CHAT_ID, text=text, reply_markup=task_keyboard(instance_id))


async def deadline_check(instance_id: str) -> None:
    t = store.get(instance_id)
    if not t:
        return
    if t.done:
        return
    await trigger_alarm(instance_id, reason="deadline_reached")


async def schedule_today_tasks(bot: Bot, scheduler: AsyncIOScheduler, today: date) -> None:
    tz, templates = load_daily_tasks(TASK_FILE, today)

    for tpl in templates:
        instance_id, start_dt, deadline_dt = instantiate_for_day(tz, today, tpl)

        store.upsert(
            TaskInstance(
                instance_id=instance_id,
                base_id=tpl.base_id,
                title=tpl.title,
                start_dt=start_dt,
                deadline_dt=deadline_dt,
            )
        )

        # Schedule start notification
        scheduler.add_job(
            send_task_check,
            trigger=DateTrigger(run_date=start_dt),
            args=[bot, instance_id],
            id=f"start:{instance_id}",
            replace_existing=True,
            misfire_grace_time=60 * 30,  # 30 minutes grace if app was asleep
        )

        # Schedule deadline check
        scheduler.add_job(
            deadline_check,
            trigger=DateTrigger(run_date=deadline_dt - timedelta(minutes=10)),
            args=[instance_id],
            id=f"deadline:{instance_id}",
            replace_existing=True,
            misfire_grace_time=60 * 60,  # 1 hour grace
        )


async def midnight_reload(bot: Bot, scheduler: AsyncIOScheduler) -> None:
    """
    Called at midnight: reads file and creates/schedules today's tasks.
    """
    # Use timezone from file to interpret "midnight" consistently:
    tz, _ = load_daily_tasks(TASK_FILE, date.today())
    now_local = datetime.now(tz)
    today_local = now_local.date()

    await schedule_today_tasks(bot, scheduler, today_local)


@dp.callback_query(F.data.startswith("done:"))
async def on_done(callback: CallbackQuery) -> None:
    instance_id = callback.data.split(":", 1)[1]
    ok = store.mark_done(instance_id, when=datetime.utcnow())
    if ok:
        await callback.message.edit_text(callback.message.text + "\n\n✅ Marked as done.")
        await callback.answer("Done recorded.")
    else:
        await callback.answer("Task not found.", show_alert=True)


@dp.callback_query(F.data.startswith("notyet:"))
async def on_notyet(callback: CallbackQuery) -> None:
    instance_id = callback.data.split(":", 1)[1]
    t = store.get(instance_id)
    if not t:
        await callback.answer("Task not found.", show_alert=True)
        return

    # Trigger alarm immediately when user says "not yet"
    await trigger_alarm(instance_id, reason="user_not_yet")
    await callback.answer("Alarm triggered.")


async def main() -> None:
    bot = Bot(token=BOT_TOKEN)
    scheduler = AsyncIOScheduler()

    # Schedule midnight job (every day at 00:00 in tasks.json timezone)
    tz, _ = load_daily_tasks(TASK_FILE, date.today())
    scheduler.add_job(
        midnight_reload,
        trigger=CronTrigger(hour=0, minute=0, timezone=tz),
        args=[bot, scheduler],
        id="midnight_reload",
        replace_existing=True,
    )

    scheduler.start()

    # Also load tasks immediately at startup (so you don't need to wait until midnight)
    await midnight_reload(bot, scheduler)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
