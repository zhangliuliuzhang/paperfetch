# /processing/post_processor.py

import pandas as pd
import numpy as np
import logging
logger = logging.getLogger(__name__)

def standardize_and_filter(df: pd.DataFrame, source_name: str, config: dict, standard_columns: list) -> pd.DataFrame:
    """
    对单个来源的DataFrame进行标准化、筛选和日志记录。
    主要流程:
    1. 重命名列以匹配标准格式。
    2. 识别主会论文。
    3. **筛选**只保留主会论文。
    4. 对筛选后的论文分配会议简称。
    5. 填充缺失列并统一列顺序。
    """
    if df.empty:
        logger.warning(f"来自 '{source_name}' 的原始数据为空，跳过处理。")
        return pd.DataFrame(columns=standard_columns)

    logger.info(f"--- 开始为 '{source_name}' 进行后处理 ---")
    logger.info(f"输入: {len(df)} 条记录")
    logger.debug(f"原始列: {list(df.columns)}")
    logger.debug(f"输入数据前5行:\n{df.head().to_string()}")

    # --- 1. 列名映射 (Column Renaming) ---
    logger.debug("步骤 1: 正在进行列名映射...")
    column_mapping = config.get('column_mapping', {})
    df = df.rename(columns=column_mapping)
    df['source_database'] = source_name
    logger.info("步骤 1: 列名映射完成。")
    logger.debug(f"标准化后列: {list(df.columns)}")


    # --- 2. 主会识别 (Main Conference Identification) ---
    logger.debug("步骤 2: 正在识别主会论文...")
    if 'conference_full_name' in df.columns:
        identifiers = config.get('main_conference_identifiers', [])
        if not identifiers:
            logger.warning("配置文件中未提供 'main_conference_identifiers'，无法识别主会。")
            df['is_main_conference'] = False
        else:
            pattern = '|'.join(map(str, identifiers))
            logger.debug(f"使用正则表达式进行主会匹配: '{pattern}'")
            # is_main_conference_candidate 是一个布尔 Series，标记了可能是主会的论文
            is_main_conference_candidate = df['conference_full_name'].str.contains(pattern, case=False, na=False)
            initial_match_count = is_main_conference_candidate.sum()
            logger.debug(f"初步匹配到 {initial_match_count} 条可能的主会论文。")

            # --- 2b. 排除包含 "Workshop" 的论文 (核心修改) ---
            # 我们检查会议全称（conference_full_name）和论文标题（title）
            # `~` 符号表示逻辑“非”（NOT）
            is_not_workshop = ~df['conference_full_name'].str.contains('Workshop', case=False, na=False)

            # 也可以同时检查标题，以增加健壮性
            if 'title' in df.columns:
                is_not_workshop = is_not_workshop & (~df['title'].str.contains('Workshop', case=False, na=False))

            workshop_excluded_count = (is_main_conference_candidate & (~is_not_workshop)).sum()
            if workshop_excluded_count > 0:
                logger.info(f"检测到并排除了 {workshop_excluded_count} 条研讨会（Workshop）论文。")

            # 最终的判断：必须是初步匹配的候选者，并且不能是Workshop
            df['is_main_conference'] = is_main_conference_candidate & is_not_workshop

        main_conf_count = df['is_main_conference'].sum()
        logger.info(f"步骤 2: 基于标识符识别出 {main_conf_count} 条主会论文。")
    else:
        df['is_main_conference'] = False
        logger.warning("步骤 2: 未找到 'conference_full_name' 列，无法进行主会识别。")


    # --- 3. 筛选主会论文 (Filter for Main Conference) ---
    logger.debug("步骤 3: 正在筛选主会论文...")
    records_before_filter = len(df)
    df = df[df['is_main_conference']].copy() # 使用 .copy() 避免 SettingWithCopyWarning
    records_after_filter = len(df)
    logger.info(f"步骤 3: 筛选完成。记录数从 {records_before_filter} 条减少到 {records_after_filter} 条。")

    if df.empty:
        logger.warning(f"在 '{source_name}' 的数据中未找到符合条件的主会论文，处理提前结束。")
        return pd.DataFrame(columns=standard_columns)


    # --- 4. 分配会议简称 (Assign Conference Short Name) ---
    logger.debug("步骤 4: 正在为筛选后的论文分配会议简称...")
    if 'conference_full_name' in df.columns:
        # 这个映射逻辑可以从config中读取，使其更灵活
        short_name_mapping = {
            'S&P': ['Security and Privacy'],
            'CCS': ['Computer and Communications Security'],
            'USENIX Security': ['USENIX Security']
        }

        conditions = [
            df['conference_full_name'].str.contains('|'.join(keywords), case=False, na=False)
            for _, keywords in short_name_mapping.items()
        ]
        choices = list(short_name_mapping.keys())

        df['conference_short_name'] = np.select(conditions, choices, default='Workshop/Other')
        logger.info("步骤 4: 会议简称分配完成。")
        logger.debug(f"会议简称分配结果统计:\n{df['conference_short_name'].value_counts().to_string()}")
    else:
        df['conference_short_name'] = 'N/A'
        logger.warning("步骤 4: 缺少 'conference_full_name' 列，无法分配会议简称。")


    # --- 5. 统一格式 (Final Formatting) ---
    logger.debug("步骤 5: 正在统一最终格式...")
    missing_cols = [col for col in standard_columns if col not in df.columns]

    if missing_cols:
        logger.debug(f"添加缺失的标准列: {missing_cols}")
        for col in missing_cols:
            df[col] = None

    # 只保留标准列并按标准顺序排列
    df = df[standard_columns]
    logger.info("步骤 5: 格式统一完成。")

    logger.info(f"--- 后处理完成，返回 {len(df)} 条记录。---\n")
    logger.debug(f"最终输出数据前5行:\n{df.head().to_string()}")

    return df
