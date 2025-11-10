import logging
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

        application = ApplicationBuilder().token(TOKEN).build()
        commands = {
            "start" : self.start
        }
        for cmd in commands:
            application.add_handler(CommandHandler(cmd, commands[cmd]))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        application.run_polling()

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        self.ai.save_history({'role': "user", 'content': "/start"})
        start_text = "Меня зовут Элиза, я здесь, чтобы помочь вам. Вы можете положиться на меня!"
        await context.bot.send_message(
            chat_id=update.effective_chat.id, 
            text=start_text
        )
        self.ai.save_history({'role': "assistant", 'content': start_text})

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.message is None:
            return
        text = update.message.text
        self.ai.save_history({'role': "user", 'content': text})
        await self.ai.generate(update, context)


if __name__ == '__main__':
    app = App()