# Anti-Corruption API (A.R.T.E.M.I.D.A)

_Anti-corruption Real-Time Efficiency Monitoring Intelligence Data Assistant_

This project is an Anti-Corruption API (A.R.T.E.M.I.D.A) built with FastAPI. It aims to provide tools and services related to anti-corruption efforts, leveraging Large Language Models (LLMs), graph databases, and vector databases to create a sophisticated analysis platform.

## Features

*   **LLM-powered Chat:** Conversational AI for inquiries related to anti-corruption.
*   **Risk Analysis:** Tools for analyzing and extracting information related to corruption risks.
*   **NAZK Integration:** Integration with data from the National Agency on Corruption Prevention (NAZK).
*   **Training Simulation:** Interactive simulations for training purposes.
*   **Graph Database (Neo4j):** Stores and manages complex relationships between entities.
*   **Vector Database (ChromaDB):** Used for Retrieval-Augmented Generation (RAG) to enhance LLM responses with relevant context.

## Technologies Used

*   **Backend:** Python, FastAPI
*   **Databases:**
    *   **PostgreSQL:** Primary relational database.
    *   **Neo4j:** Graph database for relationship analysis.
    *   **ChromaDB:** Vector database for semantic search.
*   **ORM:** SQLAlchemy with Alembic for database migrations.
*   **AI/ML:**
    *   **Ollama:** For running Large Language Models.
    *   **Sentence-Transformers:** For creating text embeddings.
*   **Containerization:** Docker, Docker Compose

## Project Structure

```
├── alembic/           # Database migrations
├── app/               # Main application source code
│   ├── api/           # API endpoint definitions (routers)
│   ├── core/          # Core application settings and configuration
│   ├── db/            # Database models and session management
│   ├── schemas/       # Pydantic schemas for data validation
│   └── services/      # Business logic and services
├── cache/             # Cached data and documents
├── scripts/           # Utility scripts for data processing and management
├── .env.example       # Example environment variables
├── docker-compose.yml # Docker Compose configuration
└── requirements.txt   # Python dependencies
```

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

## Running the Application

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

## API Endpoints

The API is structured with the following endpoints:

### `/chat`

*   `GET /`: Get a list of all chat sessions.
*   `POST /ask`: Ask a question to the LLM, with RAG support.
*   `GET /{chat_id}/history`: Get the message history for a specific chat.
*   `DELETE /{chat_id}/history`: Clear the message history for a specific chat.

### `/documents`

*   `POST /generate`: Generate a document (e.g., a report) based on a chat session.

### `/employees`

*   `POST /`: Create a new employee.
*   `GET /`: Get a list of employees.
*   `GET /{employee_id}`: Get a specific employee by ID.
*   `PUT /{employee_id}`: Update an employee's information.
*   `DELETE /{employee_id}`: Delete an employee.
*   `POST /{employee_id}/check-declaration`: Check for an employee's declaration on the NAZK website.
*   `POST /{employee_id}/link-declaration`: Link a specific declaration to an employee.

### `/nazk`

*   `GET /search`: Search for declarations on the NAZK website.
*   `POST /load`: Load and analyze a specific declaration from the NAZK website.

### `/risks`

*   `POST /analysis`: Analyze a declaration for corruption risks.
*   `GET /graph/full`: Get the full graph of entities from the Neo4j database.

### `/training`

*   `POST /interact`: Start or continue a training session.
*   `GET /{session_id}`: Get the message history for a training session.
*   `DELETE /{session_id}`: Delete a training session.

## Database Schema

The application uses a PostgreSQL database with the following tables:

*   **`employees`**: Stores information about employees.
    *   `id`: UUID, primary key
    *   `surname`: string
    *   `name`: string
    *   `patronymic`: string
    *   `position`: string
    *   `declaration_count`: integer
    *   `last_check_date`: datetime
    *   `selected_declaration_id`: string
    *   `selected_declaration_year`: integer
    *   `selected_declaration_link`: string
*   **`chats`**: Stores information about chat sessions.
    *   `id`: UUID, primary key
    *   `created_at`: datetime
*   **`chat_messages`**: Stores individual chat messages.
    *   `id`: UUID, primary key
    *   `chat_id`: UUID, foreign key to `chats.id`
    *   `role`: string ("user" or "assistant")
    *   `content`: string
    *   `created_at`: datetime

## Scripts

The `scripts/` directory contains various utility scripts for data parsing, database management, and more. Ensure your Python virtual environment is activated (`source .venv/bin/activate`) before running them.

*   **`laws_parser.py`**: Parses legal documents or laws and extracts relevant information.
*   **`risk_parser.py`**: Parses risk-related documents or data.
*   **`txt_cleaner.py`**: Cleans and preprocesses text files.
*   **`chroma_fill.py`**: Populates the ChromaDB vector store with data.
*   **`chroma_check.py`**: Checks the status and content of the ChromaDB vector store.

> [NOTE!]
> Some scripts might require specific arguments or environment variables to be set. Refer to the script's internal documentation or source code for detailed usage.