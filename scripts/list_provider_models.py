"""List the model ids that your Groq and NVIDIA keys can use (to fill GROQ_MODEL and NVIDIA_MODEL in .env).

Run from the project root:  python -m scripts.list_provider_models
Only model ids are printed, never the keys.
"""
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

PROVIDERS = (
    ("Groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/models"),
    ("NVIDIA", "NVIDIA_API_KEY", "https://integrate.api.nvidia.com/v1/models"),
)

for name, key_var, url in PROVIDERS:
    key = os.getenv(key_var)
    print(f"--- {name} ---")
    if not key:
        print(f"{key_var} is not set in .env, skipped.")
        continue
    try:
        response = httpx.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    except httpx.HTTPError as e:
        print(f"Could not reach {name}: {type(e).__name__}")
        continue
    if response.status_code != 200:
        print(f"{name} answered HTTP {response.status_code} (check the key).")
        continue
    ids = sorted(m.get("id", "?") for m in response.json().get("data", []))
    print(f"{len(ids)} models. First 40:")
    for model_id in ids[:40]:
        print("  ", model_id)