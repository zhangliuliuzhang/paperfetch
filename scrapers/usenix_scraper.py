import time
import pandas as pd
import re
import logging
from typing import List, Dict, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from urllib.parse import urljoin, quote

from tqdm import tqdm
from .base_scraper import BaseScraper

# 初始化模块级 logger
logger = logging.getLogger(__name__)

class UsenixScraper(BaseScraper):
    """
    封装了从 USENIX 网站爬取论文逻辑的爬虫。
    第二阶段使用高效的分块并发模型获取详情。
    """

    def __init__(self, config: dict):
        super().__init__(config)
        self.debug_mode = self.config.get('debug_mode', False)
        self.max_workers = self.config.get('max_workers', 8)

    @property
    def source_name(self) -> str:
        return 'USENIX'

    def _init_driver(self, is_detail_fetcher=False) -> webdriver.Chrome:
        headless = not self.debug_mode
        mode_desc = "详情页" if is_detail_fetcher else "列表页"
        logger.info(f"正在为 [{mode_desc}] 初始化 WebDriver (无头模式: {headless})...")

        options = webdriver.ChromeOptions()
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        options.add_argument(f'user-agent={user_agent}')
        options.add_argument("--disable-blink-features=AutomationControlled")

        if headless:
            options.add_argument("--headless=new")

        if is_detail_fetcher:
            options.add_argument('blink-settings=imagesEnabled=false')

        options.add_argument("--window-size=1920,1080")
        options.add_argument('--log-level=3')

        try:
            service = ChromeService(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            return driver
        except Exception as e:
            logger.error(f"初始化 WebDriver 时发生严重错误: {e}", exc_info=True)
            raise

    # --- Part 1: 列表页爬取 (串行) ---
    def _fetch_paper_list(self, driver: webdriver.Chrome, start_url: str, query: str) -> List[Dict[str, str]]:
        # ... 此方法内容保持不变 ...
        driver.get(start_url)
        paper_list = []
        page_count = 1
        query_words = query.lower().split()

        while True:
            logger.info(f"正在爬取列表第 {page_count} 页...")
            try:
                WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, 'table.proceedings tbody tr')))
            except TimeoutException:
                logger.warning(f"在第 {page_count} 页等待论文列表超时或未找到，可能没有搜索结果。")
                break
            rows = driver.find_elements(By.CSS_SELECTOR, 'table.proceedings tbody tr')
            if not rows: break

            for row in rows:
                title = "未知标题"
                try:
                    title_element = row.find_element(By.CSS_SELECTOR, 'td:nth-child(2) a')
                    title = title_element.text
                    is_relevant = all(word in title.lower() for word in query_words)
                    if page_count > 3 and not is_relevant:
                        logger.info(f"在第 {page_count} 页发现标题与查询不相关，提前停止爬取。")
                        return paper_list
                    conference = row.find_element(By.CSS_SELECTOR, 'td:nth-child(1) a').text
                    detail_link = urljoin(driver.current_url, title_element.get_attribute('href'))
                    year = ""
                    if self.config.get("scrape_year", True):
                        match = re.search(r"(\d{4})|(?<=\')(\d{2})", conference)
                        if match:
                            four_digit, two_digit = match.groups()
                            if four_digit: year = four_digit
                            elif two_digit: year = "20" + two_digit
                    paper_list.append({'会议': conference, '标题': title, '详情链接': detail_link, '年份': year})
                except NoSuchElementException: pass
            try:
                next_button = driver.find_element(By.CSS_SELECTOR, 'li.pager-next a')
                driver.execute_script("arguments[0].click();", next_button)
                page_count += 1; time.sleep(2)
            except NoSuchElementException: break
        return paper_list


    # --- Part 2: 详情页爬取 (分块并发) ---
    def _get_single_usenix_detail(self, driver: webdriver.Chrome, paper_url: str) -> Dict[str, str]:
        """在已有的浏览器中获取单个USENIX页面的详情。"""
        details = {'摘要': 'N/A', 'PDF链接': 'N/A'}
        try:
            driver.get(paper_url)
            abstract_selector = 'div.field-name-field-paper-description .field-item p'
            wait = WebDriverWait(driver, 10)
            abstract_element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, abstract_selector)))
            details['摘要'] = abstract_element.text.strip()
        except (NoSuchElementException, TimeoutException):
            logger.debug(f"在页面 {paper_url} 未找到摘要。")

        try:
            pdf_selector = 'div.field-name-field-final-paper-pdf a'
            pdf_element = driver.find_element(By.CSS_SELECTOR, pdf_selector)
            details['PDF链接'] = pdf_element.get_attribute('href')
        except NoSuchElementException:
            logger.debug(f"在页面 {paper_url} 未找到PDF链接。")
        return details

    def _process_usenix_chunk(self, chunk: List[Tuple[int, Dict]]) -> List[Tuple[int, Dict]]:
        """一个线程的工作单元：初始化一个浏览器，处理一个块，然后关闭。"""
        driver = None
        results_for_chunk = []
        try:
            driver = self._init_driver(is_detail_fetcher=True)
            for index, paper_info in chunk:
                details = self._get_single_usenix_detail(driver, paper_info['详情链接'])
                paper_info.update(details)
                results_for_chunk.append((index, paper_info))
        except Exception as e:
            logger.error(f"处理USENIX URL块时发生线程级错误: {e}", exc_info=True)
        finally:
            if driver:
                driver.quit()
        return results_for_chunk

    def _fetch_usenix_details_concurrently(self, paper_list: List[Dict]) -> List[Dict]:
        papers_with_indices = list(enumerate(paper_list))
        total_items = len(papers_with_indices)
        if total_items == 0:
            return []

        final_results = [None] * total_items

        # --- 新增：动态线程数计算逻辑 ---
        calculated_workers = (total_items + 49) // 50
        actual_workers = max(1, min(calculated_workers, self.max_workers))
        logger.info(f"详情爬取：共 {total_items} 条。计划分配 {calculated_workers} 个线程。最大限制 {self.max_workers} 个。实际使用 {actual_workers} 个线程。")
        # --- 逻辑结束 ---

        chunks = np.array_split(papers_with_indices, actual_workers)
        chunks = [chunk.tolist() for chunk in chunks if chunk.size > 0]

        with ThreadPoolExecutor(max_workers=actual_workers) as executor:
            future_to_chunk = {executor.submit(self._process_usenix_chunk, chunk): chunk for chunk in chunks}
            with tqdm(total=total_items, desc="获取USENIX论文详情") as progress:
                for future in as_completed(future_to_chunk):
                    chunk_results = future.result()
                    if not chunk_results: continue
                    for original_index, updated_paper_info in chunk_results:
                        final_results[original_index] = updated_paper_info
                    progress.update(len(chunk_results))
        return [item for item in final_results if item is not None]

    # --- 主执行方法 ---
    def execute(self) -> pd.DataFrame:
        logger.info(f"\n{'='*20}\n--- 启动 {self.source_name} 爬虫 ---\n{'='*20}")
        try:
            search_term = self.config['search_term']
            encoded_term = quote(search_term)
            start_url = 'https://www.usenix.org/publications/proceedings/' + encoded_term
        except KeyError:
            logger.error("配置文件中缺少 'search_term'。")
            return pd.DataFrame()

        logger.info(f"目标URL: {start_url}")

        # --- Stage 1 ---
        list_driver = self._init_driver()
        try:
            paper_list = self._fetch_paper_list(list_driver, start_url, search_term)
        finally:
            if list_driver:
                list_driver.quit()

        if not paper_list:
            logger.warning("未抓取到任何论文列表。")
            return pd.DataFrame()

        logger.info(f"第一阶段完成，找到 {len(paper_list)} 篇论文的基础信息。")

        # --- Stage 2 ---
        if self.config.get("scrape_abstract_and_pdf", True):
            logger.info(f"第二阶段：开始并发获取 {len(paper_list)} 篇论文的详情...")
            all_papers_data = self._fetch_usenix_details_concurrently(paper_list)
        else:
            logger.info("配置要求跳过摘要和PDF链接的爬取。")
            all_papers_data = paper_list

        if not all_papers_data:
            return pd.DataFrame()

        df = pd.DataFrame(all_papers_data)

        conference_filter = self.config.get('conference_filter_broad', '').strip()
        if conference_filter:
            logger.info(f"正在根据宽泛过滤器 '{conference_filter}' 筛选结果...")
            mask = df['会议'].str.contains(conference_filter, case=False, na=False)
            df = df[mask].reset_index(drop=True)

        logger.info(f"--- {self.source_name} 爬虫完成，共抓取 {len(df)} 条原始数据。 ---")
        return df
