# RepoChat — Ask your codebase anything

A Django web app that lets you index any public GitHub repository and chat with your code.

## Setup

### 1. Clone / download the project

### 2. Create a virtual environment
```
python -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies
```
pip install -r requirements.txt
```

### Edit `.env`:
```
SECRET_KEY=some-random-secret-key-here
DEBUG=True
GROQ_API_KEY=your-groq-api-key-here
```

### 5. Run migrations
```
python manage.py migrate
```

### 6. Start the server
```
python manage.py runserver
```

### 7. Open in browser
Go to http://127.0.0.1:8000

---

## How it works

1. Register/login with email and password
2. On the dashboard, paste a public GitHub URL
3. The app clones the repo, reads all code files, splits them into chunks, generates embeddings, and stores them in ChromaDB
4. Once indexing is done, you land on the chat page
5. Ask anything — the app finds the most relevant code chunks and sends them to Groq to generate an answer