#!/bin/bash
set -e

BOT_PATH="/opt/telegrambot"
REPO_URL="https://github.com/Error3008/Eliza"
BOT_TOKEN=""
TIME_ZONE=""

if [ "$EUID" -ne 0 ]; then
    echo "Run the script using sudo!"
    exit 1
fi

echo -e "\033c"
echo "Welcome to the script for installing the Telegram bot!"
echo "Select the installation path or press Enter to leave it as default."
read -p "(default:$BOT_PATH) >>> " NEW_PATH

if [ "$NEW_PATH" != "" ]; then
    BOT_PATH=$NEW_PATH
fi

echo "Installation path:$BOT_PATH"
echo "Are you ready?[y/N]"
read -p ">>> " r

if [ "$r" != "y" ] && [ "$r" != "Y" ]; then
    echo "Exit..."
    exit 0
fi

if [ -d "$BOT_PATH" ]; then
    echo "A directory with this path already exists"
    echo "Exit..."
    exit 1
fi

BOT_PATH=`realpath "$BOT_PATH"`
mkdir -vp "$BOT_PATH"
git clone "$REPO_URL" "$BOT_PATH"

python -m venv "$BOT_PATH/venv"
"$BOT_PATH/venv/bin/pip" install -r "$BOT_PATH/requirements.txt"

sed -i "s|/path/to/|"$BOT_PATH/"|g" "$BOT_PATH/systemd/telegrambot.service"
cp -v "$BOT_PATH/systemd/telegrambot.service" "/etc/systemd/system/"
systemctl daemon-reload
systemctl enable telegrambot
systemctl enable ollama

read -p "Enter the bot token >>> " BOT_TOKEN
echo "Enter your region in IANA Time Zone Format"
echo "For example: "Europe/Warsaw""
read -p ">>> " TIME_ZONE
echo -e "TOKEN = \"$BOT_TOKEN\"\nCHAT_ID = \"XXX\"\nTIME_ZONE = \"$TIME_ZONE\"" > "$BOT_PATH"/settings.py
