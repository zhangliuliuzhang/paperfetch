import logging
import sys

def setup_global_logger(level_str: str = "INFO"):
    """
    配置根日志记录器 (Root Logger)。
    一旦配置，项目中所有通过 logging.getLogger(__name__) 获取的 logger 都会继承此配置。

    Args:
        level_str (str): 日志级别字符串，如 "INFO", "DEBUG"。
    """
    # 将字符串级别转换为 logging 模块的常量
    log_level = getattr(logging, level_str.upper(), logging.INFO)

    # 获取根 logger
    root_logger = logging.getLogger()

    # 清除之前可能存在的任何处理器，防止重复输出
    if root_logger.hasHandlers():
        root_logger.handlers.clear()

    # 设置根 logger 的级别。这是总开关，低于此级别的日志消息会被直接忽略。
    root_logger.setLevel(log_level)

    # 创建一个格式化器
    formatter = logging.Formatter(
        '[%(asctime)s] [%(levelname)-8s] [%(name)-20s] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # 创建一个处理器，用于将日志输出到控制台
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # 为根 logger 添加处理器
    root_logger.addHandler(console_handler)

    logging.info(f"全局日志级别已设置为: {level_str.upper()}")
    if log_level == logging.DEBUG:
        logging.debug("调试模式已激活，将输出详细日志。")

