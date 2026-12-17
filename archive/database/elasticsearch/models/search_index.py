KNOWLEDGE_INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "knowledge_id": {"type": "keyword"},
            "content": {"type": "text"},
            "category": {"type": "keyword"},
            "status": {"type": "keyword"},
            "embedding": {
                "type": "dense_vector",
                "dims": 1536, # Assuming OpenAI embeddings, adjust as needed
                "index": True,
                "similarity": "cosine"
            }
        }
    }
}
