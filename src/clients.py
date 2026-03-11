"""
clients.py — Singleton API client instances.

Centralising client creation here prevents duplicate instantiation across
modules and makes it easy to swap implementations in tests.
"""

import finnhub
from openai import AsyncOpenAI

from src import config

finnhub_client: finnhub.Client = finnhub.Client(api_key=config.FINNHUB_API_KEY)
openai_client: AsyncOpenAI = AsyncOpenAI(api_key=config.OPENAI_API_KEY)
