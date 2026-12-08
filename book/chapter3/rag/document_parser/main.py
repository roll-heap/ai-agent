import copy

import json
from pathlib import Path

from book.chapter3.rag.document_parser.cleaner.text_cleaner import TextCleaner
from book.chapter3.rag.document_parser.document_loader import DocumentLoader


def main():
    """批量加载和解析文档"""
    loader = DocumentLoader()
    cleaner = TextCleaner()
    files = loader.collect_files(str(Path(__file__).parent / "test_docs"))
    print(f"发现文档数量：{len(files)}")
    success_count = 0
    failure_count = 0

    for path in files:
        print("\n" + "=" * 60)
        print(f"正在解析：{path.name}")
        try:
            parsed_document = loader.parse_document(path)
            print(f"解析成功：{parsed_document.file_type}")
            print(f"正文长度：{len(parsed_document.content)}")

            original_content = parsed_document.content
            original_metadata = copy.deepcopy(parsed_document.metadata)
            # 数据清洗
            clean_document = cleaner.clean(parsed_document)
            # 验证清洗没有修改原始对象
            assert parsed_document.content == original_content
            assert parsed_document.metadata == original_metadata
            print(f"清洗后正文长度：{len(clean_document.content)}")
            print(f"来源：{clean_document.source}")

            # 输出清洗后的元数据
            print("元数据：")
            print(json.dumps(clean_document.metadata, ensure_ascii=False, indent=2))

            # 输出清洗后的正文预览
            print("\n清洗后正文预览：")
            print(clean_document.content[:500])

            # 检查原始对象没有被修改
            assert parsed_document.content != "" or clean_document.content != ""

            success_count += 1
        except Exception as exc:
            failure_count += 1
            print(f"解析失败：{type(exc).__name__}: {exc}")
    print("\n" + "=" * 60)
    print("解析摘要")
    print("=" * 60)
    print(f"文档总数：{len(files)}")
    print(f"解析成功：{success_count}")
    print(f"解析失败：{failure_count}")


if __name__ == "__main__":
    main()