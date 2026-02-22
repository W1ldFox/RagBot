"""
Telegram-бот с RAG (Retrieval-Augmented Generation) на базе GigaChat API.

Бот загружает базу знаний из текстового файла, разбивает её на чанки,
и при вопросе пользователя ищет релевантные фрагменты, после чего
отправляет их вместе с вопросом в GigaChat для генерации ответа.
"""

import os
import logging
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from rag import RAGEngine

# Загружаем переменные из .env файла
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Получаем токены из переменных окружения
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GIGACHAT_API_KEY = os.getenv("GIGACHAT_API_KEY")

# Инициализируем RAG-движок
rag_engine = RAGEngine(
    knowledge_file="knowledge.txt",
    api_key=GIGACHAT_API_KEY
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    await update.message.reply_text(
        "Привет! Я RAG-бот на базе GigaChat.\n\n"
        "Я отвечаю на вопросы, используя базу знаний. "
        "Просто напиши мне свой вопрос!\n\n"
        "Команды:\n"
        "/start — начать\n"
        "/help — помощь\n"
        "/info — информация о базе знаний"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /help"""
    await update.message.reply_text(
        "Просто напиши мне вопрос, и я постараюсь найти ответ "
        "в своей базе знаний с помощью GigaChat."
    )


async def info_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /info — показывает статистику базы знаний"""
    chunks_count = len(rag_engine.chunks)
    await update.message.reply_text(
        f"База знаний загружена.\n"
        f"Количество фрагментов: {chunks_count}"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Обработчик текстовых сообщений.
    1. Получаем вопрос пользователя
    2. Ищем релевантные фрагменты в базе знаний (RAG)
    3. Отправляем контекст + вопрос в GigaChat
    4. Возвращаем ответ
    """
    user_question = update.message.text
    logger.info(f"Вопрос от {update.effective_user.first_name}: {user_question}")

    # Показываем что бот "печатает"
    await update.message.chat.send_action("typing")

    try:
        # Получаем ответ от RAG-движка
        answer = await rag_engine.get_answer(user_question)
        await update.message.reply_text(answer)
    except Exception as e:
        logger.error(f"Ошибка при обработке вопроса: {e}", exc_info=True)
        await update.message.reply_text(
            "Произошла ошибка при обработке запроса. Попробуйте позже."
        )


def main():
    """Запуск бота"""
    if not TELEGRAM_TOKEN:
        raise ValueError("TELEGRAM_TOKEN не задан в .env файле!")
    if not GIGACHAT_API_KEY:
        raise ValueError("GIGACHAT_API_KEY не задан в .env файле!")

    # Создаём приложение бота
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    # Регистрируем обработчики команд
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("info", info_command))

    # Регистрируем обработчик текстовых сообщений
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Бот запущен!")
    app.run_polling()


if __name__ == "__main__":
    main()
