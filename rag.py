"""
RAG-движок: загрузка базы знаний, поиск релевантных фрагментов,
генерация ответов через GigaChat API (Сбер).

Как работает RAG:
1. Текст базы знаний разбивается на небольшие фрагменты (чанки)
2. Когда приходит вопрос, ищем наиболее похожие чанки (по совпадению слов)
3. Найденные чанки отправляем как контекст в GigaChat вместе с вопросом
4. GigaChat формирует ответ на основе предоставленного контекста

Особенность GigaChat API:
- Для авторизации используется OAuth2: сначала получаем access_token
  по Client Secret (Authorization key), потом используем этот токен
  для запросов к API. Токен живёт 30 минут.
"""

import aiohttp
import logging
import re
import ssl
import time
import uuid
from collections import Counter

logger = logging.getLogger(__name__)

# URL для получения OAuth-токена GigaChat
GIGACHAT_AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

# URL для генерации ответа GigaChat
GIGACHAT_API_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"


class RAGEngine:
    def __init__(self, knowledge_file: str, api_key: str):
        """
        Инициализация RAG-движка.

        Args:
            knowledge_file: путь к файлу с базой знаний
            api_key: Authorization key (Client Secret) из GigaChat Studio
        """
        self.api_key = api_key
        self.chunks = []

        # Кэш для OAuth-токена (чтобы не запрашивать каждый раз)
        self._access_token = None
        self._token_expires_at = 0

        # Загружаем и разбиваем базу знаний на фрагменты
        self._load_knowledge(knowledge_file)

    def _load_knowledge(self, file_path: str):
        """
        Загрузка базы знаний из текстового файла.
        Разбивает текст на фрагменты (чанки) по абзацам (~500 символов).
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            logger.warning(f"Файл {file_path} не найден. Создаю пустую базу знаний.")
            self.chunks = []
            return

        # Разбиваем текст на чанки по абзацам
        paragraphs = text.split("\n\n")
        self.chunks = []

        current_chunk = ""
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            if len(current_chunk) + len(para) < 500:
                current_chunk += para + "\n\n"
            else:
                if current_chunk.strip():
                    self.chunks.append(current_chunk.strip())
                current_chunk = para + "\n\n"

        if current_chunk.strip():
            self.chunks.append(current_chunk.strip())

        logger.info(f"Загружено {len(self.chunks)} фрагментов из {file_path}")

    def _tokenize(self, text: str) -> list:
        """Простая токенизация: нижний регистр + разбивка на слова."""
        text = text.lower()
        words = re.findall(r'[а-яёa-z0-9]+', text)
        return words

    def _search_relevant_chunks(self, query: str, top_k: int = 3) -> list:
        """
        Поиск наиболее релевантных фрагментов базы знаний
        по совпадению слов из запроса.
        """
        if not self.chunks:
            return []

        query_words = set(self._tokenize(query))
        scores = []

        for i, chunk in enumerate(self.chunks):
            chunk_words = Counter(self._tokenize(chunk))
            score = sum(chunk_words[word] for word in query_words if word in chunk_words)
            scores.append((score, i))

        scores.sort(reverse=True, key=lambda x: x[0])
        top_chunks = [self.chunks[i] for score, i in scores[:top_k] if score > 0]

        return top_chunks

    async def _get_access_token(self) -> str:
        """
        Получение OAuth access_token для GigaChat API.
        Токен кэшируется и обновляется автоматически по истечении срока.

        GigaChat использует OAuth2: отправляем Client Secret,
        получаем временный access_token (живёт 30 минут).
        """
        # Если токен ещё действителен — возвращаем из кэша
        if self._access_token and time.time() < self._token_expires_at:
            return self._access_token

        # GigaChat использует самоподписанные сертификаты,
        # поэтому отключаем проверку SSL
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "RqUID": str(uuid.uuid4()),  # Уникальный ID запроса
            "Authorization": f"Basic {self.api_key}",
        }

        data = "scope=GIGACHAT_API_PERS"  # Персональный доступ (бесплатный)

        async with aiohttp.ClientSession() as session:
            async with session.post(
                GIGACHAT_AUTH_URL,
                headers=headers,
                data=data,
                ssl=ssl_context
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"GigaChat OAuth error {resp.status}: {error_text}")
                    raise Exception(f"Ошибка авторизации GigaChat: {resp.status}")

                result = await resp.json()
                self._access_token = result["access_token"]
                # Токен живёт 30 минут, обновляем за минуту до истечения
                self._token_expires_at = result["expires_at"] / 1000 - 60
                logger.info("GigaChat OAuth токен получен успешно")
                return self._access_token

    async def _call_gigachat(self, prompt: str, context: str) -> str:
        """
        Вызов GigaChat API для генерации ответа.

        Args:
            prompt: вопрос пользователя
            context: релевантный контекст из базы знаний
        """
        # Получаем актуальный access_token
        token = await self._get_access_token()

        # Формируем системный промпт с контекстом из базы знаний
        if context:
            system_message = (
                "Ты — полезный ассистент, который отвечает на вопросы "
                "на основе предоставленной базы знаний. "
                "Используй ТОЛЬКО информацию из контекста ниже для ответа. "
                "Если в контексте нет ответа на вопрос, честно скажи об этом.\n\n"
                f"Контекст из базы знаний:\n{context}"
            )
        else:
            system_message = (
                "В базе знаний не найдено релевантной информации по этому вопросу. "
                "Сообщи пользователю, что ответа в базе знаний нет."
            )

        # Тело запроса к GigaChat API (формат совместим с OpenAI)
        body = {
            "model": "GigaChat",
            "messages": [
                {"role": "system", "content": system_message},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 1000
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }

        # GigaChat использует самоподписанные сертификаты
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

        async with aiohttp.ClientSession() as session:
            async with session.post(
                GIGACHAT_API_URL,
                json=body,
                headers=headers,
                ssl=ssl_context
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"GigaChat API error {resp.status}: {error_text}")
                    raise Exception(f"Ошибка GigaChat API: {resp.status}")

                data = await resp.json()
                return data["choices"][0]["message"]["content"]

    async def get_answer(self, question: str) -> str:
        """
        Главный метод: получает вопрос, ищет контекст, генерирует ответ.

        Args:
            question: вопрос пользователя

        Returns:
            ответ, сгенерированный GigaChat с учётом базы знаний
        """
        # Шаг 1: Поиск релевантных фрагментов (Retrieval)
        relevant_chunks = self._search_relevant_chunks(question, top_k=3)

        # Шаг 2: Формируем контекст из найденных фрагментов
        context = "\n---\n".join(relevant_chunks) if relevant_chunks else ""

        logger.info(f"Найдено {len(relevant_chunks)} релевантных фрагментов")

        # Шаг 3: Генерация ответа (Generation)
        answer = await self._call_gigachat(question, context)

        return answer
