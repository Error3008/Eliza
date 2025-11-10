import datetime
import json
import ollama
import asyncio
import os
from ollama import ChatResponse
from telegram import Update
from telegram.ext import ContextTypes


class AI:
    def __init__(self, app, model):
        self.app = app
        self.model = model

        self.history_path = "db/history.json"
        self.system_prompt_path = "src/system_prompt.txt"
        self.tools_path = "src/tools.json"

        self.available_functions = {
            'get_current_datetime': self.get_current_datetime,
            'remind': self.app.remind.remind,
            'list_reminders': self.app.remind.list_reminders,
            'rm_reminder': self.app.remind.rm_reminder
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
        return {'role': 'system', 'content': system_prompt}


    def create_history_file(self):
        history = [self.get_system_prompt()]
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=4)
        return history

    def load_history(self):
        if not os.path.exists(self.history_path):
            return self.create_history_file()
        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except (IOError, json.JSONDecodeError):
            history = self.create_history_file()
        return history

    def save_history(self, json_text):
        history = self.load_history()
        history.append(json_text)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=4)

    def get_current_datetime(self) -> str:
        time = datetime.datetime.now()
        return str(time)

    async def generate(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        client = ollama.AsyncClient()
        response: ChatResponse = await client.chat(
            self.model,
            think=False,
            messages=self.load_history(),
            tools=self.tools
        )
        self.update = update
        self.context = context

        if response.message.tool_calls:
            for tool in response.message.tool_calls:
                if function_to_call := self.available_functions.get(tool.function.name):
                    print('Calling function:', tool.function.name)
                    print('Arguments:', tool.function.arguments)
                    if asyncio.iscoroutinefunction(function_to_call):
                        output = await function_to_call(**tool.function.arguments)
                    else:
                        output = function_to_call(**tool.function.arguments)
                    print('Function output:', output)
                    self.save_history({'role': 'tool', 'content': str(output), 'tool_name': tool.function.name})
                else:
                    print('Function', tool.function.name, 'not found')

        if response.message.tool_calls:
            print(response.message)
            history = self.load_history()
            last_user_prompt = history[-2]
            tool_return_msg = history[-1]

            final_response = await client.chat(
                self.model, 
                messages=[self.get_system_prompt(), last_user_prompt, tool_return_msg]
            )
            print('Final response:', final_response.message.content)
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=final_response.message.content   
            )
            self.save_history({'role': 'assistant', 'content': final_response.message.content})
        else:
            print('Response:', response)
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=response.message.content  
            )
            self.save_history({'role': 'assistant', 'content': response.message.content})