# /ai_services/query_generator.py
import json
from .client import client # Import our central client

def generate_search_queries(topic: str, num_queries: int = 3) -> list[str]:
    """
    Uses an LLM to generate a list of effective search queries for academic databases.
    """
    print(f"Asking AI to generate {num_queries} search queries for the topic: '{topic}'...")

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert academic research assistant. The user will provide a topic. "
                        "Your task is to generate several distinct, effective search queries for academic databases like IEEE Xplore and ACM Digital Library. "
                        "Use boolean operators (AND, OR), phrase searching with double quotes (\"\"), and specific keywords. "
                        f"Respond with a JSON object containing a single key 'queries' which is a list of exactly {num_queries} query strings."
                    )
                },
                {"role": "user", "content": f"Topic: {topic}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.5,
        )
        response_content = resp.choices[0].message.content
        queries = json.loads(response_content).get("queries", [])

        if queries and isinstance(queries, list):
            print("AI generated the following queries:")
            for q in queries:
                print(f"  - \"{q}\"")
            return queries

        print("AI failed to generate valid queries. Falling back to the original topic.")
        return [topic] # Fallback
    except Exception as e:
        print(f"Error during AI query generation: {e}. Falling back to the original topic.")
        return [topic] # Fallback