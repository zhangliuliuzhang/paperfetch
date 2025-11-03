# /ai_services/ai_tasks.py
from abc import ABC, abstractmethod
import json
from .client import client # Use our central client

class AITask(ABC):
    """Abstract Base Class for all AI processing tasks."""
    def __init__(self, model: str, task_config: dict | None = None):
        self.model = model
        self.task_config = task_config or {}

    @abstractmethod
    def execute(self, title: str, abstract: str) -> dict:
        """
        Executes the task for a given paper.
        Must return a dictionary where keys are new column names
        and values are the results.
        e.g., {'ai_answer': 'yes'}
        """
        pass

# --- Concrete Task Implementations ---

class ClassificationTask(AITask):
    """A task to classify a paper's relevance."""
    def execute(self, title: str, abstract: str) -> dict:
        prompt = self.task_config.get(
            "prompt",
            "You are a classifier. Is this paper relevant? Respond with {\"answer\": \"yes\"} or {\"answer\": \"no\"}."
        )
        result = {"ai_answer": "no"} # Default to 'no' on failure

        if not all(isinstance(s, str) and s.strip() for s in [title, abstract]):
            return result

        try:
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": f"Title: {title}\n\nAbstract: {abstract}"},
                ],
                response_format={"type": "json_object"},
            )
            parsed_json = json.loads(resp.choices[0].message.content)
            answer = parsed_json.get("answer", "no").lower()
            result["ai_answer"] = answer if answer in ["yes", "no"] else "no"
        except Exception as e:
            print(f"  -> [ClassificationTask] Error: {e}")

        return result

class TranslationTask(AITask):
    """A task to translate title and abstract to Chinese."""
    def _translate_text(self, text: str) -> str:
        if not isinstance(text, str) or not text.strip():
            return ""
        try:
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a professional translator. Translate the following English text into Simplified Chinese. Output only the translated text."},
                    {"role": "user", "content": text}
                ],
                temperature=0,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            print(f"  -> [TranslationTask] Error: {e}")
            return ""

    def execute(self, title: str, abstract: str) -> dict:
        cn_title = self._translate_text(title)
        cn_abstract = self._translate_text(abstract)
        return {
            "chinese_title": cn_title,
            "chinese_abstract": cn_abstract
        }

# You can easily add more tasks here in the future!
# class SummarizationTask(AITask):
#     def execute(self, title: str, abstract: str) -> dict:
#         # ... logic to generate a summary ...
#         summary = self._summarize(abstract)
#         return {"summary": summary}