"""Small Gemini wrapper: JSON answers, waits between calls, saved replies, and a fallback model if quota runs out.

The key is read from GEMINI_API_KEY in .env (not in git) and is never printed.
"""

import hashlib
import json
import os
import re
import time

from dotenv import load_dotenv

from _common import PROCESSED, ROOT

CACHE = PROCESSED / "llm_cache"


class QuotaFinished(RuntimeError):
    pass


class Gemini:
    def __init__(self, wait_seconds=6):
        load_dotenv(ROOT / ".env")
        from google import genai
        from google.genai import types
        self.types, self.wait, self.last = types, wait_seconds, 0.0
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                                   http_options=types.HttpOptions(timeout=90_000))      # 90 seconds
        names = [m.name.replace("models/", "") for m in self.client.models.list()]
        stable = [n for n in names if re.fullmatch(r"gemini-[\d.]+-flash(-lite)?", n)]
        version = lambda n: float(re.search(r"gemini-([\d.]+)", n).group(1))
        # newest full Flash model first, then newest Lite models, which have their own free quota
        self.models = sorted(stable, key=lambda n: ("lite" in n, -version(n)))[:4]
        self.used = {}
        CACHE.mkdir(exist_ok=True)

    def ask(self, instructions, message):
        """Return (answer, model name). The same question is never sent twice."""
        file = CACHE / (hashlib.sha256((instructions + message).encode()).hexdigest()[:20] + ".json")
        if file.exists():
            saved = json.loads(file.read_text())
            return saved["answer"], saved["model"]
        settings = self.types.GenerateContentConfig(system_instruction=instructions, temperature=0.2,
                                                    response_mime_type="application/json")
        failures = 0
        while self.models:
            time.sleep(max(0, self.wait - (time.time() - self.last)))
            self.last = time.time()
            model = self.models[0]
            try:
                reply = self.client.models.generate_content(model=model, contents=message, config=settings)
                answer = json.loads(reply.text)
            except json.JSONDecodeError:
                failures += 1
                if failures >= 3:
                    return None, model
                continue
            except Exception as error:
                code = getattr(error, "code", None) or (504 if "timeout" in type(error).__name__.lower() else None)
                if code not in (404, 429, 500, 502, 503, 504):
                    raise RuntimeError(f"Gemini call failed: {type(error).__name__} {code}") from None
                failures += 1
                if code in (404, 429) and failures < 2 and code == 429:
                    time.sleep(45)                      # may only be the per-minute limit
                elif failures >= 2 or code == 404:
                    print(f"  {model}: error {code}, moving to the next model", flush=True)
                    self.models.pop(0)
                    failures = 0
                else:
                    time.sleep(15)
                continue
            file.write_text(json.dumps({"model": model, "answer": answer}))
            self.used[model] = self.used.get(model, 0) + 1
            return answer, model
        raise QuotaFinished("No Gemini model has quota left")
