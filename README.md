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

# Copy alembic config and versions
COPY alembic.ini .
COPY alembic/ ./alembic/

# Copy the requirements file into the container
COPY requirements.txt .

# Install any needed packages specified in requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code into the container
COPY ./app ./app

# Expose the port the app runs on
EXPOSE 8000

# Apply migrations
RUN alembic upgrade head

# Run the application using uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Extend your `docker-compose.yml`:**

Update your `docker-compose.yml` to include your FastAPI application as a service, referencing your `.env` file for environment variables:

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15
    container_name: artemida_postgres_db
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    restart: always

  neo4j:
    image: neo4j:5
    container_name: artemida_neo4j_db
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - ./neo4j/data:/data
    environment:
      NEO4J_AUTH: neo4j/${NEO4J_PASSWORD}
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
      # Point to other services in the docker network
      - NEO4J_URI=bolt://neo4j:7687
      - POSTGRES_HOST=postgres
      # Adjust paths inside the container if needed
      - CHROMA_DB_PATH=/app/chroma_db
    volumes:
      - ./chroma_db:/app/chroma_db # Persist ChromaDB data
      - ./cache:/app/cache         # Persist cache data
    depends_on:
      - postgres
      - neo4j
    restart: always

volumes:
  postgres_data:
```

To deploy with the extended `docker-compose.yml`:

```bash
docker compose up -d --build
```

This will build your FastAPI application image, and start all services (PostgreSQL, Neo4j, and your FastAPI API) in detached mode.
