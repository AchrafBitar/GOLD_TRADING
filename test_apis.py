
import asyncio
import os
import logging
import json
import traceback
from datetime import datetime
import pandas as pd
import MetaTrader5 as mt5
import finnhub
from openai import AsyncOpenAI
import aiohttp
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("API_TESTER")

async def test_mt5():
    """Test MetaTrader5 Connection and Data Fetching"""
    print("\n" + "="*50)
    logger.info("--- Testing MT5 ---")
    
    if not mt5.initialize():
        logger.error(f"MT5 Initialize Failed: {mt5.last_error()}")
        return

    try:
        login = int(os.getenv("MT5_LOGIN"))
        password = os.getenv("MT5_PASSWORD")
        server = os.getenv("MT5_SERVER")
        symbol = os.getenv("SYMBOL", "GOLD#")

        authorized = mt5.login(login, password=password, server=server)
        if authorized:
            logger.info(f"MT5 Connected to {server}")
            
            # Account Info
            account_info = mt5.account_info()
            if account_info:
                logger.info(f"Account Balance: {account_info.balance}")
                logger.info(f"Account Equity: {account_info.equity}")
                print("\n[RAW MT5 ACCOUNT INFO]")
                print(account_info)
            else:
                logger.error("Failed to get account info")

            # Symbol Info
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info:
                logger.info(f"Symbol {symbol} found.")
                print(f"\n[RAW MT5 SYMBOL INFO - {symbol}]")
                print(symbol_info)
            else:
                logger.error(f"Symbol {symbol} not found")

            # Rates
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 5)
            if rates is not None:
                df = pd.DataFrame(rates)
                df['time'] = pd.to_datetime(df['time'], unit='s')
                logger.info(f"Fetched {len(rates)} candles for {symbol}")
                print("\n[RAW MT5 RATES (Last 5)]")
                print(df)
            else:
                logger.error(f"Failed to get rates for {symbol}")

        else:
            logger.error(f"MT5 Login Failed: {mt5.last_error()}")
    
    except Exception as e:
        logger.error(f"MT5 Test Exception: {e}")
        traceback.print_exc()
    finally:
        mt5.shutdown()
    print("="*50 + "\n")

async def test_finnhub():
    """Test Finnhub News API"""
    print("\n" + "="*50)
    logger.info("--- Testing Finnhub ---")
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        logger.error("FINNHUB_API_KEY not found")
        return

    try:
        finnhub_client = finnhub.Client(api_key=api_key)
        news = finnhub_client.general_news('forex', min_id=0)
        logger.info(f"Fetched {len(news)} news items")
        print("\n[RAW FINNHUB NEWS (First 3)]")
        print(json.dumps(news[:3], indent=2))
    except Exception as e:
        logger.error(f"Finnhub Test Exception: {e}")
        traceback.print_exc()
    print("="*50 + "\n")

async def test_openai():
    """Test OpenAI API"""
    print("\n" + "="*50)
    logger.info("--- Testing OpenAI ---")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY not found")
        return

    client = AsyncOpenAI(api_key=api_key)
    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Return a JSON object with a 'message' key saying 'OpenAI Connection Successful'."}
            ],
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        logger.info("OpenAI Response Received")
        print("\n[RAW OPENAI RESPONSE]")
        print(content)
    except Exception as e:
        logger.error(f"OpenAI Test Exception: {e}")
        traceback.print_exc()
    print("="*50 + "\n")

async def test_telegram():
    """Test Telegram API"""
    print("\n" + "="*50)
    logger.info("--- Testing Telegram ---")
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    
    if not bot_token or not chat_id:
        logger.error("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not found")
        return

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": "🔔 <b>Test Message</b> from Gold Bot API Tester",
        "parse_mode": "HTML"
    }

    try:
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
            async with session.post(url, json=payload) as response:
                status = response.status
                text = await response.text()
                if status == 200:
                    logger.info("Telegram Message Sent Successfully")
                    print("\n[RAW TELEGRAM RESPONSE]")
                    print(text)
                elif status == 400:
                     logger.error(f"Telegram Failed (Bad Request): {text}")
                elif status == 401:
                     logger.error(f"Telegram Failed (Unauthorized): {text}")
                else:
                    logger.error(f"Telegram Failed: {status}")
                    print("\n[RAW TELEGRAM ERROR RESPONSE]")
                    print(text)
    except Exception as e:
        logger.error(f"Telegram Test Exception: {e}")
        traceback.print_exc()
    print("="*50 + "\n")

async def main():
    print("Starting API Tests...\n")
    # Run tests sequentially
    await test_mt5()
    await test_finnhub()
    await test_openai()
    await test_telegram()
    print("\nAPI Tests Completed.")

if __name__ == "__main__":
    asyncio.run(main())
