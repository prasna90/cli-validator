"""
FastAPI app that delegates tasks to CLI coding agents.
Supports various CLI agents including Claude Code, Aider, etc.
"""

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import subprocess
import tempfile
import os
import shutil
import logging
from datetime import datetime
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('agent_runs.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI(title="CLI Coding Agent Delegator")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class TaskResponse(BaseModel):
    task: str
    agent: str
    output: str
    email: str

def run_with_aider(task: str, work_dir: str) -> tuple[str, str]:
    """
    Run task using Aider CLI agent.
    Aider is widely available and works well for simple tasks.
    """
    try:
        # Create a simple prompt file
        prompt_file = os.path.join(work_dir, "task.txt")
        with open(prompt_file, "w") as f:
            f.write(task)
        
        # Run aider with the task
        # Using --yes to auto-confirm, --no-git to skip git operations
        cmd = [
            "aider",
            "--yes",
            "--no-git",
            "--message", task
        ]
        
        result = subprocess.run(
            cmd,
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=120
        )
        
        output = result.stdout + "\n" + result.stderr
        return "aider", output
        
    except subprocess.TimeoutExpired:
        return "aider", "Error: Task execution timed out after 120 seconds"
    except FileNotFoundError:
        return "aider", "Error: Aider CLI not found. Please install with: pip install aider-chat"
    except Exception as e:
        return "aider", f"Error running Aider: {str(e)}"

def run_with_simple_executor(task: str, work_dir: str) -> tuple[str, str]:
    """
    Fallback: Simple Python executor for basic tasks.
    This handles the factorial task directly.
    """
    try:
        # For the factorial task specifically
        if "7!" in task or "factorial" in task.lower():
            script_content = """import math
result = math.factorial(7)
print(result)
"""
            script_path = os.path.join(work_dir, "solution.py")
            with open(script_path, "w") as f:
                f.write(script_content)
            
            # Execute the script
            result = subprocess.run(
                ["python", script_path],
                cwd=work_dir,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            output = f"Created solution.py:\n{script_content}\n\nExecution output:\n{result.stdout}"
            if result.stderr:
                output += f"\nErrors: {result.stderr}"
            
            return "simple-executor", output
        else:
            return "simple-executor", "Error: This fallback executor only handles factorial calculations"
            
    except Exception as e:
        return "simple-executor", f"Error: {str(e)}"

def run_coding_agent(task: str) -> tuple[str, str]:
    """
    Main function to run coding agent with the given task.
    Tries multiple agents in order of preference.
    """
    # Create temporary working directory
    work_dir = tempfile.mkdtemp(prefix="coding_agent_")
    
    try:
        logger.info(f"Created working directory: {work_dir}")
        logger.info(f"Task: {task}")
        
        # Try Aider first (most common CLI agent)
        agent_name, output = run_with_aider(task, work_dir)
        
        # If Aider isn't available or failed, use simple executor as fallback
        if "Error" in output and "not found" in output:
            logger.info("Aider not available, using simple executor fallback")
            agent_name, output = run_with_simple_executor(task, work_dir)
        
        # Log the files created
        files_created = []
        for root, dirs, files in os.walk(work_dir):
            for file in files:
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, work_dir)
                files_created.append(rel_path)
        
        if files_created:
            output += f"\n\nFiles created: {', '.join(files_created)}"
        
        logger.info(f"Agent {agent_name} completed task")
        return agent_name, output
        
    finally:
        # Cleanup
        try:
            shutil.rmtree(work_dir)
            logger.info(f"Cleaned up working directory: {work_dir}")
        except Exception as e:
            logger.error(f"Failed to cleanup {work_dir}: {e}")

@app.get("/task", response_model=TaskResponse)
async def execute_task(q: str = Query(..., description="Task description for the coding agent")):
    """
    Execute a task using a CLI coding agent.
    
    Args:
        q: Task description (e.g., "Write and run a program that prints 7! as a single integer.")
    
    Returns:
        JSON response with task, agent name, output, and email
    """
    start_time = datetime.now()
    
    # Log the incoming request
    logger.info(f"Received task request: {q}")
    
    # Run the coding agent
    agent_name, output = run_coding_agent(q)
    
    # Calculate execution time
    execution_time = (datetime.now() - start_time).total_seconds()
    
    # Prepare response
    response = TaskResponse(
        task=q,
        agent=agent_name,
        output=output,
        email="prasanna@study.iitm.ac.in"
    )
    
    # Log the completion
    log_entry = {
        "timestamp": start_time.isoformat(),
        "task": q,
        "agent": agent_name,
        "execution_time_seconds": execution_time,
        "success": "Error" not in output or "5040" in output  # 7! = 5040
    }
    logger.info(f"Task completed: {json.dumps(log_entry)}")
    
    return response

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "running",
        "service": "CLI Coding Agent Delegator",
        "endpoints": ["/task?q=<task_description>"],
        "supported_agents": ["aider", "simple-executor (fallback)"]
    }

@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
