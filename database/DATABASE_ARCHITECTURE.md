# Database Architecture

This document outlines the database architecture for the AIHN system.

## Service Ownership

| Service | Database | Technology | Role |
|---|---|---|---|
| **Chatbot Service** | `chatbot_db` | MySQL | **Owner** - User accounts, Chat sessions, Messages, Holland tests |
| **Chatbot Service** | `chatbot_mongo_db` | MongoDB | **Owner** - Consultation history, User long-term memory |
| **Chatbot Service** | `knowledge_ingestion` | MongoDB | **Read-Only** - Retrieves knowledge items for RAG |
| **Chatbot Service** | `knowledge_search_index` | Elasticsearch | **Read-Only** - Semantic search for RAG |
| **Knowledge Service** | `knowledge_ingestion` | MongoDB | **Owner** - Knowledge items (source of truth) |
| **Knowledge Service** | `knowledge_search_index` | Elasticsearch | **Owner** - Vector embeddings for search |

```mermaid
graph LR
    subgraph "Chatbot Service"
        CS[Chatbot App]
    end
    
    subgraph "Knowledge Service"
        KS[Ingestion App]
    end
    
    subgraph MySQL
        M1[(chatbot_db)]
    end
    
    subgraph MongoDB
        M2[(chatbot_mongo_db)]
        M3[(knowledge_ingestion)]
    end
    
    subgraph Elasticsearch
        E1[(knowledge_search_index)]
    end
    
    CS -->|Read/Write| M1
    CS -->|Read/Write| M2
    CS -.->|Read Only| M3
    CS -.->|Read Only| E1
    
    KS -->|Write| M3
    KS -->|Write| E1
```

## Entity Relationship Diagram

```mermaid
erDiagram
    User ||--|| UserProfile : "has"
    User ||--o{ ChatSession : "initiates"
    User ||--o{ HollandResult : "takes"
    ChatSession ||--o{ Message : "contains"
    HollandTest ||--o{ HollandResult : "produces"
    User ||--o{ ConsultationHistory : "logs"
    ChatSession ||--o{ ConsultationHistory : "logs"
    User ||--|| UserLongTermMemory : "has memory"
    KnowledgeItem ||--|| KnowledgeSearchIndex : "indexed in"

    User {
        char36 uuid PK
        string email UK
        string password_hash
        datetime created_at
    }
    UserProfile {
        char36 uuid PK
        char36 user_id FK
        string user_name
        int year_of_birth
    }
    ChatSession {
        char36 uuid PK
        string session_id UK
        char36 user_id FK
        datetime started_at
    }
    Message {
        char36 uuid PK
        char36 session_id FK
        enum sender_type
        text content
    }
    HollandTest {
        char36 uuid PK
        string test_id UK
        json questions
    }
    HollandResult {
        char36 uuid PK
        char36 user_id FK
        char36 test_id FK
        json riasec_scores
    }
    ConsultationHistory {
        ObjectId _id PK
        string user_id_ref
        string session_id_ref
        string user_query
        string ai_response
    }
    UserLongTermMemory {
        ObjectId _id PK
        string user_id_ref
        array frequent_topics
        json preferences
    }
    KnowledgeItem {
        ObjectId _id PK
        string title
        enum category
        string raw_content
        enum status
        array keywords
        json metadata
        datetime created_at
    }
    KnowledgeSearchIndex {
        keyword knowledge_id
        text content
        keyword category
        keyword status
        dense_vector embedding
    }
```
