# /processing/ai_processor.py
import time
import pandas as pd
from tqdm import tqdm

# Import the new task classes
from ai_services.ai_tasks import ClassificationTask, TranslationTask, AITask

class AIProcessor:
    """
    A task runner that executes a pipeline of AI tasks on a DataFrame.
    """
    # A mapping from config string to the actual Task class
    TASK_REGISTRY = {
        "classify": ClassificationTask,
        "translate": TranslationTask,
        # "summarize": SummarizationTask, # Register new tasks here
    }

    def __init__(self, config: dict):
        self.model = config.get("model", "gpt-4o-mini")
        self.delay = config.get("rate_limit_delay", 0.0)
        self.tasks: list[AITask] = []

        # Dynamically instantiate the tasks based on the config
        active_tasks = config.get("active_ai_tasks", [])
        task_configs = config.get("task_configs", {})

        for task_name in active_tasks:
            if task_name in self.TASK_REGISTRY:
                task_class = self.TASK_REGISTRY[task_name]
                specific_config = task_configs.get(task_name, {})
                self.tasks.append(task_class(model=self.model, task_config=specific_config))
                print(f"AI Task Enabled: {task_name}")
            else:
                print(f"Warning: AI task '{task_name}' not found in registry. Skipping.")

    def process_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Processes the DataFrame by applying the configured pipeline of AI tasks to each row.
        """
        if not self.tasks:
            print("No active AI tasks. Skipping AI processing.")
            return df

        print(f"\n{'='*20}\n--- Starting AI Task Pipeline ---\n{'='*20}")

        # We'll build a list of dictionaries with the new data
        results_list = []

        for _, row in tqdm(df.iterrows(), total=len(df), desc="AI Processing Pipeline"):
            title = row.get("title", "")
            abstract = row.get("abstract", "")

            # This dictionary will collect results from all tasks for this row
            row_results = {}

            # Execute each loaded task in order
            for task in self.tasks:
                task_output = task.execute(title, abstract)
                row_results.update(task_output)

            results_list.append(row_results)

            if self.delay > 0:
                time.sleep(self.delay)

        # Create a new DataFrame from the results and join it to the original
        if results_list:
            ai_df = pd.DataFrame(results_list, index=df.index)
            # Use a left join to add the new columns
            # Ensure no column conflicts by dropping existing ai columns if they exist
            cols_to_drop = [col for col in ai_df.columns if col in df.columns]
            df = df.drop(columns=cols_to_drop)
            processed_df = df.join(ai_df)
        else:
            processed_df = df

        print("--- AI Task Pipeline Complete ---")
        return processed_df