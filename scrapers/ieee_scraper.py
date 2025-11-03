import pandas as pd
from pandas import DataFrame
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
import time
import json
import re
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Tuple, Dict, List
import logging
import numpy as np  # 引入numpy用于高效地分割列表

from tqdm import tqdm
from webdriver_manager.chrome import ChromeDriverManager

from .base_scraper import BaseScraper

# 初始化一个模块级的 logger
logger = logging.getLogger(__name__)

class IeeeScraper(BaseScraper):
    """
    封装了从 IEEE Xplore 爬取论文的逻辑。
    这是一个两阶段爬虫：
    1. _fetch_paper_list: 串行获取论文列表和基本信息。
    2. _fetch_details_concurrently: 使用高效的分块并发模型获取详情。
    """
    def __init__(self, config: dict):
        super().__init__(config)
        self.debug_mode = self.config.get('debug_mode', False)
        self.max_workers = self.config.get('max_workers', 8) # 可在配置中指定最大线程数

    @property
    def source_name(self) -> str:
        return 'IEEE'

    # --- WebDriver 初始化 ---
    def _init_driver(self, is_detail_fetcher=False) -> webdriver.Chrome:
        """
        统一的、健壮的 WebDriver 初始化方法。
        """
        headless = not self.debug_mode
        mode_desc = "详情页" if is_detail_fetcher else "列表页"
        logger.info(f"正在为 [{mode_desc}] 初始化 WebDriver (无头模式: {headless})...")

        options = webdriver.ChromeOptions()
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        options.add_argument(f'user-agent={user_agent}')
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)

        if headless:
            options.add_argument("--headless=new")
            options.add_argument("--window-size=1920,1080")

        # 详情页爬虫可以禁用图片加载，提高速度
        if is_detail_fetcher:
            options.add_argument('blink-settings=imagesEnabled=false')

        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            logger.debug(f"[{mode_desc}] WebDriver 初始化成功。")
            return driver
        except Exception as e:
            logger.error(f"初始化 WebDriver 时发生严重错误: {e}", exc_info=True)
            raise

    # --- Part 1: 列表页爬取 ---
    def _build_search_url(self) -> str:
        base_url = "https://ieeexplore.ieee.org/search/searchresult.jsp"
        params = [
            ("queryText", self.config['search_query']), ("highlight", "true"),
            ("returnType", "SEARCH"), ("matchPubs", "true"),
            ("refinements", ["ContentType:Conferences", "ContentType:Journals"]),
            ("returnFacets", "ALL")
        ]
        if self.config.get('start_year') and self.config.get('end_year'):
            params.append(("ranges", f"{self.config['start_year']}_{self.config['end_year']}_Year"))

        url = f"{base_url}?{urlencode(params, doseq=True)}"
        logger.debug(f"构建的搜索 URL: {url}")
        return url

    def _apply_filters(self, driver: webdriver.Chrome):
        keyword = self.config.get('publication_keyword_filter')
        if not keyword:
            logger.info("未配置出版物筛选关键字，跳过筛选步骤。")
            return
        try:
            logger.info(f"正在应用出版物筛选，关键字: '{keyword}'")
            wait = WebDriverWait(driver, 15)

            publication_button = wait.until(EC.element_to_be_clickable((By.ID, "reg-PublicationTitle-facet")))
            driver.execute_script("arguments[0].click();", publication_button)
            logger.debug("'出版物标题'筛选面板已展开。")
            time.sleep(1)

            search_box_css = "input[placeholder='Enter Title'][aria-label='Enter search text']"
            search_box = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, search_box_css)))
            search_box.clear()
            search_box.send_keys(keyword)
            logger.debug(f"已在筛选框中输入关键字: {keyword}")
            time.sleep(2)

            while True:
                try:
                    show_more_button_css = "div#reg-PublicationTitle-list button.xpl-btn-text"
                    show_more_button = WebDriverWait(driver, 2).until(EC.element_to_be_clickable((By.CSS_SELECTOR, show_more_button_css)))
                    driver.execute_script("arguments[0].click();", show_more_button)
                    logger.debug("点击了 'Show More…' 按钮，等待新内容加载...")
                    time.sleep(2)
                except TimeoutException:
                    logger.debug("未找到更多 'Show More…' 按钮，所有选项已加载。")
                    break
                except Exception as e:
                    logger.warning(f"点击 'Show More…' 时发生非致命错误: {e}")
                    break

            checkbox_xpath = "//ul[contains(@class, 'Typeahead-menu')]//input[@type='checkbox']"
            all_checkboxes = wait.until(EC.presence_of_all_elements_located((By.XPATH, checkbox_xpath)))
            checkbox_count = len(all_checkboxes)
            logger.info(f"找到 {checkbox_count} 个匹配的复选框，准备勾选。")

            for i in range(checkbox_count):
                try:
                    checkboxes_fresh = wait.until(EC.presence_of_all_elements_located((By.XPATH, checkbox_xpath)))
                    current_checkbox = checkboxes_fresh[i]
                    if not current_checkbox.is_selected():
                        driver.execute_script("arguments[0].scrollIntoView(true);", current_checkbox)
                        current_checkbox.click()
                        logger.debug(f"已勾选第 {i+1}/{checkbox_count} 个复选框。")
                except StaleElementReferenceException:
                    logger.warning(f"捕获到 StaleElementReferenceException，正在重试第 {i+1} 个复选框。")
                    time.sleep(0.5)
                    checkboxes_retry = driver.find_elements(By.XPATH, checkbox_xpath)
                    if i < len(checkboxes_retry) and not checkboxes_retry[i].is_selected():
                        checkboxes_retry[i].click()
                except Exception as e:
                    logger.error(f"勾选第 {i+1} 个复选框时发生错误: {e}", exc_info=True)

            logger.debug("所有复选框勾选任务完成。")

            apply_button = wait.until(EC.element_to_be_clickable((By.ID, "Publication Title-apply-btn")))
            apply_button.click()
            logger.info("出版物筛选已成功应用！")
            time.sleep(2) # 等待筛选结果刷新
        except Exception as e:
            logger.error(f"应用筛选时发生严重错误: {e}", exc_info=True)

    def _fetch_paper_list(self, url: str) -> DataFrame:
        driver = None
        results = []
        try:
            driver = self._init_driver(is_detail_fetcher=False)
            driver.get(url)

            try:
                accept_button = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.ID, "onetrust-accept-btn-handler")))
                accept_button.click(); logger.info("已自动点击 'Accept All Cookies' 按钮。")
            except TimeoutException:
                logger.debug("未找到 Cookie 按钮，或无需点击。")

            WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.CSS_SELECTOR, "xpl-results-list")))
            self._apply_filters(driver)

            page_number = 1
            while True:
                logger.info(f"--- 正在爬取列表第 {page_number} 页 ---")
                items = WebDriverWait(driver, 15).until(EC.presence_of_all_elements_located((By.XPATH, "//div[contains(@class, 'List-results-items')]")))
                if not items: break

                for item in items:
                    data = {"标题": "", "会议/期刊": "", "文档链接(IEEE)": "", "PDF链接": "", "年份": ""}
                    try:
                        title_element = item.find_element(By.CSS_SELECTOR, "h3 a")
                        data["标题"] = title_element.text
                        data["文档链接(IEEE)"] = title_element.get_attribute('href')
                        data["会议/期刊"] = item.find_element(By.CSS_SELECTOR, ".description a").text
                        if self.config.get("scrape_pdf_url", True):
                            pdf_link_element = item.find_element(By.CSS_SELECTOR, 'a[aria-label="PDF"]')
                            data["PDF链接"] = pdf_link_element.get_attribute('href')
                        if self.config.get("scrape_year", True):
                            year_text = item.find_element(By.XPATH, ".//span[starts-with(text(), 'Year: ')]").text
                            data["年份"] = year_text.split(': ')[1] if ': ' in year_text else year_text
                        results.append(data)
                    except NoSuchElementException as e:
                        logger.warning(f"解析某个论文条目时缺少元素: {e.msg}")
                        continue
                try:
                    next_button = WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".next-btn button")))
                    driver.execute_script("arguments[0].click();", next_button)
                    page_number += 1; time.sleep(2)
                except TimeoutException:
                    logger.info("已到达最后一页，列表爬取结束。"); break
        except Exception as e:
            logger.error(f"爬取论文列表时发生未知错误: {e}", exc_info=True)
        finally:
            if driver:
                driver.quit(); logger.debug("列表页 WebDriver 已关闭。")
        return pd.DataFrame(results)

    # --- Part 2: 详情页分块并发爬取 (重构后) ---
    def _extract_metadata_from_script(self, page_source: str) -> dict | None:
        match = re.search(r'xplGlobal\.document\.metadata\s*=\s*({.*?});', page_source, re.DOTALL)
        if match:
            try: return json.loads(match.group(1))
            except json.JSONDecodeError as e: logger.warning(f"解析元数据JSON时失败: {e}")
        return None

    def _get_single_detail(self, driver: webdriver.Chrome, doc_link: str) -> Dict[str, str]:
        """在已有的浏览器中获取单个页面的详情。"""
        if not doc_link or not isinstance(doc_link, str) or not doc_link.startswith('http'):
            return {'摘要': '链接无效', 'DOI链接': '链接无效', '关键字': '链接无效'}

        target_url = doc_link.strip() + "/keywords#keywords"
        try:
            driver.get(target_url)
            WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.CSS_SELECTOR, "div.abstract-text")))

            metadata = self._extract_metadata_from_script(driver.page_source)
            if metadata:
                abstract = metadata.get('abstract', '未找到摘要')
                doi = metadata.get('doi')
                doi_link = f"https://doi.org/{doi}" if doi else '未找到DOI'
                kw_parts = [f"{g['type']}: {', '.join(g['kwd'])}" for g in metadata.get('keywords', []) if g.get('type') and g.get('kwd')]
                keywords_str = '; '.join(kw_parts) or "未找到关键字"
                return {'摘要': abstract, 'DOI链接': doi_link, '关键字': keywords_str}
            else:
                return {'摘要': '未提取到元数据', 'DOI链接': '未提取到元数据', '关键字': '未提取到元数据'}
        except Exception:
            return {'摘要': '处理时发生错误', 'DOI链接': '处理时发生错误', '关键字': '处理时发生错误'}

    def _process_url_chunk(self, chunk: List[Tuple[int, str]]) -> List[Tuple[int, Dict]]:
        """一个线程的工作单元：初始化一个浏览器，处理一个URL块，然后关闭浏览器。"""
        driver = None
        results_for_chunk = []
        try:
            driver = self._init_driver(is_detail_fetcher=True)
            for index, url in chunk:
                details = self._get_single_detail(driver, url)
                results_for_chunk.append((index, details))
        except Exception as e:
            logger.error(f"处理URL块时发生线程级错误: {e}", exc_info=True)
        finally:
            if driver:
                driver.quit()
        return results_for_chunk

    def _fetch_details_concurrently(self, df: pd.DataFrame) -> pd.DataFrame:
        urls_with_indices = list(enumerate(df['文档链接(IEEE)'].tolist()))
        total_items = len(urls_with_indices)
        if total_items == 0:
            return df

        results = [None] * total_items

        # --- 新增：动态线程数计算逻辑 ---
        # 1. 根据规则计算理论线程数：每50个条目一个线程，向上取整。
        # (total_items + 49) // 50 是一个高效的整数向上取整技巧
        calculated_workers = (total_items + 49) // 50

        # 2. 确定实际使用的线程数：取计算值和最大限制值中的较小者，且至少为1。
        actual_workers = max(1, min(calculated_workers, self.max_workers))

        logger.info(f"详情爬取：共 {total_items} 条。计划分配 {calculated_workers} 个线程 (每50条/1个)。最大限制 {self.max_workers} 个。实际使用 {actual_workers} 个线程。")
        # --- 逻辑结束 ---

        chunks = np.array_split(urls_with_indices, actual_workers)
        chunks = [chunk.tolist() for chunk in chunks if chunk.size > 0]

        with ThreadPoolExecutor(max_workers=actual_workers) as executor:
            future_to_chunk = {executor.submit(self._process_url_chunk, chunk): chunk for chunk in chunks}
            with tqdm(total=total_items, desc="获取IEEE论文详情") as progress:
                for future in as_completed(future_to_chunk):
                    chunk_results = future.result()
                    if not chunk_results: continue
                    for item in chunk_results:
                        try:
                            original_index, result_data = item
                            idx = int(original_index)
                            results[idx] = result_data
                        except (ValueError, TypeError):
                            continue
                    progress.update(len(chunk_results))

        details_df = pd.DataFrame([res for res in results if res is not None])
        # 修复当details_df为空时concat可能产生的问题
        if details_df.empty:
            return df
        return pd.concat([df.reset_index(drop=True), details_df.reset_index(drop=True)], axis=1)

    # --- 主执行方法 ---
    def execute(self) -> pd.DataFrame:
        logger.info(f"\n{'='*20}\n--- 启动 {self.source_name} 爬虫 ---\n{'='*20}")

        search_url = self._build_search_url()
        logger.info("第一阶段：从 URL 获取论文列表。")
        list_df = self._fetch_paper_list(search_url)

        if list_df.empty:
            logger.warning("未能获取任何论文列表，爬虫终止。")
            return pd.DataFrame()
        logger.info(f"第一阶段完成，找到 {len(list_df)} 篇论文。")

        if self.config.get("scrape_detail_info", True):
            logger.info("第二阶段：并发获取每篇论文的详细信息。")
            full_df = self._fetch_details_concurrently(list_df)
        else:
            logger.info("配置要求跳过详细信息爬取，任务提前完成。")
            full_df = list_df

        logger.info(f"--- {self.source_name} 爬虫完成，共抓取 {len(full_df)} 条原始数据。 ---")
        return full_df
