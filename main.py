# main.py
import logging
import time

import pandas as pd
import os
import argparse
import sys

# Import all necessary components
from config import get_config, PROFILES
from scrapers.ieee_scraper import IeeeScraper
from scrapers.acm_scraper import AcmScraper
from scrapers.usenix_scraper import UsenixScraper
from processing.post_processor import standardize_and_filter
from ai_services.query_generator import generate_search_queries
from processing.ai_processor import AIProcessor
from utils.logger_setup import setup_global_logger
from config import get_config, PROFILES
# ==============================================================================
#  1. Command-Specific Functions
# ==============================================================================

def handle_generate_queries(args):
    """Function for the 'generate-queries' command."""
    print(f"--- Running Command: generate-queries ---")
    generate_search_queries(args.topic, args.num)

def handle_scrape(args):
    """Function for the 'scrape' command."""
    print(f"--- Running Command: scrape ---")
    config = get_config(args.profile)

    if not args.query:
        print("Error: The 'scrape' command requires at least one query using --query.")
        sys.exit(1)

    all_raw_data = []
    scrapers_config = config["scrapers"]
    for i, query in enumerate(args.query):
        print(f"\nProcessing Query {i+1}/{len(args.query)}: \"{query}\"")
        # ... (This is the scraper execution loop from the previous main function)
        scrapers_to_run = []
        if scrapers_config["ieee"]["enabled"]:
            ieee_conf = scrapers_config["ieee"].copy() # 使用 .copy() 避免修改原始配置
            ieee_conf['search_query'] = query
            ieee_conf['debug_mode'] = args.debug
            scrapers_to_run.append(IeeeScraper(ieee_conf))

        if scrapers_config["acm"]["enabled"]:
            acm_conf = scrapers_config["acm"].copy()
            acm_conf['search_query'] = query
            acm_conf['debug_mode'] = args.debug
            scrapers_to_run.append(AcmScraper(acm_conf))

        if scrapers_config["usenix"]["enabled"]:
            usenix_conf = scrapers_config["usenix"].copy()
            usenix_conf['search_term'] = query
            usenix_conf['debug_mode'] = args.debug
            scrapers_to_run.append(UsenixScraper(usenix_conf))

        for scraper in scrapers_to_run:
            raw_df = scraper.execute()
            if not raw_df.empty:
                if config.get("save_raw_data", False):
                    # 1. 构建原始数据输出目录
                    raw_output_dir = os.path.join(config["output_dir"], config["raw_output_subdir"])
                    os.makedirs(raw_output_dir, exist_ok=True)

                    # 2. 生成一个唯一且可读的文件名
                    timestamp = int(time.time())
                    source_name = scraper.source_name.lower()
                    # 将查询词中的空格替换为下划线，并取前20个字符，以防文件名过长
                    safe_query_part = query.replace(" ", "_")[:20]
                    raw_filename = f"{timestamp}_{source_name}_{safe_query_part}.csv"
                    raw_filepath = os.path.join(raw_output_dir, raw_filename)

                    try:
                        # 3. 保存文件
                        raw_df.to_csv(raw_filepath, index=False, encoding='utf-8-sig')
                        print(f"  -> 原始数据已保存至: {raw_filepath}")
                    except Exception as e:
                        print(f"  -> 错误：保存原始数据失败: {e}")
                # ++ END: 新增的原始数据保存逻辑 ++

                # 将原始数据添加到列表中，以进行后续的标准化处理
                source_name_lower = scraper.source_name.lower()
                all_raw_data.append((raw_df, source_name_lower, scrapers_config[source_name_lower]))

    if not all_raw_data:
        print("\nScraping complete. No data was found.")
        return

    # Standardize and save the raw scraped data
    all_processed_data = []
    for raw_df, source_name, source_config in all_raw_data:
        # Note: We pass STANDARD_COLUMNS from the config to ensure consistency
        processed_df = standardize_and_filter(raw_df, source_name, source_config, config.get("STANDARD_COLUMNS", []))
        all_processed_data.append(processed_df)

    final_df = pd.concat(all_processed_data, ignore_index=True)
    final_df.drop_duplicates(subset=['title', 'doi_url'], inplace=True, keep='first')

    output_dir = config["output_dir"]
    if not os.path.exists(output_dir): os.makedirs(output_dir)
    output_path = os.path.join(output_dir, args.output)
    final_df.to_csv(output_path, index=False, encoding='utf-8-sig')
    print(f"\n✅ Scraping and standardization complete. Data saved to: {output_path}")

def handle_process_ai(args):
    """Function for the 'process-ai' command."""
    print(f"--- Running Command: process-ai ---")
    config = get_config(args.profile)

    if not os.path.exists(args.input):
        print(f"Error: Input file not found at '{args.input}'")
        sys.exit(1)

    print(f"Reading data from: {args.input}")
    df = pd.read_csv(args.input, encoding='utf-8-sig')

    if not config["ai_processing"]["enabled"]:
        print("Warning: AI processing is disabled in the selected profile. No action will be taken.")
        return

    ai_processor = AIProcessor(config["ai_processing"])
    processed_df = ai_processor.process_dataframe(df)

    output_dir = config["output_dir"]
    if not os.path.exists(output_dir): os.makedirs(output_dir)

    output_path = os.path.join(output_dir, args.output)
    processed_df.to_csv(output_path, index=False, encoding='utf-8-sig')
    print(f"\n✅ AI processing complete. Enriched data saved to: {output_path}")

    # Also save the 'yes' file if classification was run
    if "classify" in config["ai_processing"]["active_ai_tasks"]:
        df_yes = processed_df[processed_df["ai_answer"] == "yes"].copy()
        yes_output_path = os.path.join(output_dir, "yes_" + args.output)
        df_yes.to_csv(yes_output_path, index=False, encoding='utf-8-sig')
        print(f" -> Filtered 'yes' data saved to: {yes_output_path}")



def handle_run_pipeline(args):
    """Function for the 'run-pipeline' command (the original full workflow)."""
    print(f"--- Running Command: run-pipeline (End-to-End) ---")
    config = get_config(args.profile)
    search_queries = []

    # 1. Determine search queries ...
    if args.topic:
        print(f"Topic provided: \"{args.topic}\". Generating search queries...")
        search_queries = [args.topic]
        if config["ai_processing"]["enabled"]:
            generated_queries = generate_search_queries(args.topic, 3)
            if generated_queries:
                search_queries.extend(generated_queries)
            search_queries = sorted(list(set(search_queries)))
        print(f" -> Will use queries: {search_queries}")
    elif args.query:
        search_queries = args.query
        print(f"Specific queries provided. Using: {search_queries}")

    # 2. Scrape data ...
    temp_scrape_output = "temp_scraped_data.csv"
    scrape_args = argparse.Namespace(
        profile=args.profile,
        query=search_queries,
        output=temp_scrape_output,
        debug=args.debug
    )
    handle_scrape(scrape_args)

    temp_scrape_path = os.path.join(config["output_dir"], temp_scrape_output)
    if not os.path.exists(temp_scrape_path):
        print("\nPipeline stopped: Scraping phase yielded no data.")
        return

    # 3. Process the scraped data with AI (if enabled and not skipped)
    if not args.no_ai_process and config["ai_processing"]["enabled"]:
        # ==============================================================================
        #  MODIFICATION: Use args.output instead of a hardcoded filename
        # ==============================================================================
        process_ai_args = argparse.Namespace(
            profile=args.profile,
            input=temp_scrape_path,
            output=args.output,  # <-- Use the output filename from the command line
            debug=args.debug
        )
        handle_process_ai(process_ai_args)
        # ==============================================================================
    else:
        if args.no_ai_process:
            print("\nSkipping AI processing as requested by the --no-ai-process flag.")
        else:
            print("\nSkipping AI processing because it is disabled in the current profile.")

        # ==============================================================================
        #  MODIFICATION: Rename the temp file to the user-specified output filename
        # ==============================================================================
        final_path = os.path.join(config["output_dir"], args.output) # <-- Use the correct final path
        os.rename(temp_scrape_path, final_path)
        print(f"Final scraped data available at: {final_path}")

    # 4. Cleanup the temporary file if it still exists
    if os.path.exists(temp_scrape_path):
        os.remove(temp_scrape_path)


# ==============================================================================
#  2. Main Argparse Setup
# ==============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="A modular CLI for scraping and processing academic papers.",
        formatter_class=argparse.RawTextHelpFormatter # For better help text formatting
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help="启用详细的调试日志，此选项将覆盖配置文件中的日志级别设置。"
    )
    subparsers = parser.add_subparsers(dest="command", required=True, help="Available commands")

    # --- Parser for the 'generate-queries' command ---
    parser_gen = subparsers.add_parser("generate-queries", help="Use AI to generate search query variations for a topic.")
    parser_gen.add_argument("-t", "--topic", type=str, required=True, help="The high-level research topic.")
    parser_gen.add_argument("-n", "--num", type=int, default=3, help="Number of query variations to generate.")
    parser_gen.set_defaults(func=handle_generate_queries)

    # --- Parser for the 'scrape' command ---
    parser_scrape = subparsers.add_parser("scrape", help="Run scrapers for given queries and save the raw, standardized data.")
    parser_scrape.add_argument("-p", "--profile", type=str, default="default", choices=PROFILES.keys(), help="Configuration profile to use.")
    parser_scrape.add_argument("-q", "--query", type=str, nargs='+', required=True, help="One or more search queries (use quotes for multi-word queries).")
    parser_scrape.add_argument("-o", "--output", type=str, default="scraped_data.csv", help="Output filename for the scraped data.")
    parser_scrape.set_defaults(func=handle_scrape)

    # --- Parser for the 'process-ai' command ---
    parser_ai = subparsers.add_parser("process-ai", help="Process an existing CSV file with AI (classification, translation, etc.).")
    parser_ai.add_argument("-p", "--profile", type=str, default="default", choices=PROFILES.keys(), help="Configuration profile to use (determines AI tasks).")
    parser_ai.add_argument("-i", "--input", type=str, required=True, help="Path to the input CSV file to process.")
    parser_ai.add_argument("-o", "--output", type=str, default="ai_processed_data.csv", help="Output filename for the enriched data.")
    parser_ai.set_defaults(func=handle_process_ai)

    # --- Parser for the 'run-pipeline' command ---
    parser_pipe = subparsers.add_parser("run-pipeline", help="Run the full end-to-end pipeline (query generation -> scrape -> AI process).")
    parser_pipe.add_argument("-p", "--profile", type=str, default="default", choices=PROFILES.keys(), help="Configuration profile to use for the entire run.")
    group = parser_pipe.add_mutually_exclusive_group(required=True)
    group.add_argument("-t", "--topic", type=str, help="The high-level research topic to start with (will auto-generate queries).")
    group.add_argument("-q", "--query", type=str, nargs='+', help="One or more specific search queries to use directly.")
    parser_pipe.add_argument("--no-ai-process", action='store_true', help="Run the pipeline but skip the final AI processing stage.")
    parser_pipe.add_argument(
        "-o", "--output",
        type=str,
        default="pipeline_final_data.csv",
        help="Output filename for the final data."
    )
    parser_pipe.set_defaults(func=handle_run_pipeline)

    # Parse args and call the function associated with the chosen command
    args = parser.parse_args()

    profile_name = "default"
    if 'profile' in args and args.profile:
        profile_name = args.profile

    config = get_config(profile_name)

    # 确定最终的日志级别：命令行 --debug 优先级最高
    if args.debug:
        final_log_level = "DEBUG"
        print("[System Info] Command-line --debug flag detected. Forcing DEBUG log level.")
    else:
        final_log_level = config.get("log_level", "INFO") # 从配置中读取，默认为 INFO
    # 3. 调用全局日志配置函数！
    setup_global_logger(level_str=final_log_level)


    logging.info(f"使用配置档案 '{profile_name}' 运行。")

    # 4. 执行命令对应的函数
    # 现在程序中的任何位置调用 logging 都会遵循我们刚刚设置的级别
    try:
        # 注入 debug_mode 的逻辑保持不变，它只控制是否无头
        if 'debug' not in config:
            # 在 main 函数中为 args 添加 debug 属性
            if not hasattr(args, 'debug'):
                args.debug = False
        args.func(args)
    except Exception as e:
        logging.error("程序执行过程中发生未捕获的异常:", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()