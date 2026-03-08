import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.environ.get("MONGODB_URI", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

DB_NAME = "rmbr"
COLLECTION_TASK_NODES = "task_nodes"
VECTOR_INDEX_NAME = "task_vector_index"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
