# edge_server/llm/llm_client.py

import os
import time
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

MODEL       = "llama-3.3-70b-versatile"   # fast Groq model
MAX_RETRIES = 3
RETRY_DELAY = 2


class LLMClient:

    def __init__(self):
        api_key = os.getenv("LLM_API_KEY")
        if not api_key:
            raise ValueError("LLM_API_KEY not found in .env")

        # Groq uses OpenAI-compatible API — just change the base_url
        self.client = OpenAI(
            api_key  = api_key,
            base_url = "https://api.groq.com/openai/v1"
        )
        print(f"[llm_client] model={MODEL} · provider=groq")

    def call(self, prompt: str) -> str:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self.client.chat.completions.create(
                    model       = MODEL,
                    messages    = [{"role": "user", "content": prompt}],
                    temperature = 0.0
                )
                return response.choices[0].message.content.strip()

            except Exception as e:
                print(f"[llm_client] attempt {attempt} failed: {e}")
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY)

        raise RuntimeError(f"[llm_client] all {MAX_RETRIES} attempts failed")