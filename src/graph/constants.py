ROUTE_LABELS = {
    "general",
    "doc_qa",
    "sql_analysis",
    "clarification_needed",
    "out_of_scope",
}

MAX_CONVERSATION_TURNS = 8
MAX_CONVERSATION_CONTENT = 800
MAX_CONVERSATION_CONTEXT = 4_000
MAX_TRACE_EVENTS = 64
MAX_TRACE_DETAIL_TEXT = 500

NODE_NORMALIZE = "normalize_input"
NODE_ROUTE = "route_question"
NODE_VALIDATE_ROUTE = "validate_route"
NODE_GENERAL = "answer_general"
NODE_DOC_BRIDGE = "legacy_doc_qa"
NODE_SQL_BRIDGE = "legacy_sql_analysis"
NODE_DOC_SUBGRAPH = "doc_qa_subgraph"
NODE_SQL_SUBGRAPH = "sql_analysis_subgraph"
NODE_CLARIFICATION = "request_clarification"
NODE_OUT_OF_SCOPE = "reject_out_of_scope"
NODE_QUALITY = "quality_gate"
NODE_FINALIZE = "finalize_result"
