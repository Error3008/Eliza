import os
import json
import logging
from settings import CHAT_ID
from typing import Optional
from zoneinfo import ZoneInfo
from datetime import datetime
from telegram import Update
from telegram.ext import ContextTypes


class Remind:
    def __init__(self, app, tz):
        self.app = app
        self.tz = ZoneInfo(tz)

        self.list_of_jobs = []
        self.reminders_path = "db/reminders.json"

    async def startup(self):
        reminders = self.load_reminders()
        for r in reminders:
            date = r["date"]
            time = r["time"]
            message = r["message"]

            target_time = datetime.strptime(f"{date} {time}", "%d-%m-%Y %H:%M")
            target_time = target_time.replace(tzinfo=self.tz)
            if target_time < datetime.now(self.tz):
                reminders.remove(r)
                await self.app.application.bot.send_message(
                    chat_id=CHAT_ID, 
                    text=f"К сожалению, из-за того, что я была отключена, я не смогла напомнить вам {date} в {time}: {message}"
                )
                continue

            job = self.app.application.job_queue.run_once(
                self.reminder, 
                when=target_time,
                chat_id=CHAT_ID,
                data=message)
            self.list_of_jobs.append(job)    
            logging.info(f"Start reminder job(date=\"{date}\", time=\"{time}\")") 
        self.save_reminders(reminders)  

    def load_reminders(self):
        if not os.path.exists(self.reminders_path):
            reminders = []
            with open(self.reminders_path, "w", encoding="utf-8") as f:
                json.dump(reminders, f, ensure_ascii=False, indent=4)
        else:
            with open(self.reminders_path, "r", encoding="utf-8") as f:
                reminders = json.load(f)
        return reminders

    def save_reminders(self, reminders):
        with open(self.reminders_path, "w", encoding="utf-8") as f:
            json.dump(reminders, f, ensure_ascii=False, indent=4)

    def add_reminder(self, new_reminder):
        all_reminders = self.load_reminders()
        all_reminders.append(new_reminder)
        self.save_reminders(all_reminders)

    async def rm_reminder(
            self, 
            update: Optional[Update] = None,
            context: Optional[ContextTypes.DEFAULT_TYPE] = None,
            index: Optional[int] = None
    ) -> str:
        if update is not None and context is not None:
            args = context.args 
            index = int(args[0]) - 1
            AI = False
        else:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True

        if not AI and len(args) == 0:
            await update.message.reply_text("❌ Не указан номер напоминания для удаления.")
            return 
        try:
            self.list_of_jobs[index].schedule_removal()
            self.list_of_jobs.pop(index)
            reminders = self.load_reminders()
            reminders.pop(index)
            self.save_reminders(reminders)
            if AI:
                return "Reminder successfully deleted."
            else:
                await update.message.reply_text("✅ Напоминание успешно удалено.")
        except IndexError:
            if AI:
                return "No reminder with this index was found!"
            else:
                await update.message.reply_text("❌ Напоминание с таким номером не найдено!")

    async def list_reminders(
            self,
            update: Optional[Update] = None,
            context: Optional[ContextTypes.DEFAULT_TYPE] = None
    ) -> str:
        if update is not None and context is not None:
            AI = False
        else:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True

        reminders = self.load_reminders()
        if not reminders:
            if AI:
                return "No reminders."
            else:
                await update.message.reply_text("🔔 У вас нет напоминаний.")
                return 
        msg = "📝 Ваши напоминания:\n\n"
        for i, reminder in enumerate(reminders):
            msg += f"#{i + 1} 📅 {reminder['date']} ⏰ {reminder['time']}\n💬 {reminder['message']}\n\n"
        if AI:
            return msg
        else:
            await update.message.reply_text(msg)

    async def remind(
        self,
        update: Optional[Update] = None,
        context: Optional[ContextTypes.DEFAULT_TYPE] = None,
        date: Optional[str] = None,
        time: Optional[str] = None,
        message: Optional[str] = None
    ) -> str:
        if update is not None and context is not None:
            args = context.args 
            date = args[0]
            time = args[1]
            message = " ".join(args[2:])
            AI = False
        else:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True
        
        new_reminder = {"date": date, "time": time, "message": message}
        target_time = datetime.strptime(f"{date} {time}", "%d-%m-%Y %H:%M")
        target_time = target_time.replace(tzinfo=self.tz)
        if target_time < datetime.now(self.tz):
            if AI:
                return "That time has already passed."
            else:
                await update.message.reply_text("Это время уже прошло!")
                return
        job = context.job_queue.run_once(
            self.reminder, 
            when=target_time,
            chat_id=update.effective_chat.id,
            data=message)
        self.list_of_jobs.append(job)
        self.add_reminder(new_reminder)
        if not AI:
            await update.message.reply_text("✅ Напоминание установлено!")
        else:
            return "Reminder set."

    async def reminder(self, context: ContextTypes.DEFAULT_TYPE):
        job = context.job
        index = self.list_of_jobs.index(job)
        self.list_of_jobs.pop(index)
        reminders = self.load_reminders()
        reminders.pop(index)
        self.save_reminders(reminders)
        await context.bot.send_message(job.chat_id, text=job.data)