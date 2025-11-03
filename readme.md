## 环境配置
安装python环境
```cmd
pip install -r requirements.txt
```


## 使用说明


#### 1. Just Generate Queries
See what the AI thinks are good search terms for your topic.
```bash
python main.py generate-queries --topic "CI/CD security"
```

#### 2. Scrape Data for Specific Queries
You decided on the queries yourself and want to run a quick scan.
```bash
python main.py scrape --profile quick_scan --query "CI/CD pipeline vulnerabilities" "GitHub Actions security" --output my_cicd_papers.csv
```
This will create a file named `my_cicd_papers.csv` in your output directory.

#### 3. Process an Existing File with AI
You have a CSV from a previous run (or another source) and now want to classify the papers.
```bash
python main.py process-ai --profile classify_only --input outputs/my_cicd_papers.csv --output my_cicd_papers_classified.csv
```

#### 4. Run the Full Pipeline
You want the original, "do everything for me" experience.
```bash
python main.py run-pipeline --profile deep_dive_ai --topic "software supply chain"
```

#### 5. Run the Pipeline but Skip the Final AI Step
```bash
python main.py run-pipeline --profile deep_dive_ai --topic "software supply chain" --no-ai-process
```

#### 6. Get Help
See all commands and their options at any time.
```bash
python main.py --help
# or for a specific command
python main.py scrape --help
```

This new structure is the gold standard for creating flexible and powerful command-line tools. It perfectly separates concerns, makes each piece of functionality independently testable, and gives you the fine-grained control you requested.