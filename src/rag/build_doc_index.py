from src.rag.doc_index import build_doc_index


if __name__ == "__main__":
    index = build_doc_index()
    print(f"Built FAISS doc index with {len(index['chunks'])} chunks")
    print(f"FAISS index: {index['faiss_index_path']}")
    print(f"Chunk metadata: {index['chunks_path']}")
