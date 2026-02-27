"""
N1 Browser Agent - Integrates Yutori n1 browsing capabilities.

This agent uses the Yutori n1 API to perform browser automation tasks
by analyzing screenshots and predicting actions.
"""

import os
import json
import base64
from typing import List, Dict, Any, Optional
from openai import OpenAI
from agents import function_tool


class N1BrowserAgent:
    """Agent that uses Yutori n1 API for browser automation."""
    
    def __init__(self, api_key: Optional[str] = None):
        """Initialize the N1 browser agent.
        
        Args:
            api_key: Yutori API key. If not provided, reads from YUTORI_API_KEY env var.
        """
        self.api_key = api_key or os.getenv("YUTORI_API_KEY")
        if not self.api_key:
            raise ValueError("YUTORI_API_KEY not found in environment")
        
        self.client = OpenAI(
            base_url="https://api.yutori.com/v1",
            api_key=self.api_key
        )
        self.conversation_history: List[Dict[str, Any]] = []
    
    def encode_image(self, image_path: str) -> str:
        """Encode an image file to base64.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Base64 encoded image string
        """
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")
    
    def predict_action(
        self,
        task: str,
        screenshot_url: Optional[str] = None,
        screenshot_base64: Optional[str] = None,
        screenshot_path: Optional[str] = None,
        current_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """Predict the next browser action based on task and screenshot.
        
        Args:
            task: The task description in natural language
            screenshot_url: URL of the screenshot
            screenshot_base64: Base64 encoded screenshot
            screenshot_path: Path to screenshot file (will be encoded)
            current_url: Current browser URL for context
            
        Returns:
            Dictionary containing the model's response with tool_calls
        """
        # Prepare screenshot
        if screenshot_path:
            screenshot_base64 = self.encode_image(screenshot_path)
            image_url = f"data:image/webp;base64,{screenshot_base64}"
        elif screenshot_base64:
            image_url = f"data:image/webp;base64,{screenshot_base64}"
        elif screenshot_url:
            image_url = screenshot_url
        else:
            raise ValueError("Must provide screenshot_url, screenshot_base64, or screenshot_path")
        
        # Build message content
        content = [
            {"type": "text", "text": task},
            {"type": "image_url", "image_url": {"url": image_url}}
        ]
        
        # Add to conversation history
        self.conversation_history.append({
            "role": "user",
            "content": content
        })
        
        # Call n1 API
        response = self.client.chat.completions.create(
            model="n1-latest",
            messages=self.conversation_history
        )
        
        # Extract response
        choice = response.choices[0]
        message = choice.message
        
        # Add assistant response to history
        assistant_message = {
            "role": "assistant",
            "content": message.content or ""
        }
        
        if message.tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                }
                for tc in message.tool_calls
            ]
        
        self.conversation_history.append(assistant_message)
        
        return {
            "reasoning": message.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": json.loads(tc.function.arguments)
                }
                for tc in (message.tool_calls or [])
            ],
            "finish_reason": choice.finish_reason,
            "request_id": response.id
        }
    
    def add_tool_result(
        self,
        tool_call_id: str,
        current_url: str,
        screenshot_url: Optional[str] = None,
        screenshot_base64: Optional[str] = None,
        screenshot_path: Optional[str] = None,
        custom_result: Optional[str] = None
    ):
        """Add a tool execution result to the conversation history.
        
        Args:
            tool_call_id: ID of the tool call being responded to
            current_url: Current browser URL after action
            screenshot_url: URL of the new screenshot
            screenshot_base64: Base64 encoded new screenshot
            screenshot_path: Path to new screenshot file
            custom_result: Custom result text (default: "Tool call completed.")
        """
        # Prepare screenshot
        if screenshot_path:
            screenshot_base64 = self.encode_image(screenshot_path)
            image_url = f"data:image/webp;base64,{screenshot_base64}"
        elif screenshot_base64:
            image_url = f"data:image/webp;base64,{screenshot_base64}"
        elif screenshot_url:
            image_url = screenshot_url
        else:
            raise ValueError("Must provide screenshot_url, screenshot_base64, or screenshot_path")
        
        result_text = custom_result or f"Current URL: {current_url}"
        
        tool_message = {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": [
                {"type": "text", "text": result_text},
                {"type": "image_url", "image_url": {"url": image_url}}
            ]
        }
        
        self.conversation_history.append(tool_message)
    
    def reset_conversation(self):
        """Clear the conversation history."""
        self.conversation_history = []


# Tool function for OpenAI Agents SDK integration
@function_tool
async def browse_with_n1(task: str, start_url: str = "https://www.google.com") -> str:
    """
    Use the n1 browser agent to perform browser automation tasks.
    
    This tool opens a browser, navigates to the starting URL, and uses n1 AI
    to automatically perform actions like clicking, typing, scrolling, and
    navigation to accomplish the given task.
    
    Args:
        task: Natural language description of what to do (e.g., "Search for Yutori on Google")
        start_url: URL to start from (default: Google homepage)
        
    Returns:
        JSON string with results including steps taken and final state
    """
    from app.tool_tracker import track_tool_call
    import uuid
    from datetime import datetime
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "browse_with_n1",
        "arguments": json.dumps({"task": task, "start_url": start_url}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        from app.browser_service import browser_service
        
        # Start browser if not running
        if not browser_service._running:
            await browser_service.start()
            await browser_service.page.goto(start_url, wait_until="networkidle")
        
        # Run the task
        result = await browser_service.run_task(task, max_steps=10)
        
        # Format response
        if result["success"]:
            steps_summary = "\n".join([
                f"Step {s['step']}: {s['action']} - {s.get('reasoning', 'No reasoning')[:100]}"
                for s in result["steps"]
            ])
            
            output = json.dumps({
                "success": True,
                "message": result["message"],
                "final_url": result["final_url"],
                "steps_taken": len(result["steps"]),
                "details": steps_summary
            }, indent=2)
            
            track_tool_call({
                "id": call_id,
                "name": "browse_with_n1",
                "arguments": json.dumps({"task": task, "start_url": start_url}),
                "output": output,
                "timestamp": datetime.now().isoformat(),
                "status": "completed"
            })
            
            return output
        else:
            output = json.dumps({
                "success": False,
                "error": result.get("error", result.get("message")),
                "final_url": result["final_url"],
                "steps_taken": len(result["steps"])
            }, indent=2)
            
            track_tool_call({
                "id": call_id,
                "name": "browse_with_n1",
                "arguments": json.dumps({"task": task, "start_url": start_url}),
                "output": output,
                "timestamp": datetime.now().isoformat(),
                "status": "error"
            })
            
            return output
        
    except Exception as e:
        error_msg = f"Browser automation failed: {str(e)}"
        output = json.dumps({
            "success": False,
            "error": error_msg
        }, indent=2)
        
        track_tool_call({
            "id": call_id,
            "name": "browse_with_n1",
            "arguments": json.dumps({"task": task, "start_url": start_url}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        
        return output
