from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.config import settings
from src.rag.document_loader import load_documents
from src.rag.evaluation import evaluate_retrieval
from src.rag.legacy_retriever import naive_retrieve
from src.rag.retriever import vector_retrieve


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate text and multimodal RAG retrieval.")
    parser.add_argument("--dataset", default="tests/rag_eval_questions.json")
    parser.add_argument("--mode", choices=["legacy", "vector", "both"], default="both")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--min-score", type=float)
    parser.add_argument("--output")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    rows = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    outputs = {}

    if args.mode in {"legacy", "both"}:
        documents = load_documents(settings.docs_dir)
        outputs["legacy_tfidf"] = evaluate_retrieval(
            rows,
            lambda question, top_k: naive_retrieve(documents, question, top_k=top_k),
            top_k=args.top_k,
            min_score=args.min_score,
        )

    if args.mode in {"vector", "both"}:
        outputs["embedding_faiss"] = evaluate_retrieval(
            rows,
            vector_retrieve,
            top_k=args.top_k,
            min_score=args.min_score,
        )

    rendered = json.dumps(outputs, ensure_ascii=False, indent=2)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
