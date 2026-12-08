import json
from pathlib import Path

from book.chapter3.rag.document_parser.document_loader import DocumentLoader


def main():
    """批量加载和解析文档"""
    loader = DocumentLoader()
    files = loader.collect_files(str(Path(__file__).parent / "test_docs"))
    print(f"发现文档数量：{len(files)}")
    success_count = 0
    failure_count = 0

    for path in files:
        print("\n" + "=" * 60)
        print(f"正在解析：{path.name}")
        try:
            document = loader.parse_document(path)
            success_count += 1
            print(f"解析成功：{document.file_type}")
            print(f"正文长度：{len(document.content)}")
            print(f"来源：{document.source}")
            print("元数据：")
            print(json.dumps(document.metadata, ensure_ascii=False, indent=2, default=str,))
            print("\n正文预览：")
            print(document.content[:500])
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