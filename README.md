# Anti-Corruption API (A.R.T.E.M.I.D.A)

This project is an Anti-Corruption API (A.R.T.E.M.I.D.A) built with FastAPI. It aims to provide tools and services related to anti-corruption efforts, leveraging Large Language Models (LLMs), graph databases, and vector databases.

## Features

*   **LLM-powered Chat:** Conversational AI for inquiries related to anti-corruption.
*   **Document Generation:** Automated generation of documents such as conflict of interest reports and corruption reports.
*   **Risk Analysis:** Tools for analyzing and extracting information related to corruption risks.
*   **NAZK Integration:** Integration with data from the National Agency on Corruption Prevention (NAZK).
*   **Training Simulation:** Interactive simulations for training purposes.
*   **Graph Database (Neo4j):** Stores and manages complex relationships between entities.
*   **Vector Database (ChromaDB):** Used for Retrieval-Augmented Generation (RAG) to enhance LLM responses with relevant context.

## Setup

### Prerequisites

Before you begin, ensure you have the following installed:

*   **Python 3.9+**
*   **Docker:** Essential for running Neo4j and Ollama (LLM service).
*   **pip:** Python package installer.

### Installation

1.  **Clone the repository:**

    ```bash
    git clone https://github.com/your_username/anti-corruption-api.git # Replace with your repo URL
    cd anti-corruption-api
    ```

2.  **Create and activate a Python virtual environment:**

    ```bash
    python -m venv .venv
    source .venv/bin/activate
    ```

3.  **Install Python dependencies:**

    ```bash
    pip install -r requirements.txt
    ```

### .env Configuration

The project uses environment variables for configuration. A `.env.example` file is provided as a template. You **must** create a `.env` file based on this example.

1.  **Create the `.env` file:**

    ```bash
    cp .env.example .env
    ```

2.  **Edit the `.env` file:**
    Open the newly created `.env` file and adjust the values as needed. Here are the key variables:

    ```ini
    APP_NAME="A.R.T.E.M.I.D.A"

    ENABLE_ENCRYPTION=False # Set to True to enable encryption

    # Ollama Configuration
    OLLAMA_API_URL="http://localhost:11434"
    OLLAMA_LLM_MODEL="gemma3:12b"

    # ChromaDB Configuration
    CHROMA_DB_PATH="./chroma_db"
    CHROMA_COLLECTION_NAME="documents"
    EMBEDDING_MODEL="all-MiniLM-L6-v2"
    N_RESULTS=3

    # Security Keys (CHANGE THESE IN PRODUCTION!)
    AES_ENCRYPTION_KEY="change_this_to_32_bytes_key_in_production"
    HASH_SECRET_KEY="default-secret"

    # Neo4j Configuration
    NEO4J_URI="bolt://localhost:7687"
    NEO4J_USER="neo4j"
    NEO4J_PASSWORD="password"

    TEMPLATES_DIR="app/templates"
    ```

    **Important:** For production environments, ensure `AES_ENCRYPTION_KEY` and `HASH_SECRET_KEY` are strong, randomly generated values.

### Running the Application

#### 1. Start Dependent Services (Ollama, Neo4j)

The project relies on Ollama for LLM functionalities and Neo4j for the graph database. These can be easily started using Docker Compose.

```bash
docker compose up -d neo4j ollama
```

*   **Note:** Ensure you have the `gemma3:12b` model pulled in Ollama. If it's not available, the application startup will issue a warning. You can pull it manually:
    ```bash
    docker exec -it ollama ollama pull gemma3:12b
    ```

#### 2. Run the FastAPI Application

Once your dependent services are running, start the FastAPI application using Uvicorn:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be accessible at `http://localhost:8000`. You can view the interactive API documentation (Swagger UI) at `http://localhost:8000/docs`.

## Deployment Example (Docker Compose)

For production deployment, it's highly recommended to containerize your FastAPI application along with its dependencies using Docker Compose. A `docker-compose.yml` file is provided, which you can extend to include your FastAPI service.

First, you'll need a `Dockerfile` for your FastAPI application (example below):

**`Dockerfile` (in your project root):**

```dockerfile
# Use an official Python runtime as a parent image
FROM python:3.10-slim-buster

# Set the working directory in the container
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy the requirements file into the container
COPY requirements.txt .

# Install any needed packages specified in requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code into the container
COPY . .

# Expose the port the app runs on
EXPOSE 8000

# Define environment variable
ENV PYTHONUNBUFFERED 1

# Run the application using uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Extend your `docker-compose.yml`:**

Update your `docker-compose.yml` to include your FastAPI application as a service, referencing your `.env` file for environment variables:

```yaml
version: '3.8'

services:
  neo4j:
    image: neo4j:latest
    hostname: neo4j
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - ./neo4j/data:/data
      - ./neo4j/logs:/logs
    environment:
      - NEO4J_AUTH=${NEO4J_USER}/${NEO4J_PASSWORD}
      - NEO4J_dbms_memory_heap_max__size=2G
      - NEO4J_dbms_memory_pagecache_size=1G
    restart: always

  ollama:
    image: ollama/ollama:latest
    hostname: ollama
    ports:
      - "11434:11434"
    volumes:
      - ./ollama/models:/root/.ollama
    command: ["ollama", "serve"]
    restart: always

  api:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    env_file:
      - ./.env
    environment:
      # Override specific variables if needed, or ensure they're loaded from .env
      - OLLAMA_API_URL=http://ollama:11434 # Point to ollama service in docker network
      - NEO4J_URI=bolt://neo4j:7687       # Point to neo4j service in docker network
      # Adjust paths inside the container for persistent data and templates
      - CHROMA_DB_PATH=/app/chroma_db
      - TEMPLATES_DIR=/app/app/templates
    volumes:
      - ./chroma_db:/app/chroma_db # Persist ChromaDB data
      - ./cache:/app/cache         # Persist cache data
    depends_on:
      - neo4j
      - ollama
    restart: always
```

To deploy with the extended `docker-compose.yml`:

```bash
docker compose up -d
```

This will build your FastAPI application image, and start all services (Neo4j, Ollama, and your FastAPI API) in detached mode.
