# edge_server/llm/response_parser.py
# ─────────────────────────────────────────────
# Parses the LLM raw response into a clean dict.
# LLM is asked to return JSON — this extracts
# and validates that JSON.
# ─────────────────────────────────────────────

import json
import re


class ResponseParser:

    def parse(self, raw_response: str) -> dict | None:
        """
        Extracts JSON from LLM response.
        Returns dict with keys:
          chosen_edge, confidence, reason, fallback_edge
        Returns None if parsing fails.
        """
        # try direct parse first
        try:
            return json.loads(raw_response)
        except json.JSONDecodeError:
            pass

        # try extracting JSON block from response
        match = re.search(r'\{.*?\}', raw_response, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        print(f"[response_parser] failed to parse: {raw_response[:200]}")
        return None