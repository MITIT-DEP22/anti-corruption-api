# Anti-Corruption API (A.R.T.E.M.I.D.A)
_Anti-corruption Real-Time Efficiency Monitoring Intelligence Data Assistant_

This project is an Anti-Corruption API (A.R.T.E.M.I.D.A) built with FastAPI. It aims to provide tools and services related to anti-corruption efforts, leveraging Large Language Models (LLMs), graph databases, and vector databases.

## Features

*   **LLM-powered Chat:** Conversational AI for inquiries related to anti-corruption.

[//]: # (*   **Document Generation:** Automated generation of documents such as conflict of interest reports and corruption reports.)

*   **Risk Analysis:** Tools for analyzing and extracting information related to corruption risks.
*   **NAZK Integration:** Integration with data from the National Agency on Corruption Prevention (NAZK).
*   **Training Simulation:** Interactive simulations for training purposes.
*   **Graph Database (Neo4j):** Stores and manages complex relationships between entities.
*   **Vector Database (ChromaDB):** Used for Retrieval-Augmented Generation (RAG) to enhance LLM responses with relevant context.

## Setup

### Prerequisites

Before you begin, ensure you have the following installed:

*   **Python 3.9+**
*   **Docker:** Essential for running Neo4j and PostgreSQL.
*   **pip:** Python package installer.

### Installation

1.  **Clone the repository:**

    ```bash
    git clone https://github.com/MITIT-DEP22/anti-corruption-api.git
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
    Open the newly created `.env` file and adjust the values as needed. Pay special attention to `OLLAMA_API_URL` to point to your external Ollama instance, and database credentials.

### Running the Application

#### 1. Start Dependent Services (PostgreSQL, Neo4j)

The project relies on PostgreSQL for the primary database and Neo4j for the graph database. These can be easily started using Docker Compose.

```bash
docker compose up -d
```

### Database Initialization

Before the first run, you need to apply the database migrations to create all the necessary tables.

```bash
alembic upgrade head
```

#### 2. Run the FastAPI Application

Once your dependent services are running and the database is initialized, start the FastAPI application using Uvicorn:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be accessible at `http://localhost:8000`. You can view the interactive API documentation (Swagger UI) at `http://localhost:8000/docs`.



## Scripts

The `scripts/` directory contains various utility scripts for data parsing, database management, and more. Ensure your Python virtual environment is activated (`source .venv/bin/activate`) before running them.

*   **`chroma_check.py`**: Checks the status and content of the ChromaDB vector store.
    ```bash
    python scripts/chroma_check.py
    ```

*   **`chroma_fill.py`**: Populates the ChromaDB vector store with data (e.g., processed documents).
    ```bash
    python scripts/chroma_fill.py
    ```

*   **`laws_parser.py`**: Parses legal documents or laws and extracts relevant information.
    ```bash
    python scripts/laws_parser.py
    ```

*   **`risk_parser.py`**: Parses risk-related documents or data.
    ```bash
    python scripts/risk_parser.py
    ```

*   **`semantic_chunker.py`**: Processes text into semantically meaningful chunks, often used before embedding.
    ```bash
    python scripts/semantic_chunker.py
    ```

*   **`txt_cleaner.py`**: Cleans and preprocesses text files.
    ```bash
    python scripts/txt_cleaner.py
    ```

Note: Some scripts might require specific arguments or environment variables to be set. Refer to the script's internal documentation or source code for detailed usage.
