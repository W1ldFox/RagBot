# Задание 7. RAG Telegram-бот на базе GigaChat

## Описание

Telegram-бот с архитектурой RAG (Retrieval-Augmented Generation) и MCP-подобной маршрутизацией,
использующий GigaChat API (Сбер) для генерации ответов на основе базы знаний.

## Архитектура

```
Пользователь (Telegram)
        │
        ▼
   bot.py (Telegram Bot)
        │
        ▼
  router.py (MCP-роутер)
   ┌────┴────┐
   ▼         ▼
 "rag"    "general"
   │
   ▼
 rag.py (RAG Engine)
   │
   ├─► 1. Поиск релевантных фрагментов в knowledge.txt
   │
   ├─► 2. Формирование контекста
   │
   └─► 3. Запрос к GigaChat API с контекстом
        │
        ▼
  Ответ пользователю
```

### Как работает RAG:
1. **Загрузка базы знаний** — текстовый файл `knowledge.txt` разбивается на фрагменты (чанки) по ~500 символов
2. **Поиск (Retrieval)** — при получении вопроса ищем наиболее релевантные фрагменты по совпадению слов
3. **Дополнение (Augmentation)** — найденные фрагменты добавляются как контекст к промпту
4. **Генерация (Generation)** — GigaChat генерирует ответ, опираясь на предоставленный контекст

Бот отвечает **строго на основе базы знаний** — если информации нет, он честно сообщает об этом, а не выдумывает ответ.

### MCP-роутер:
Модуль `router.py` реализует упрощённую MCP-архитектуру (Model Context Protocol), которая определяет стратегию обработки запроса — использовать RAG или ответить напрямую.

## Предварительные требования

### 1. Python 3.10+
Установите Python с [python.org](https://www.python.org/downloads/)

### 2. Telegram Bot Token
1. Откройте Telegram, найдите бота **@BotFather**
2. Отправьте `/newbot`
3. Задайте имя и username бота
4. Сохраните полученный токен

### 3. GigaChat API (Сбер)
1. Зарегистрируйтесь на [developers.sber.ru/studio](https://developers.sber.ru/studio/)
2. Войдите через Сбер ID
3. Создайте проект → подключите GigaChat API (тариф Freemium — бесплатный)
4. Скопируйте **Authorization key** (Client Secret)

## Установка и запуск

```bash
# 1. Клонировать репозиторий
git clone <url-репозитория>
cd ragbot

# 2. Создать виртуальное окружение
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Настроить переменные окружения
cp .env.example .env
# Отредактировать .env — вставить свои токены

# 5. Запустить бота
python bot.py
```

## Структура проекта

```
ragbot/
├── bot.py              # Главный файл — Telegram-бот
├── rag.py              # RAG-движок (OAuth + поиск + генерация)
├── router.py           # MCP-роутер маршрутизации запросов
├── knowledge.txt       # База знаний (текстовый файл)
├── requirements.txt    # Зависимости Python
├── .env.example        # Шаблон переменных окружения
├── .gitignore          # Исключения для Git
└── README.md           # Документация (этот файл)
```

## Используемые технологии

- **Python 3.10+** — язык программирования
- **python-telegram-bot** — библиотека для Telegram Bot API
- **aiohttp** — асинхронный HTTP-клиент для запросов к GigaChat
- **python-dotenv** — загрузка переменных окружения из .env
- **GigaChat API** — LLM от Сбера для генерации ответов
