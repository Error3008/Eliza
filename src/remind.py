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

    def rm(self, index : int, reminders : list):
        job = self.list_of_jobs[index]
        job.schedule_removal()
        self.list_of_jobs.pop(index)
        reminders.pop(index)
        self.save_reminders(reminders)
        
    async def rm_reminder_by_context(
            self,
            update: Optional[Update] = None,
            context: Optional[ContextTypes.DEFAULT_TYPE] = None,
            reminder_context: Optional[str] = None
    ) -> str:
        if update is None or context is None:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True
        else:
            AI = False

        if reminder_context:
            if isinstance(reminder_context, str):
                search_text = reminder_context.lower()
                search_words = search_text.split()
            else:
                search_words = [w.lower() for w in reminder_context]
                search_text = " ".join(search_words)
        else:
            args = getattr(context, "args", []) or []
            search_text = (" ".join(args)).lower()
            search_words = search_text.split()
            self.app.ai.save_history({"role": "user", "content": f"/rm_reminder {search_text}"})

        reminders = self.load_reminders()

        if not reminders:
            if AI:
                return "Tell user there are no reminders at this time."
            else:
                await update.message.reply_text("🔔 У вас нет напоминаний.")
                self.app.ai.save_history({"role": "assistant", "content": "🔔 У вас нет напоминаний."})
                return
            
        for i, r in enumerate(reminders):
            date_str = r.get("date", "").lower()
            time_str = r.get("time", "").lower()
            if date_str and time_str and (date_str in search_text and time_str in search_text):
                date, time, message = r["date"], r["time"], r["message"]
                self.rm(i, reminders)
                if AI:
                    return f"Tell user that reminder on {date} {time} deleted."
                else:
                    msg = f"Напоминание найдено по дате: {date} и времени: {time}. Оно будет удалено."
                    await update.message.reply_text(msg)
                    self.app.ai.save_history({"role": "assistant", "content": msg})
                    return

        list_of_coincidence = []
        for r in reminders:
            rem_message_words = r.get("message", "").lower().split()
            coincidence = sum(1 for w in rem_message_words if w in search_words)
            list_of_coincidence.append(coincidence)

        max_coincidence = max(list_of_coincidence)
        if max_coincidence == 0:
            if AI:
                return "Tell user that no reminders found matching those keywords."
            else:
                msg = "К сожалению, по этим ключевым словам ничего не найдено."
                await update.message.reply_text(msg)
                self.app.ai.save_history({"role": "assistant", "content": msg})
                return

        if list_of_coincidence.count(max_coincidence) > 1:
            if AI:
                return "Tell user that multiple reminders found with similar relevance; Ask him to provide more details."
            else:
                msg = "Было найдено несколько напоминаний с похожим смыслом. Пожалуйста, предоставьте дополнительную информацию."
                await update.message.reply_text(msg)
                self.app.ai.save_history({"role": "assistant", "content": msg})
                return

        index = list_of_coincidence.index(max_coincidence)
        chosen = reminders[index]
        date, time, message = chosen["date"], chosen["time"], chosen["message"]
        self.rm(index, reminders)
        if AI:
            return f"Tell user that reminder on {date} {time} deleted message: {message}"
        else:
            msg = f"Напоминание, установленное на {date} {time}, текст которого:\n{message}\nБыло удалено!"
            await update.message.reply_text(msg)
            self.app.ai.save_history({"role": "assistant", "content": msg})

    async def list_reminders(
            self,
            update: Optional[Update] = None,
            context: Optional[ContextTypes.DEFAULT_TYPE] = None
    ) -> str:
        if update is not None and context is not None:
            self.app.ai.save_history({"role": "user", "content": "/list_reminders"})
            AI = False
        else:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True

        reminders = self.load_reminders()
        if not reminders:
            if AI:
                return "Tell user there are no reminders at this time."
            else:
                await update.message.reply_text("🔔 У вас нет напоминаний.")
                self.app.ai.save_history({"role": "assistant", "content": "🔔 У вас нет напоминаний."})
                return 
        msg = "📝 Ваши напоминания:\n\n"
        for i, reminder in enumerate(reminders):
            msg += f"#{i + 1} 📅 {reminder['date']} ⏰ {reminder['time']}\n💬 {reminder['message']}\n\n"
        if AI:
            return msg
        else:
            self.app.ai.save_history({"role": "assistant", "content": msg})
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
            self.app.ai.save_history({"role": "user", "content": f"/remind {" ".join(args)}"})
            AI = False
        else:
            update = self.app.ai.update
            context = self.app.ai.context
            AI = True
        
        new_reminder = {"date": date, "time": time, "message": message}
        try:
            target_time = datetime.strptime(f"{date} {time}", "%d-%m-%Y %H:%M")
        except ValueError as e:
            logging.error(f"ValueError: {e}")
            msg = "Неправильное использование команды, пример:\n/remind <day-month-year> <hour:minute> <Message>"
            await update.message.reply_text(msg)
            self.app.ai.save_history({"role": "assistant", "content": msg})
            return
        target_time = target_time.replace(tzinfo=self.tz)
        if target_time < datetime.now(self.tz):
            if AI:
                current_time = datetime.now(self.tz)
                formatted_time = current_time.strftime("%d-%m-%Y %H:%M")
                return f"Tell user that {date} {time} are already in past. Date and time now: {formatted_time}"
            else:
                await update.message.reply_text("Это время уже прошло!")
                self.app.ai.save_history({"role": "assistant", "content": "Это время уже прошло!"})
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
            self.app.ai.save_history({"role": "assistant", "content": "✅ Напоминание установлено!"})
        else:
            return "Tell user that reminder set."

    async def reminder(self, context: ContextTypes.DEFAULT_TYPE):
        job = context.job
        index = self.list_of_jobs.index(job)
        self.list_of_jobs.pop(index)
        reminders = self.load_reminders()
        reminders.pop(index)
        self.save_reminders(reminders)
        self.app.ai.save_history({"role": "assistant", "content": job.data})
        await context.bot.send_message(job.chat_id, text=job.data)