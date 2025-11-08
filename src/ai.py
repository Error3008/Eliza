import datetime
import json
from ollama import ChatResponse, chat
from telegram import Update
from telegram.ext import ContextTypes


class AI:
    def __init__(self, app, model):
        self.app = app
        self.model = model

        self.available_functions = {
            'get_current_datetime': self.get_current_datetime
        }

    def load_history(self):
        try:
            history = json.load(open("db/history.json", "r"))
        except IOError:
            system_prompt = open("src/system_prompt.txt", "r").read()
            history = [{'role': 'system', 'content': system_prompt}]
            json.dump(history, open("db/history.json", "w"), ensure_ascii=False, indent=4)
        return history
    
    def save_history(self, json_text):
        history = self.load_history()
        history.append(json_text)
        json.dump(history, open("db/history.json", "w"), ensure_ascii=False, indent=4)

    def get_current_datetime(self) -> str:
        """ 
        Return current date and time

        Args:
            None

        Return:
            str: Current date and time
        """
        time = datetime.datetime.now()
        return str(time)

    async def generate(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        response: ChatResponse = chat(
            self.model,
            messages=self.load_history(),
            tools=[self.get_current_datetime]
        )

        if response.message.tool_calls:
            for tool in response.message.tool_calls:
                if function_to_call := self.available_functions.get(tool.function.name):
                    print('Calling function:', tool.function.name)
                    print('Arguments:', tool.function.arguments)
                    output = function_to_call(**tool.function.arguments)
                    print('Function output:', output)
                else:
                    print('Function', tool.function.name, 'not found')

        if response.message.tool_calls:
            # self.save_history(response.message)
            self.save_history({'role': 'tool', 'content': str(output), 'tool_name': tool.function.name})
            final_response = chat(self.model, messages=self.load_history())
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


