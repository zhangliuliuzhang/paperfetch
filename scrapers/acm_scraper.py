import time
import pandas as pd
import re
import logging
from urllib.parse import quote
from typing import List, Dict

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

from .base_scraper import BaseScraper

# 初始化模块级 logger
logger = logging.getLogger(__name__)

class AcmScraper(BaseScraper):
    """
    封装了从 ACM Digital Library 爬取论文逻辑的爬虫。
    """
    def __init__(self, config: dict):
        super().__init__(config)
        self.debug_mode = self.config.get('debug_mode', False)

    @property
    def source_name(self) -> str:
        return 'ACM'

    def _init_driver(self) -> webdriver.Chrome:
        logger.info("正在初始化 WebDriver (强制有头模式)...")
        options = webdriver.ChromeOptions()
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        options.add_argument(f'user-agent={user_agent}')
        options.add_argument("--disable-blink-features=AutomationControlled")
        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            logger.debug("WebDriver 初始化成功。")
            return driver
        except Exception as e:
            logger.error(f"初始化 WebDriver 时发生严重错误: {e}", exc_info=True)
            raise

    def _scrape_acm_articles(self, start_url: str) -> List[Dict[str, str]]:
        driver = self._init_driver()
        driver.get(start_url)
        logger.warning("\n" + "="*60 +
                       "\n浏览器已打开。如果出现人机验证（如勾选框），请手动完成。" +
                       "\n脚本将等待最多 60 秒，直到您完成验证或论文列表加载完成。" +
                       "\n" + "="*60)

        try:
            wait = WebDriverWait(driver, 60)
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "li.issue-item-container")))
            logger.info("验证完成或无需验证，已成功加载页面内容，爬虫开始工作...")
        except TimeoutException as e:
            logger.error("错误：在60秒内未能加载论文列表。可能是人机验证失败或页面结构变化。", exc_info=True)
            driver.quit()
            return []

        all_articles_data = []
        page_num = 1

        while True:
            logger.info(f"\n--- 正在爬取第 {page_num} 页 ---")
            try:
                page_wait = WebDriverWait(driver, 10)
                page_wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "li.issue-item-container")))
                time.sleep(2)
            except TimeoutException:
                logger.warning("等待页面内容超时，可能已经是最后一页或出现问题。")
                break

            articles_locator_css = "ul.search-result__xsl-body > li.issue-item-container"
            num_articles = len(driver.find_elements(By.CSS_SELECTOR, articles_locator_css))
            if num_articles == 0:
                logger.info("当前页面未找到文章列表，爬取结束。")
                break

            logger.info(f"本页共发现 {num_articles} 篇文章。")
            articles_locator_xpath = "//ul[contains(@class, 'search-result__xsl-body')]/li[contains(@class, 'issue-item-container')]"

            for i in range(num_articles):
                data = {
                    "标题": "未知标题", "会议/期刊": "", "DOI链接": "",
                    "PDF链接": "", "摘要": "", "年份": ""
                }

                # --- 核心修改：将 'try' 块的范围缩小，并刷新元素 ---
                article_xpath = f"({articles_locator_xpath})[{i+1}]"
                try:
                    article = driver.find_element(By.XPATH, article_xpath)
                    title_element = article.find_element(By.CSS_SELECTOR, "h3.issue-item__title a")
                    data["标题"] = title_element.text.strip()

                    data["会议/期刊"] = article.find_element(By.CSS_SELECTOR, "span.epub-section__title").text.strip()
                    data["DOI链接"] = article.find_element(By.CSS_SELECTOR, "a.issue-item__doi").get_attribute('href')

                    if self.config.get("scrape_pdf_url", True):
                        try:
                            pdf_link_element = article.find_element(By.CSS_SELECTOR, 'a.red.btn[data-title="PDF"]')
                            data["PDF链接"] = pdf_link_element.get_attribute('href')
                        except NoSuchElementException:
                            pass # 忽略找不到PDF链接的情况

                    if self.config.get("scrape_year", True) and data["会议/期刊"]:
                        match = re.search(r"(\d{4})|(?<=\')(\d{2})", data["会议/期刊"])
                        if match:
                            four_digit, two_digit = match.groups()
                            if four_digit: data["年份"] = four_digit
                            elif two_digit: data["年份"] = "20" + two_digit

                    if self.config.get("scrape_abstract", True):
                        try:
                            # 方法1：点击并等待摘要
                            current_article = driver.find_element(By.XPATH, article_xpath)
                            highlight_button = current_article.find_element(By.CSS_SELECTOR, 'a.accordion__control[title="Show Highlights"]')
                            driver.execute_script("arguments[0].click();", highlight_button)

                            # 点击后，重新定位文章元素，获取“新鲜”的引用
                            fresh_article = driver.find_element(By.XPATH, article_xpath)

                            # 在“新鲜”的引用内部等待摘要出现
                            abstract_wait = WebDriverWait(fresh_article, 5)
                            abstract_paragraph = abstract_wait.until(
                                EC.visibility_of_element_located((By.CSS_SELECTOR, "div.abstract-text p"))
                            )
                            data["摘要"] = abstract_paragraph.text.strip()
                            logger.debug(f"方法1: 成功从 'Highlights' 获取摘要。")

                        except Exception:
                            logger.debug(f"方法1: 获取摘要时发生错误，尝试使用备用方法。")
                            # 方法2 (备用)
                            try:
                                abstract_div = driver.find_element(By.XPATH, article_xpath).find_element(By.CSS_SELECTOR, "div.issue-item__abstract")
                                if abstract_div.text.strip():
                                    data["摘要"] = abstract_div.text.strip()
                                    logger.debug(f"方法2 (备用): 获取到截断的摘要。")
                            except NoSuchElementException:
                                logger.debug(f"文章 '{data['标题']}' 未找到任何形式的摘要。")

                    all_articles_data.append(data)
                    logger.debug(f"已抓取 (索引 {i}): {data['标题']}")

                except Exception as e:
                    logger.warning(f"解析第 {i+1} 篇文章时发生严重错误，已跳过。错误: {e}")

            # --- 翻页逻辑 ---
            try:
                next_page_button = page_wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a.pagination__btn--next")))
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(1)
                stale_element = driver.find_element(By.CSS_SELECTOR, "ul.search-result__xsl-body")
                next_page_button.click()
                page_wait.until(EC.staleness_of(stale_element))
                page_num += 1
            except (NoSuchElementException, TimeoutException):
                logger.info("--- 未找到'下一页'按钮，爬取结束。 ---")
                break

        driver.quit()
        logger.debug("WebDriver 已关闭。")
        return all_articles_data

    def execute(self) -> pd.DataFrame:
        # 此方法保持不变
        logger.info(f"\n{'='*20}\n--- 启动 {self.source_name} 爬虫 ---\n{'='*20}")
        try:
            query = quote(self.config['search_query'])
            start_url = self.config['start_url_template'].format(query=query)
        except KeyError as e:
            logger.error(f"配置文件中缺少必需的键: {e}。请检查 'search_query' 和 'start_url_template' 是否存在。")
            return pd.DataFrame()

        start_year = self.config.get('start_year')
        end_year = self.config.get('end_year')
        if start_year:
            start_url += f"&AfterYear={start_year}"
        if end_year:
            start_url += f"&BeforeYear={end_year}"
        logger.info(f"最终目标URL: {start_url}")

        scraped_data = self._scrape_acm_articles(start_url)

        if not scraped_data:
            logger.warning(f"{self.source_name} 爬虫未抓取到任何数据。")
            return pd.DataFrame()

        df = pd.DataFrame(scraped_data)
        logger.info(f"--- {self.source_name} 爬虫完成，共抓取 {len(df)} 条原始数据。 ---")
        return df
