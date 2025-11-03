# /ai_services/client.py
import os
from openai import OpenAI

# It is strongly recommended to set the API key as an environment variable.
# The client will automatically pick it up.
# If you use a proxy or private service, you can configure the base_URL here.
client = OpenAI(
    base_url="https://a1.aizex.me/v1", # Optional: uncomment if you use a proxy
    api_key=os.getenv("OPENAI_API_KEY")
)

# Check if the API key is available
if not client.api_key:
    raise ValueError(
        "OPENAI_API_KEY environment variable not found. "
        "Please set it before running the application."
    )