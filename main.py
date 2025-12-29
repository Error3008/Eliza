import asyncio
import logging
from os import system
from src.ai import AI
from src.remind import Remind
from settings import TOKEN, TIME_ZONE
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

class App:
    def __init__(self):
        self.remind = Remind(self, TIME_ZONE)
        self.ai = AI(self, "qwen3:8b")

        self.application = ApplicationBuilder().token(TOKEN).build()
        commands = {
            "start" : self.start,
            "think" : self.ai.think_mode_handle,
            "rm_reminder" : self.remind.rm_reminder_by_context,
            "list_reminders" : self.remind.list_reminders,
            "remind" : self.remind.remind
        }
        for cmd in commands:
            self.application.add_handler(CommandHandler(cmd, commands[cmd]))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

    async def init(self):
        try:
            await self.remind.startup()
            
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        self.ai.save_history({'role': "user", 'content': "/start"})
        start_text = "Меня зовут Элиза, я здесь, чтобы помочь вам. Вы можете положиться на меня!"
        await context.bot.send_message(
            chat_id=update.effective_chat.id, 
            text=start_text
        )
        self.ai.save_history({'role': "assistant", 'content': start_text})
        logging.info(f"CHAT_ID = \"{update.effective_chat.id}\"")
        system(f'sed -i "s|XXX|{update.effective_chat.id}|g" "settings.py"')

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.message is None:
            return
        text = update.message.text
        self.ai.save_history({'role': "user", 'content': text})
        await self.ai.generate(update, context)


if __name__ == '__main__':
    app = App()

    try:
        asyncio.run(app.init())
    except KeyboardInterrupt:
        for task in asyncio.all_tasks():
            task.cancel()