import re
import json
import ollama
import asyncio
import os
import logging
from datetime import date
from ollama import ChatResponse
from telegram import Update
from telegram.ext import ContextTypes
from telegram.error import BadRequest


class AI:
    def __init__(self, app, model):
        self.app = app
        self.model = model
        self.think = False

        self.db_path = "db/"
        self.system_prompt_path = "src/system_prompt.txt"
        self.tools_path = "src/tools.json"
        self.today_history_path = ""

        self.available_functions = {
            'remind': self.app.remind.remind,
            'list_reminders': self.app.remind.list_reminders,
            'rm_reminder': self.app.remind.rm_reminder_by_context
        }
        self.tools = self.load_tools()

        self.update = None
        self.context = None

    def load_tools(self):
        with open(self.tools_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_system_prompt(self):
        with open(self.system_prompt_path, "r", encoding="utf-8") as f:
            system_prompt = f.read()
        return {'role': "system", 'content': system_prompt}

    def create_history_file(self):
        history = []
        system_prompt = self.get_system_prompt()
        history.append(system_prompt)
        with open(self.today_history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=4)
        return history

    def load_history(self):
        self.today_history_path = f"{self.db_path}{date.today()}.json"
        if not os.path.exists(self.today_history_path):
            return self.create_history_file()
        try:
            with open(self.today_history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except (IOError, json.JSONDecodeError):
            history = self.create_history_file()
        
        return history    

    def save_history(self, json_text):
        history = self.load_history()
        history.append(json_text)
        with open(self.today_history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=4)

    async def think_mode_handle(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        self.think = not self.think
        self.save_history({"role": "user", "content": "/think"})

        if self.think:
            text = "Режим мышления включен! 🧠"
        else:
            text = "Режим мышления выключен! ❌"

        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text
        )
        self.save_history({"role": "assistant", "content": text})
    
    def markdown_to_html(self, text) -> str:
        text = re.sub(r'^\s*(---|\*\*\*)\s*$', r'──────────', text, flags=re.MULTILINE)

        def code_block(match):
            lang = match.group(1)
            code = match.group(2)
            class_attr = f' class="{lang}"' if lang else ''
            
            code = code.replace("&", "&amp;")
            code = code.replace("<", "&lt;")
            code = code.replace(">", "&gt;")
            code = code.replace("#", "&#35;")

            return f'<pre><code{class_attr}>{code}</code></pre>'

        text = re.sub(
            r'```(\w+)?\n([\s\S]*?)```',
            code_block,
            text
        )

        text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)

        text = re.sub(r'^#{1,6}\s*(.*)$', r'\1', text, flags=re.MULTILINE)

        text = re.sub(r'~~(.*?)~~', r'<del>\1</del>', text)

        text = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', text)

        text = re.sub(r'(?<!\*)\*(?!\*)(.*?)\*(?<!\*)', r'<em>\1</em>', text)
        text = re.sub(r'_(.*?)_', r'<em>\1</em>', text)

        # \frac{a}{b} → a / b
        text = re.sub(r'\\frac\{(.*?)\}\{(.*?)\}', r'\1 / \2', text)

        # $$ ... $$ → block
        text = re.sub(r'\$\$\s*([\s\S]*?)\s*\$\$', r'<pre>\1</pre>', text)

        # inline $...$
        text = re.sub(r'\$(.*?)\$', r'<code>\1</code>', text)

        text = re.sub(
            r'\[(.*?)\]\((.*?)\)',
            r'<a href="\2">\1</a>',
            text
        )

        return text

    async def send_markdown_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE, text : str):
        try:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=self.markdown_to_html(text),
                parse_mode="html"
            )
        except BadRequest as e:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=text
            )
            logging.error(f'Markdown error: {e}\n' + self.markdown_to_html(text))

    async def generate(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        client = ollama.AsyncClient()
        response: ChatResponse = await client.chat(
            self.model,
            think=self.think,
            messages=self.load_history(),
            tools=self.tools
        )
        self.update = update
        self.context = context

        if response.message.tool_calls:
            for tool in response.message.tool_calls:
                if function_to_call := self.available_functions.get(tool.function.name):
                    logging.info('Calling function: ' + tool.function.name)
                    logging.info('Arguments: ' + str(tool.function.arguments))
                    if asyncio.iscoroutinefunction(function_to_call):
                        output = await function_to_call(**tool.function.arguments)
                    else:
                        output = function_to_call(**tool.function.arguments)
                    logging.info('Function output:' + str(output))
                    self.save_history({'role': 'tool', 'content': str(output), 'tool_name': tool.function.name})
                else:
                    logging.info('Function ' + tool.function.name + ' not found')

        if response.message.tool_calls:
            history = self.load_history()
            last_user_prompt = history[-2]
            tool_return_msg = history[-1]

            final_response = await client.chat(
                self.model, 
                think=self.think,
                messages=[self.get_system_prompt(), last_user_prompt, tool_return_msg]
            )
            logging.info('Final response: ' + final_response.message.content)
            await self.send_markdown_message(update, context, final_response.message.content)
            self.save_history({'role': 'assistant', 'content': final_response.message.content})

        else:
            logging.info('Response: ' + response.message.content)
            await self.send_markdown_message(update, context, response.message.content)
            self.save_history({'role': 'assistant', 'content': response.message.content})