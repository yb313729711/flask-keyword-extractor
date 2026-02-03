# -*- coding: utf-8 -*-
"""
关键词提取器
封装AI关键词提取功能，供ETL批量处理使用
"""

from zhipuai import ZhipuAI
import json
import os
from pathlib import Path


class KeywordExtractor:
    """关键词提取器 - 使用智谱AI提取关键词"""

    def __init__(self, api_keys_file: str = None):
        """
        初始化提取器

        Args:
            api_keys_file: API密钥文件路径
        """
        if api_keys_file is None:
            # 默认路径
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent
            api_keys_file = project_root / 'glm_api_keys.txt'

        self.api_keys_file = str(api_keys_file)
        self.api_keys = self._load_api_keys()
        self.current_key_index = 0

    def _load_api_keys(self):
        """加载API密钥"""
        keys = []
        try:
            with open(self.api_keys_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        if '=' in line:
                            api_key = line.split('=', 1)[1].strip()
                            keys.append(api_key)
                        else:
                            keys.append(line)
            print(f"[KeywordExtractor] 已加载 {len(keys)} 个API KEY")
            return keys
        except Exception as e:
            print(f"[KeywordExtractor] 加载API KEY失败: {e}")
            return []

    def _get_next_api_key(self):
        """轮询获取下一个API KEY"""
        if not self.api_keys:
            raise Exception("没有可用的API KEY")

        key = self.api_keys[self.current_key_index]
        self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
        return key, self.current_key_index - 1

    def _get_extraction_prompt(self, content, data_type='owner'):
        """构建提取关键词的提示词"""
        if data_type == 'owner':
            rule_text = """
1. 按照"对象-属性-评价-正负面情绪"的四段式结构提炼关键词
2. 每个维度的描述不超过6个字
3. 一段评价内容可以拆分成多个关键词组
4. 对象包括:外观、内饰、空间、动力、操控、智能配置、舒适性、价格等
5. 正负面情绪包括:正面、负面、中性
6. "对象"维度禁止出现车型名称
"""
            example_input = "外观设计的挺漂亮的,而且车身的线条看起来还是挺帅的,轮毂造型也不错。"
            example_output = """
- 外观-整体设计-漂亮-正面
- 车身-线条-帅气-正面
- 轮毂-造型-好-正面
"""
        else:  # visitor
            rule_text = """
1. 按照"对象-属性-评价-正负面情绪"的四段式结构提炼关键词
2. 每个维度的描述不超过6个字
3. 一段评价内容可以拆分成多个关键词组
4. 对象包括:外观、内饰、空间、动力、操控、智能配置、舒适性、价格等
5. 正负面情绪包括:正面、负面、中性
6. "对象"维度禁止出现车型名称
7. 忽略与汽车无关的评论(如:"博主买了吗"、"不送吗"等)
8. 注意反讽和问句的正确理解
"""
            example_input = "这后排还嫌小,那就只能GL8。"
            example_output = """
- 后排-大小-充足-正面
"""

        prompt = f"""
请按照以下规则,从给定的{"车主评价" if data_type == "owner" else "游客评论"}内容中提取关键词:

**规则:**
{rule_text}

**示例:**
输入: {example_input}
输出: {example_output}

**评论内容:**
{content}

**输出格式要求:**
请以JSON数组格式输出,每个元素包含:
{{
  "对象": "...",
  "属性": "...",
  "评价": "...",
  "正负面情绪": "..."
}}

只输出JSON数组,不要其他说明文字。
"""
        return prompt

    def extract_keywords(self, text: str, data_type: str = 'owner', channel: str = 'autohome'):
        """
        提取关键词

        Args:
            text: 文本内容
            data_type: 数据类型 ('owner' | 'visitor')
            channel: 数据渠道 ('autohome' | 'dongchedi' | 'douyin')

        Returns:
            关键词列表
        """
        if not text or len(text.strip()) < 10:
            return []

        # 获取API KEY
        try:
            api_key, key_index = self._get_next_api_key()
        except Exception as e:
            raise Exception(f"获取API KEY失败: {e}")

        # 创建客户端
        client = ZhipuAI(api_key=api_key)

        # 构建提示词
        prompt = self._get_extraction_prompt(text, data_type)

        try:
            # 调用API
            response = client.chat.completions.create(
                model="glm-4-flash",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=2000
            )

            result = response.choices[0].message.content.strip()

            # 解析JSON
            try:
                # 移除可能的markdown代码块标记
                if result.startswith('```json'):
                    result = result.replace('```json', '').replace('```', '').strip()
                elif result.startswith('```'):
                    result = result.replace('```', '').strip()

                keywords = json.loads(result)

                # 验证和清理数据
                if isinstance(keywords, list):
                    validated_keywords = []
                    for kw in keywords:
                        if isinstance(kw, dict) and all(k in kw for k in ['对象', '属性', '评价', '正负面情绪']):
                            validated_kw = {
                                'object': kw['对象'][:6],
                                'attribute': kw['属性'][:6],
                                'evaluation': kw['评价'][:6],
                                'sentiment': kw['正负面情绪'][:6]
                            }
                            validated_keywords.append(validated_kw)

                    return validated_keywords
                else:
                    return []

            except json.JSONDecodeError as e:
                raise Exception(f'JSON解析失败: {str(e)}')

        except Exception as e:
            raise Exception(f'API调用失败: {str(e)}')


# 测试代码
if __name__ == '__main__':
    print("=== 关键词提取器测试 ===\n")

    extractor = KeywordExtractor()

    # 测试车主评价
    test_owner_text = """
    这辆车外观设计的挺漂亮的,而且车身的线条看起来还是挺帅的,轮毂造型也不错。
    空间很大,后备箱能装很多东西。内饰做工一般,塑料感比较强。
    """

    print("测试文本:")
    print(test_owner_text)
    print("\n提取结果:")

    try:
        keywords = extractor.extract_keywords(test_owner_text, data_type='owner')
        print(f"成功提取 {len(keywords)} 个关键词:")
        for kw in keywords:
            print(f"  - {kw['object']} - {kw['attribute']} - {kw['evaluation']} - {kw['sentiment']}")
    except Exception as e:
        print(f"提取失败: {e}")

    print("\n=== 测试完成 ===")
