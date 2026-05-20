from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List
import sys
from io import StringIO
import traceback
import requests
import json
import os

app = FastAPI()

# -----------------------------
# CORS
# -----------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Request Model
# -----------------------------
class CodeRequest(BaseModel):
    code: str


# -----------------------------
# Execute Python Code
# -----------------------------
def execute_python_code(code: str) -> dict:

    old_stdout = sys.stdout
    old_stderr = sys.stderr

    sys.stdout = StringIO()
    sys.stderr = StringIO()

    try:

        exec_globals = {
            "__builtins__": __builtins__
        }

        exec(code, exec_globals, exec_globals)

        output = sys.stdout.getvalue()
        error_output = sys.stderr.getvalue()

        return {
            "success": True,
            "output": output + error_output
        }

    except Exception:

        return {
            "success": False,
            "output": traceback.format_exc()
        }

    finally:

        sys.stdout = old_stdout
        sys.stderr = old_stderr


# -----------------------------
# AI Error Analysis
# -----------------------------
def analyze_error_with_ai(code: str, tb: str) -> List[int]:

    token = os.environ.get("AIPIPE_TOKEN")

    if not token:
        print("AIPIPE_TOKEN not found")
        return []

    prompt = f"""
Analyze this Python code and traceback.

Identify the exact line number(s) in the USER CODE where the error occurred.

Return ONLY valid JSON in this exact format:

{{
  "error_lines": [1, 2]
}}

CODE:
{code}

TRACEBACK:
{tb}
"""

    try:

        response = requests.post(
    "https://aipipe.org/openrouter/v1/chat/completions",
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    },
    json={
        "model": "google/gemini-2.0-flash-lite-001",
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0
    },
    timeout=20
)

        data = response.json()

        print("\nAI PIPE RESPONSE:")
        print(data)

        # Safe check
        if "choices" not in data:
            return []

        content = data["choices"][0]["message"]["content"]

        print("\nMODEL OUTPUT:")
        print(content)

        content = content.strip()

        if content.startswith("```"):
            content = content.replace("```json", "")
            content = content.replace("```", "")
            content = content.strip()

        parsed = json.loads(content)

        return parsed.get("error_lines", [])

    except Exception as e:

        print("\nAI ANALYSIS ERROR:")
        print(str(e))

        return []


# -----------------------------
# API Endpoint
# -----------------------------
@app.post("/code-interpreter")
def code_interpreter(req: CodeRequest):

    result = execute_python_code(req.code)

    # Successful execution
    if result["success"]:

        return {
            "error": [],
            "result": result["output"]
        }

    # Error occurred -> AI analysis
    error_lines = analyze_error_with_ai(
        req.code,
        result["output"]
    )

    return {
        "error": error_lines,
        "result": result["output"]
    }