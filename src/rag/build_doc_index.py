from src.rag.doc_index import build_doc_index


if __name__ == "__main__":
    index = build_doc_index()
    print(f"Built doc index with {len(index['chunks'])} chunks")
